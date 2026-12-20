#!/usr/bin/env bash
set -euo pipefail

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
ROOT_DIR="$SCRIPT_DIR"

log_info() {
  printf '[dev.sh] %s\n' "$1"
}

log_warn() {
  printf '[dev.sh] WARNING: %s\n' "$1" >&2
}

log_err() {
  printf '[dev.sh] ERROR: %s\n' "$1" >&2
}

print_help() {
  cat <<'EOF'
Usage: ./dev.sh <command> [options]

Commands:
  setup       Fresh local setup:
                - Detects backend/ and frontend/ directories and configs
                - Creates backend/.venv if missing (never recreates existing .venv)
                - Activates .venv and installs Python dependencies (requirements.txt / pyproject.toml)
                - Installs Node dependencies via lockfile package manager (npm / pnpm / yarn)
                - Starts FastAPI backend and Next.js frontend in two separate terminal windows

  run         Start existing setup (fast path):
                - Verifies backend/.venv and frontend dependencies already exist
                - Activates backend/.venv without reinstalling Python or Node packages
                - Starts FastAPI backend and Next.js frontend in two separate terminal windows

  help        Show this help message

Options:
  --https     Use Next.js dev:https script (HTTPS for local mobile live-camera testing)
  -h, --help  Show this help message

Examples:
  ./dev.sh setup
  ./dev.sh run
  ./dev.sh run --https
EOF
}

require_cmd() {
  local cmd="$1"
  local hint="${2:-}"
  if ! command -v "$cmd" >/dev/null 2>&1; then
    if [[ -n "$hint" ]]; then
      log_err "Required command '$cmd' was not found. $hint"
    else
      log_err "Required command '$cmd' was not found in PATH."
    fi
    exit 1
  fi
}

detect_os_mode() {
  local uname_s
  uname_s="$(uname -s 2>/dev/null || echo unknown)"
  case "$uname_s" in
    MINGW*|MSYS*|CYGWIN*)
      echo "windows_bash"
      ;;
    Darwin)
      echo "macos"
      ;;
    Linux)
      if grep -qi microsoft /proc/version 2>/dev/null; then
        echo "wsl"
      else
        echo "linux"
      fi
      ;;
    *)
      echo "unknown"
      ;;
  esac
}

detect_python() {
  if command -v python >/dev/null 2>&1 && python -c "import sys; raise SystemExit(0 if sys.version_info >= (3, 10) else 1)" >/dev/null 2>&1; then
    echo "python"
    return
  fi
  if command -v python3 >/dev/null 2>&1 && python3 -c "import sys; raise SystemExit(0 if sys.version_info >= (3, 10) else 1)" >/dev/null 2>&1; then
    echo "python3"
    return
  fi
  log_err "Python 3.10+ is required but was not found. Install Python and ensure it is in PATH."
  exit 1
}

detect_backend_dir() {
  if [[ -f "$ROOT_DIR/backend/requirements.txt" || -f "$ROOT_DIR/backend/pyproject.toml" ]]; then
    echo "$ROOT_DIR/backend"
    return
  fi
  if [[ -f "$ROOT_DIR/requirements.txt" || -f "$ROOT_DIR/pyproject.toml" ]]; then
    echo "$ROOT_DIR"
    return
  fi
  log_err "Could not locate backend directory (expected requirements.txt or pyproject.toml)."
  exit 1
}

detect_frontend_dir() {
  if [[ -f "$ROOT_DIR/frontend/package.json" ]]; then
    echo "$ROOT_DIR/frontend"
    return
  fi
  if [[ -f "$ROOT_DIR/package.json" ]]; then
    echo "$ROOT_DIR"
    return
  fi
  log_err "Could not locate frontend directory (expected package.json)."
  exit 1
}

detect_frontend_pm() {
  local fe_dir="$1"
  if [[ -f "$fe_dir/pnpm-lock.yaml" ]]; then
    echo "pnpm"
  elif [[ -f "$fe_dir/yarn.lock" ]]; then
    echo "yarn"
  elif [[ -f "$fe_dir/package-lock.json" || -f "$fe_dir/package.json" ]]; then
    echo "npm"
  else
    log_err "Could not detect frontend package manager in $fe_dir."
    exit 1
  fi
}

detect_fastapi_entrypoint() {
  local be_dir="$1"
  local vercel_json="$ROOT_DIR/vercel.json"
  local entry=""

  if [[ -f "$vercel_json" ]]; then
    entry="$(node -e '
      const fs = require("fs");
      try {
        const cfg = JSON.parse(fs.readFileSync(process.argv[1], "utf8"));
        const ep = cfg?.services?.backend?.entrypoint || "";
        process.stdout.write(String(ep));
      } catch {}
    ' "$vercel_json" 2>/dev/null || true)"
  fi

  if [[ -z "$entry" ]]; then
    if [[ -f "$be_dir/main.py" ]]; then
      entry="main:app"
    elif [[ -f "$be_dir/app.py" ]]; then
      entry="app:app"
    else
      log_err "Could not determine FastAPI entrypoint (checked vercel.json, main.py, app.py)."
      exit 1
    fi
  fi
  echo "$entry"
}

detect_frontend_script() {
  local fe_dir="$1"
  local use_https="$2"
  node -e '
    const fs = require("fs");
    const pkg = JSON.parse(fs.readFileSync(process.argv[1], "utf8"));
    const scripts = pkg.scripts || {};
    const wantHttps = process.argv[2] === "1";
    if (wantHttps && scripts["dev:https"]) {
      process.stdout.write("dev:https");
    } else if (scripts["dev"]) {
      process.stdout.write("dev");
    } else if (scripts["start"]) {
      process.stdout.write("start");
    } else {
      process.exit(1);
    }
  ' "$fe_dir/package.json" "$use_https"
}

detect_backend_host_port() {
  local host="127.0.0.1"
  local port="8000"
  local env_file="$ROOT_DIR/.env"
  local route_file="$1/src/app/api/[...path]/route.ts"

  local parsed=""
  # Read non-secret URL host/port if defined (never prints .env values)
  if [[ -f "$env_file" ]]; then
    parsed="$(node -e '
      const fs = require("fs");
      const lines = fs.readFileSync(process.argv[1], "utf8").split(/\r?\n/);
      for (const line of lines) {
        const m = line.match(/^\s*BACKEND_URL\s*=\s*(.+?)\s*$/);
        if (m) {
          try {
            const u = new URL(m[1].replace(/^["'\'']|["'\'']$/g, ""));
            if (u.hostname && u.port) {
              process.stdout.write(`${u.hostname}:${u.port}`);
              process.exit(0);
            }
          } catch {}
        }
      }
    ' "$env_file" 2>/dev/null || true)"
    if [[ -n "$parsed" && "$parsed" == *:* ]]; then
      host="${parsed%%:*}"
      port="${parsed##*:}"
    fi
  fi
  if [[ -z "$parsed" && -f "$route_file" ]]; then
    local fallback
    fallback="$(node -e '
      const fs = require("fs");
      const txt = fs.readFileSync(process.argv[1], "utf8");
      const m = txt.match(/http:\/\/(127\.0\.0\.1|localhost):(\d+)/);
      if (m) process.stdout.write(`${m[1]}:${m[2]}`);
    ' "$route_file" 2>/dev/null || true)"
    if [[ -n "$fallback" && "$fallback" == *:* ]]; then
      host="${fallback%%:*}"
      port="${fallback##*:}"
    fi
  fi
  echo "${host}:${port}"
}

detect_frontend_port() {
  local port="3000"
  local env_file="$ROOT_DIR/.env"
  if [[ -f "$env_file" ]]; then
    local parsed
    parsed="$(node -e '
      const fs = require("fs");
      const lines = fs.readFileSync(process.argv[1], "utf8").split(/\r?\n/);
      for (const line of lines) {
        const m = line.match(/^\s*APP_BASE_URL\s*=\s*(.+?)\s*$/);
        if (m) {
          try {
            const u = new URL(m[1].replace(/^["'\'']|["'\'']$/g, ""));
            if ((u.hostname === "localhost" || u.hostname === "127.0.0.1") && u.port) {
              process.stdout.write(String(u.port));
              process.exit(0);
            }
          } catch {}
        }
      }
    ' "$env_file" 2>/dev/null || true)"
    if [[ -n "$parsed" ]]; then
      port="$parsed"
    fi
  fi
  echo "$port"
}

resolve_venv_paths() {
  local be_dir="$1"
  local venv_dir="$be_dir/.venv"
  if [[ -x "$venv_dir/Scripts/python.exe" ]]; then
    VENV_PYTHON="$venv_dir/Scripts/python.exe"
    VENV_ACTIVATE="$venv_dir/Scripts/activate"
    VENV_PS_ACTIVATE="$venv_dir/Scripts/Activate.ps1"
    VENV_IS_WINDOWS=1
  elif [[ -x "$venv_dir/bin/python" ]]; then
    VENV_PYTHON="$venv_dir/bin/python"
    VENV_ACTIVATE="$venv_dir/bin/activate"
    VENV_PS_ACTIVATE=""
    VENV_IS_WINDOWS=0
  else
    VENV_PYTHON=""
    VENV_ACTIVATE=""
    VENV_PS_ACTIVATE=""
    VENV_IS_WINDOWS=0
  fi
}

check_env_presence() {
  if [[ ! -f "$ROOT_DIR/.env" ]]; then
    if [[ -f "$ROOT_DIR/.env.example" ]]; then
      log_warn "Root .env file not found. Copy .env.example to .env and fill in PostgreSQL, JWT, MFA, QR, and email settings."
    else
      log_warn "Root .env file not found."
    fi
  fi
}

setup_backend() {
  local sys_python="$1"
  local be_dir="$2"
  local venv_dir="$be_dir/.venv"

  if [[ ! -d "$venv_dir" ]]; then
    log_info "Creating Python virtual environment at backend/.venv ..."
    "$sys_python" -m venv "$venv_dir"
  else
    log_info "Existing backend/.venv found — keeping existing environment."
  fi

  resolve_venv_paths "$be_dir"
  if [[ -z "$VENV_PYTHON" ]]; then
    log_err "Virtual environment at $venv_dir appears incomplete (missing Python binary)."
    exit 1
  fi

  # shellcheck disable=SC1090
  source "$VENV_ACTIVATE"

  if [[ -f "$be_dir/requirements.txt" ]]; then
    log_info "Installing backend dependencies from requirements.txt ..."
    "$VENV_PYTHON" -m pip install --upgrade pip
    "$VENV_PYTHON" -m pip install -r "$be_dir/requirements.txt"
  elif [[ -f "$be_dir/pyproject.toml" ]]; then
    log_info "Installing backend dependencies from pyproject.toml ..."
    if command -v uv >/dev/null 2>&1; then
      (cd "$be_dir" && uv pip install --python "$VENV_PYTHON" -e .)
    elif command -v poetry >/dev/null 2>&1 && grep -q '\[tool\.poetry\]' "$be_dir/pyproject.toml"; then
      (cd "$be_dir" && poetry install)
    else
      "$VENV_PYTHON" -m pip install --upgrade pip
      "$VENV_PYTHON" -m pip install -e "$be_dir"
    fi
  else
    log_err "No requirements.txt or pyproject.toml found in $be_dir."
    exit 1
  fi

  # Check PostgreSQL readiness silently (never prints DATABASE_URL or secrets)
  if "$VENV_PYTHON" -c "import sys; sys.path.insert(0, r'$be_dir'); from database import check_db_connection; ok, _ = check_db_connection(); sys.exit(0 if ok else 1)" >/dev/null 2>&1; then
    if [[ -f "$be_dir/alembic.ini" ]]; then
      log_info "PostgreSQL reachable — ensuring Alembic migrations are up to date ..."
      (cd "$be_dir" && "$VENV_PYTHON" -m alembic upgrade head)
    fi
  else
    log_warn "PostgreSQL is not reachable yet or .env secrets are not configured. Skipping automatic 'alembic upgrade head'."
  fi
}

setup_frontend() {
  local fe_dir="$1"
  local pm="$2"

  log_info "Installing frontend dependencies in $(basename "$fe_dir") using $pm ..."
  case "$pm" in
    npm)
      if [[ -f "$fe_dir/package-lock.json" && ! -d "$fe_dir/node_modules" ]]; then
        (cd "$fe_dir" && npm ci)
      else
        (cd "$fe_dir" && npm install)
      fi
      ;;
    pnpm)
      (cd "$fe_dir" && pnpm install)
      ;;
    yarn)
      (cd "$fe_dir" && yarn install)
      ;;
  esac
}

verify_existing_setup() {
  local be_dir="$1"
  local fe_dir="$2"

  if [[ ! -d "$be_dir/.venv" ]]; then
    log_err "backend/.venv does not exist. Run './dev.sh setup' first."
    exit 1
  fi
  resolve_venv_paths "$be_dir"
  if [[ -z "$VENV_PYTHON" ]]; then
    log_err "backend/.venv is missing its Python executable. Re-create it or run './dev.sh setup'."
    exit 1
  fi
  if ! "$VENV_PYTHON" -c "import fastapi, uvicorn" >/dev/null 2>&1; then
    log_err "FastAPI or Uvicorn is not installed inside backend/.venv. Run './dev.sh setup' first."
    exit 1
  fi

  # shellcheck disable=SC1090
  source "$VENV_ACTIVATE"

  if [[ ! -d "$fe_dir/node_modules" ]]; then
    log_err "Frontend node_modules directory is missing in $fe_dir. Run './dev.sh setup' first."
    exit 1
  fi
}

ensure_local_https_cert() {
  local fe_dir="$1"
  local cert_dir="$fe_dir/.cert"
  local key_file="$cert_dir/dev-key.pem"
  local cert_file="$cert_dir/dev-cert.pem"

  mkdir -p "$cert_dir"
  "$VENV_PYTHON" - "$key_file" "$cert_file" <<'PYEOF'
import datetime
import ipaddress
import pathlib
import socket
import sys

from cryptography import x509
from cryptography.hazmat.primitives import hashes, serialization
from cryptography.hazmat.primitives.asymmetric import rsa
from cryptography.x509.oid import NameOID

key_path = pathlib.Path(sys.argv[1])
cert_path = pathlib.Path(sys.argv[2])

lan_ip = ""
sock = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
try:
    sock.connect(("10.255.255.255", 1))
    candidate = sock.getsockname()[0]
    if candidate and not candidate.startswith("127."):
        lan_ip = candidate
except OSError:
    pass
finally:
    sock.close()

expected_ips = {ipaddress.IPv4Address("127.0.0.1")}
if lan_ip:
    expected_ips.add(ipaddress.IPv4Address(lan_ip))

if key_path.exists() and cert_path.exists():
    try:
        existing = x509.load_pem_x509_certificate(cert_path.read_bytes())
        san = existing.extensions.get_extension_for_class(x509.SubjectAlternativeName).value
        existing_ips = set(san.get_values_for_type(x509.IPAddress))
        if expected_ips.issubset(existing_ips) and existing.not_valid_after_utc > datetime.datetime.now(datetime.timezone.utc) + datetime.timedelta(days=7):
            sys.exit(0)
    except Exception:
        pass

private_key = rsa.generate_private_key(public_exponent=65537, key_size=2048)
subject = issuer = x509.Name([
    x509.NameAttribute(NameOID.COMMON_NAME, "localhost"),
    x509.NameAttribute(NameOID.ORGANIZATION_NAME, "TMF Local Dev"),
])
alt_names = [x509.DNSName("localhost")] + [x509.IPAddress(ip) for ip in sorted(expected_ips, key=str)]
now = datetime.datetime.now(datetime.timezone.utc)
cert = (
    x509.CertificateBuilder()
    .subject_name(subject)
    .issuer_name(issuer)
    .public_key(private_key.public_key())
    .serial_number(x509.random_serial_number())
    .not_valid_before(now - datetime.timedelta(minutes=5))
    .not_valid_after(now + datetime.timedelta(days=365))
    .add_extension(x509.SubjectAlternativeName(alt_names), critical=False)
    .sign(private_key, hashes.SHA256())
)
key_path.write_bytes(
    private_key.private_bytes(
        encoding=serialization.Encoding.PEM,
        format=serialization.PrivateFormat.PKCS8,
        encryption_algorithm=serialization.NoEncryption(),
    )
)
cert_path.write_bytes(cert.public_bytes(serialization.Encoding.PEM))
print(f"Generated local HTTPS certificate for localhost + {', '.join(str(i) for i in expected_ips)}")
PYEOF
}

launch_separate_terminals() {
  local os_mode="$1"
  local be_dir="$2"
  local fe_dir="$3"
  local pm="$4"
  local entrypoint="$5"
  local be_host="$6"
  local be_port="$7"
  local fe_script="$8"
  local fe_port="$9"
  local use_https="${10:-0}"

  local https_args=""
  if [[ "$use_https" == "1" ]] && ! grep -q -- "--experimental-https-key" "$fe_dir/package.json" 2>/dev/null; then
    https_args=" --experimental-https-key .cert/dev-key.pem --experimental-https-cert .cert/dev-cert.pem"
  fi

  local fe_run_cmd
  case "$pm" in
    npm)
      fe_run_cmd="npm run $fe_script -- -p $fe_port$https_args"
      ;;
    pnpm)
      fe_run_cmd="pnpm $fe_script -p $fe_port$https_args"
      ;;
    yarn)
      fe_run_cmd="yarn $fe_script -p $fe_port$https_args"
      ;;
  esac

  case "$os_mode" in
    windows_bash)
      local win_be win_fe win_ps_act
      win_be="$(cygpath -w "$be_dir")"
      win_fe="$(cygpath -w "$fe_dir")"
      win_ps_act="$(cygpath -w "$VENV_PS_ACTIVATE")"

      local ps_be_cmd ps_fe_cmd
      ps_be_cmd="Set-Location -LiteralPath '$win_be'; & '$win_ps_act'; python -m uvicorn $entrypoint --reload --host $be_host --port $be_port"
      ps_fe_cmd="Set-Location -LiteralPath '$win_fe'; $fe_run_cmd"

      log_info "Starting FastAPI backend ($entrypoint on $be_host:$be_port) in a new terminal window ..."
      cmd.exe //c start "Backend - FastAPI ($be_host:$be_port)" powershell.exe -NoExit -ExecutionPolicy Bypass -Command "$ps_be_cmd"

      log_info "Starting Next.js frontend ($fe_script on port $fe_port) in a new terminal window ..."
      cmd.exe //c start "Frontend - Next.js (:$fe_port)" powershell.exe -NoExit -ExecutionPolicy Bypass -Command "$ps_fe_cmd"
      ;;

    wsl)
      local wsl_distro="${WSL_DISTRO_NAME:-}"
      local be_bash fe_bash
      be_bash="cd '$be_dir' && source '$VENV_ACTIVATE' && exec '$VENV_PYTHON' -m uvicorn $entrypoint --reload --host $be_host --port $be_port"
      fe_bash="cd '$fe_dir' && exec $fe_run_cmd"

      if command -v cmd.exe >/dev/null 2>&1 && [[ -n "$wsl_distro" ]]; then
        log_info "Opening separate WSL terminal windows via Windows ..."
        cmd.exe /c start "Backend - FastAPI" wsl.exe -d "$wsl_distro" bash -lc "$be_bash"
        cmd.exe /c start "Frontend - Next.js" wsl.exe -d "$wsl_distro" bash -lc "$fe_bash"
      else
        log_warn "No GUI launcher detected in WSL; starting backend and frontend as separate processes in this shell."
        ( eval "$be_bash" ) 2>&1 | sed 's/^/[backend] /' &
        BE_PID=$!
        ( eval "$fe_bash" ) 2>&1 | sed 's/^/[frontend] /' &
        FE_PID=$!
        trap 'kill "$BE_PID" "$FE_PID" 2>/dev/null || true' INT TERM EXIT
        wait "$BE_PID" "$FE_PID"
      fi
      ;;

    macos)
      local be_cmd fe_cmd
      be_cmd="cd '$be_dir' && source '$VENV_ACTIVATE' && '$VENV_PYTHON' -m uvicorn $entrypoint --reload --host $be_host --port $be_port"
      fe_cmd="cd '$fe_dir' && $fe_run_cmd"
      osascript -e "tell application \"Terminal\" to do script \"$be_cmd\"" >/dev/null
      osascript -e "tell application \"Terminal\" to do script \"$fe_cmd\"" >/dev/null
      ;;

    linux)
      local be_cmd fe_cmd term_bin=""
      be_cmd="cd '$be_dir' && source '$VENV_ACTIVATE' && '$VENV_PYTHON' -m uvicorn $entrypoint --reload --host $be_host --port $be_port; exec bash"
      fe_cmd="cd '$fe_dir' && $fe_run_cmd; exec bash"

      for candidate in "${TERMINAL:-}" gnome-terminal konsole xfce4-terminal x-terminal-emulator xterm; do
        if [[ -n "$candidate" ]] && command -v "$candidate" >/dev/null 2>&1; then
          term_bin="$candidate"
          break
        fi
      done

      if [[ -n "$term_bin" && ( -n "${DISPLAY:-}" || -n "${WAYLAND_DISPLAY:-}" ) ]]; then
        case "$term_bin" in
          gnome-terminal)
            gnome-terminal --title="Backend - FastAPI" -- bash -lc "$be_cmd" &
            gnome-terminal --title="Frontend - Next.js" -- bash -lc "$fe_cmd" &
            ;;
          konsole)
            konsole --new-tab -e bash -lc "$be_cmd" &
            konsole --new-tab -e bash -lc "$fe_cmd" &
            ;;
          xfce4-terminal)
            xfce4-terminal --title="Backend - FastAPI" -e "bash -lc '$be_cmd'" &
            xfce4-terminal --title="Frontend - Next.js" -e "bash -lc '$fe_cmd'" &
            ;;
          *)
            "$term_bin" -e bash -lc "$be_cmd" &
            "$term_bin" -e bash -lc "$fe_cmd" &
            ;;
        esac
      else
        log_warn "No GUI terminal emulator available; starting backend and frontend as independent background processes."
        ( cd "$be_dir" && source "$VENV_ACTIVATE" && exec "$VENV_PYTHON" -m uvicorn "$entrypoint" --reload --host "$be_host" --port "$be_port" ) 2>&1 | sed 's/^/[backend] /' &
        BE_PID=$!
        ( cd "$fe_dir" && exec $fe_run_cmd ) 2>&1 | sed 's/^/[frontend] /' &
        FE_PID=$!
        trap 'kill "$BE_PID" "$FE_PID" 2>/dev/null || true' INT TERM EXIT
        wait "$BE_PID" "$FE_PID"
      fi
      ;;

    *)
      log_err "Unsupported OS environment for automatic terminal spawning."
      exit 1
      ;;
  esac
}

main() {
  local mode="${1:-help}"
  local use_https=0

  if [[ $# -ge 1 ]]; then
    shift
  fi

  for arg in "$@"; do
    case "$arg" in
      --https)
        use_https=1
        ;;
      -h|--help)
        print_help
        exit 0
        ;;
      *)
        log_err "Unknown option: $arg"
        print_help
        exit 1
        ;;
    esac
  done

  case "$mode" in
    help|-h|--help)
      print_help
      exit 0
      ;;
    setup|run)
      ;;
    *)
      log_err "Unknown command: '$mode'"
      print_help
      exit 1
      ;;
  esac

  local os_mode sys_python be_dir fe_dir pm entrypoint hp be_host be_port fe_script fe_port
  os_mode="$(detect_os_mode)"
  sys_python="$(detect_python)"
  require_cmd node "Install Node.js 20+ from https://nodejs.org/"

  be_dir="$(detect_backend_dir)"
  fe_dir="$(detect_frontend_dir)"
  pm="$(detect_frontend_pm "$fe_dir")"
  require_cmd "$pm" "Install $pm or verify it is on PATH."

  entrypoint="$(detect_fastapi_entrypoint "$be_dir")"
  hp="$(detect_backend_host_port "$fe_dir")"
  be_host="${hp%%:*}"
  be_port="${hp##*:}"
  fe_script="$(detect_frontend_script "$fe_dir" "$use_https")"
  fe_port="$(detect_frontend_port)"

  check_env_presence

  log_info "Detected OS: $os_mode | Backend: $(basename "$be_dir") ($entrypoint) | Frontend: $(basename "$fe_dir") ($pm run $fe_script)"

  if [[ "$mode" == "setup" ]]; then
    setup_backend "$sys_python" "$be_dir"
    setup_frontend "$fe_dir" "$pm"
  else
    verify_existing_setup "$be_dir" "$fe_dir"
  fi

  if [[ "$use_https" == "1" ]]; then
    ensure_local_https_cert "$fe_dir"
  fi

  launch_separate_terminals "$os_mode" "$be_dir" "$fe_dir" "$pm" "$entrypoint" "$be_host" "$be_port" "$fe_script" "$fe_port" "$use_https"
  log_info "Both servers launched. Backend: http://$be_host:$be_port | Frontend: http$([[ "$use_https" == "1" ]] && echo "s")://localhost:$fe_port"
}

main "$@"
