"use client";

import QRCode from "qrcode";
import { useEffect, useState } from "react";

export function useQrDataUrl(qrText: string, size: number): string {
  const [dataUrl, setDataUrl] = useState<string>("");

  useEffect(() => {
    if (!qrText) {
      setDataUrl("");
      return;
    }
    let active = true;
    QRCode.toDataURL(qrText, {
      errorCorrectionLevel: "M",
      margin: 2,
      width: Math.max(size * 2, 320),
      color: {
        dark: "#101010",
        light: "#ffffff",
      },
    })
      .then((url) => {
        if (active) setDataUrl(url);
      })
      .catch(() => {
        if (active) setDataUrl("");
      });
    return () => {
      active = false;
    };
  }, [qrText, size]);

  return dataUrl;
}

export function QrCodeImage({
  value,
  alt,
  size = 188,
  className = "membership-qr",
}: {
  value: string;
  alt: string;
  size?: number;
  className?: string;
}) {
  const dataUrl = useQrDataUrl(value, size);
  if (!dataUrl) {
    return (
      <div
        style={{
          width: size,
          height: size,
          display: "grid",
          placeItems: "center",
          marginInline: "auto",
          background: "#f3f4f6",
          color: "#111",
          borderRadius: ".45rem",
          fontSize: ".8rem",
        }}
      >
        Generating QR&hellip;
      </div>
    );
  }
  return <img src={dataUrl} alt={alt} width={size} height={size} className={className} />;
}

export function MemberQrCode({
  value,
  code,
  memberName,
  size = 188,
  showDownload = false,
  label = "Verified QR Access Pass",
}: {
  value: string;
  code: string;
  memberName?: string;
  size?: number;
  showDownload?: boolean;
  label?: string;
}) {
  const qrText = value?.trim() || code;
  const dataUrl = useQrDataUrl(qrText, size);

  return (
    <div className="qr-pass-box">
      <QrCodeImage
        value={qrText}
        alt={`QR access pass for ${memberName ? `${memberName} (${code})` : code}`}
        size={size}
      />
      <div className="qr-pass-meta">
        <strong>{code}</strong>
        {memberName ? <span>{memberName}</span> : null}
        <small>{label}</small>
      </div>
      {showDownload && dataUrl ? (
        <a
          href={dataUrl}
          download={`TMF-${code}-qr-pass.png`}
          className="quiet pill-btn"
          style={{ marginTop: ".45rem", fontSize: ".78rem", color: "#101010", borderColor: "#d1d5db" }}
        >
          Download QR PNG
        </a>
      ) : null}
    </div>
  );
}
