const desk = document.querySelector(".desk");

function showFeedback(form, message, tone, field) {
  const feedback = form.querySelector(".feedback");
  feedback.textContent = message;
  feedback.dataset.tone = tone;
  feedback.classList.remove("arrive");
  requestAnimationFrame(() => feedback.classList.add("arrive"));
  if (field && form.elements.namedItem(field)) {
    const input = form.elements.namedItem(field);
    input.setAttribute("aria-invalid", "true");
    form.querySelector('[data-error="' + field + '"]').textContent = message;
    input.focus();
  }
}

function filterRecords(panel) {
  const search = panel.querySelector("[data-search]").value.trim().toLowerCase();
  const status = panel.querySelector("[data-status-filter]")?.value;
  const rows = [...panel.querySelectorAll("[data-record]")];
  let shown = 0;
  for (const row of rows) {
    const matchesText = [...row.cells].slice(0, 3).some(
      cell => cell.textContent.toLowerCase().includes(search)
    );
    row.hidden = !matchesText || Boolean(status && row.dataset.status !== status);
    if (!row.hidden) shown++;
  }
  const empty = panel.querySelector("[data-empty]");
  empty.textContent = rows.length ? "No records match your filters." : empty.dataset.default;
  empty.hidden = shown > 0;
}

async function refreshDesk() {
  const response = await fetch("/desk");
  if (!response.ok) throw new Error("Refresh failed");
  const updated = new DOMParser().parseFromString(await response.text(), "text/html");
  for (const id of ["stats", "attendance-chart", "members-panel", "visits-panel"]) {
    const current = document.getElementById(id);
    const incoming = updated.getElementById(id);
    if (id === "stats" || id === "attendance-chart") {
      current.replaceChildren(...incoming.childNodes);
    } else {
      current.querySelector("tbody").replaceChildren(...incoming.querySelector("tbody").childNodes);
      filterRecords(current);
    }
  }
}

if (desk) {
  let saving = false;

  desk.addEventListener("input", event => {
    const panel = event.target.closest(".records");
    if (panel) filterRecords(panel);
    const input = event.target;
    if (input.matches("input[aria-invalid]")) {
      input.removeAttribute("aria-invalid");
      input.form.querySelector('[data-error="' + input.name + '"]').textContent = "";
      input.form.querySelector(".feedback").textContent = "";
    }
  });

  desk.addEventListener("change", event => {
    if (event.target.matches("[data-status-filter]")) filterRecords(event.target.closest(".records"));
  });

  desk.addEventListener("click", event => {
    const button = event.target.closest("[data-renew]");
    if (!button || saving) return;
    const form = document.querySelector("#membership-editor form");
    for (const field of ["code", "name", "expires"]) {
      form.elements[field].value = button.dataset[field];
      form.elements[field].removeAttribute("aria-invalid");
      form.querySelector('[data-error="' + field + '"]').textContent = "";
    }
    showFeedback(form, "Select the new expiry date, then save the membership.", "info");
    form.elements.expires.focus();
  });

  for (const form of desk.querySelectorAll(".desk-grid form")) {
    form.noValidate = true;
    form.addEventListener("submit", async event => {
      event.preventDefault();
      if (saving) return;
      for (const input of form.querySelectorAll("[aria-invalid]")) input.removeAttribute("aria-invalid");
      for (const error of form.querySelectorAll("[data-error]")) error.textContent = "";
      const feedback = form.querySelector(".feedback");
      feedback.textContent = "";
      const missing = [...form.elements].find(input => input.required && !input.value.trim());
      if (missing) {
        showFeedback(form, "Complete this field to continue.", "error", missing.name);
        return;
      }
      const payload = new URLSearchParams(new FormData(form));
      const button = form.querySelector("button");
      const label = button.textContent;
      saving = true;
      for (const control of desk.querySelectorAll(".desk-grid form button:not([type=button])")) control.disabled = true;
      for (const input of form.querySelectorAll("input")) input.readOnly = true;
      button.textContent = "Saving…";
      form.setAttribute("aria-busy", "true");
      try {
        const response = await fetch(form.action, {
          method: "POST",
          headers: { Accept: "application/json" },
          body: payload
        });
        const isJson = response.headers.get("Content-Type")?.includes("application/json");
        const result = isJson ? await response.json() : {
          message: response.status === 401 ? "Reopen the staff workspace and sign in again." : "The server could not process the request."
        };
        if (!response.ok) {
          showFeedback(form, result.message, "error", result.field);
          return;
        }
        form.reset();
        showFeedback(form, result.message, "success");
        try {
          await refreshDesk();
        } catch {
          showFeedback(form, result.message + " Reload the page to update the lists.", "info");
        }
      } catch {
        showFeedback(form, "Connection lost. Refresh the workspace to check whether the change was saved.", "error");
      } finally {
        saving = false;
        button.textContent = label;
        for (const input of form.querySelectorAll("input")) input.readOnly = false;
        for (const control of desk.querySelectorAll(".desk-grid form button:not([type=button])")) control.disabled = false;
        form.removeAttribute("aria-busy");
      }
    });
  }
}
const scanButton = document.querySelector("[data-camera]");

if (scanButton) {
  const form = scanButton.form;
  const preview = form.querySelector("video");
  const status = form.querySelector(".scan-status");
  let stream;
  let generation = 0;
  let opening = false;

  function stopCamera() {
    generation++;
    opening = false;
    stream?.getTracks().forEach(track => track.stop());
    stream = undefined;
    preview.srcObject = null;
    preview.hidden = true;
    scanButton.textContent = "Scan membership card";
  }

  scanButton.addEventListener("click", async () => {
    if (stream || opening) {
      stopCamera();
      status.textContent = "Camera closed.";
      return;
    }
    if (!window.isSecureContext || !navigator.mediaDevices?.getUserMedia) {
      status.textContent = "Camera access requires HTTPS on your phone. You can enter the code manually.";
      return;
    }
    if (!window.BarcodeDetector) {
      status.textContent = "This browser does not support in-page scanning. Enter the member code manually.";
      return;
    }
    const attempt = ++generation;
    opening = true;
    scanButton.textContent = "Close camera";
    status.textContent = "Opening camera…";
    try {
      const formats = (await BarcodeDetector.getSupportedFormats()).filter(
        format => format === "code_39" || format === "qr_code"
      );
      if (attempt !== generation) return;
      if (!formats.length) {
        stopCamera();
        status.textContent = "This browser cannot scan membership cards. Enter the code manually.";
        return;
      }
      const detector = new BarcodeDetector({ formats });
      const camera = await navigator.mediaDevices.getUserMedia({
        audio: false,
        video: { facingMode: { ideal: "environment" } }
      });
      if (attempt !== generation) {
        camera.getTracks().forEach(track => track.stop());
        return;
      }
      opening = false;
      stream = camera;
      preview.srcObject = camera;
      preview.hidden = false;
      await preview.play();
      if (attempt !== generation) return;
      status.textContent = formats.includes("code_39")
        ? "Point the camera at the member's barcode or QR code."
        : "This browser supports QR only. Scan a QR containing the member code or enter it manually.";
      while (attempt === generation) {
        const matches = await detector.detect(preview);
        if (attempt !== generation) return;
        const code = matches.map(match => match.rawValue.trim().toUpperCase()).find(
          value => /^[A-Z0-9-]{2,20}$/.test(value)
        );
        if (code) {
          stopCamera();
          form.elements.code.value = code;
          form.elements.code.dispatchEvent(new Event("input", { bubbles: true }));
          form.querySelector('button[type="submit"]').focus();
          status.textContent = "Code scanned. Confirm the member and select Check in.";
          return;
        }
        await new Promise(resolve => setTimeout(resolve, 160));
      }
    } catch (error) {
      if (attempt !== generation) return;
      stopCamera();
      status.textContent = error.name === "NotAllowedError"
        ? "Camera permission was denied. Allow it in browser settings or enter the code manually."
        : "The scanner could not start. Check the camera or enter the code manually.";
    }
  });

  form.addEventListener("submit", stopCamera);
  window.addEventListener("pagehide", stopCamera);
  document.addEventListener("visibilitychange", () => {
    if (document.hidden && (stream || opening)) {
      stopCamera();
      status.textContent = "Camera closed.";
    }
  });
}



for (const button of document.querySelectorAll("[data-toggle-password]")) {
  const input = button.form.elements.key;
  const label = button.textContent.slice(5);
  button.hidden = false;
  button.addEventListener("click", () => {
    const visible = input.type === "password";
    input.type = visible ? "text" : "password";
    button.textContent = (visible ? "Hide " : "Show ") + label;
  });
}

const featureFilters = document.querySelector("[data-feature-filters]");
if (featureFilters) {
  featureFilters.hidden = false;
  featureFilters.addEventListener("click", event => {
    const selected = event.target.closest("[data-filter]");
    if (!selected) return;
    for (const button of featureFilters.querySelectorAll("button")) {
      button.setAttribute("aria-pressed", String(button === selected));
    }
    for (const card of document.querySelectorAll("[data-feature]")) {
      const roadmap = card.dataset.feature === "Roadmap";
      card.hidden = selected.dataset.filter === "roadmap" ? !roadmap
        : selected.dataset.filter === "ready" && roadmap;
    }
  });
}
const fineMotion = matchMedia("(pointer: fine) and (prefers-reduced-motion: no-preference)");
if (fineMotion.matches) {
  document.addEventListener("pointerdown", event => {
    if (!fineMotion.matches || event.pointerType !== "mouse" || !event.target.closest("button, a, summary")) return;
    const ripple = document.createElement("span");
    ripple.className = "cursor-ripple";
    ripple.setAttribute("aria-hidden", "true");
    ripple.style.left = event.clientX + "px";
    ripple.style.top = event.clientY + "px";
    document.body.append(ripple);
    setTimeout(() => ripple.remove(), 350);
  });
}
const resetLink = document.querySelector("[data-reset-link]");
if (resetLink) {
  resetLink.value = new URL(resetLink.value, location.origin).href;
  resetLink.addEventListener("focus", () => resetLink.select());
}
