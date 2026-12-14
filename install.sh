#!/usr/bin/env bash
# TV Tools for Linux - one-shot installer (self-contained, no root-owned app files)
#   ./install.sh                 install deps, venv, launcher, user service; start Web UI
#   ./install.sh --lan           Web UI listens on 0.0.0.0 (default: 127.0.0.1)
#   ./install.sh --port 8080     Web UI port (default: 5000)
#   ./install.sh --no-service    skip the systemd user service
#   ./install.sh --uninstall     remove service, venv, launcher (keeps data-home/)
set -euo pipefail

APP_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
VENV_DIR="$APP_DIR/tv-tools-venv"
DATA_HOME="$APP_DIR/data-home"
LAUNCHER="$APP_DIR/run.sh"
SERVICE_NAME="tv-tools-web"
UNIT_DIR="$HOME/.config/systemd/user"
UNIT_FILE="$UNIT_DIR/$SERVICE_NAME.service"

HOST="127.0.0.1"; PORT="5000"; DO_SERVICE=1; DO_UNINSTALL=0; PORT_SET=0

C='\033[0;36m'; G='\033[0;32m'; Y='\033[1;33m'; R='\033[0;31m'; N='\033[0m'
info() { echo -e "${C}==>${N} $*"; }
ok()   { echo -e "  ${G}✓${N} $*"; }
warn() { echo -e "  ${Y}!${N} $*"; }
die()  { echo -e "  ${R}✗${N} $*" >&2; exit 1; }

while [ $# -gt 0 ]; do
    case "$1" in
        --lan) HOST="0.0.0.0" ;;
        --port) PORT="${2:?--port needs a value}"; PORT_SET=1; shift ;;
        --no-service) DO_SERVICE=0 ;;
        --uninstall) DO_UNINSTALL=1 ;;
        -h|--help) sed -n '2,8p' "$0"; exit 0 ;;
        *) die "Unknown option: $1" ;;
    esac
    shift
done

[ "$EUID" -ne 0 ] || die "Run as your normal user, not root. sudo is used only where needed."

if [ "$DO_UNINSTALL" -eq 1 ]; then
    info "Uninstalling"
    systemctl --user disable --now "$SERVICE_NAME" 2>/dev/null || true
    rm -f "$UNIT_FILE"; systemctl --user daemon-reload 2>/dev/null || true
    rm -rf "$VENV_DIR"; rm -f "$LAUNCHER"
    ok "Removed service, venv and launcher. Config/credentials kept in $DATA_HOME"
    exit 0
fi

port_in_use() { ss -ltn 2>/dev/null | awk 'NR>1 {print $4}' | grep -Eq "[:.]$1\$"; }
own_service_active() { systemctl --user is-active --quiet "$SERVICE_NAME" 2>/dev/null; }

choose_port() {
    local prev ans
    if [ "$PORT_SET" -eq 0 ] && [ -f "$UNIT_FILE" ]; then
        prev="$(sed -n 's/.*--port \([0-9]\+\).*/\1/p' "$UNIT_FILE" | head -n1)"
        [ -n "$prev" ] && PORT="$prev"
    fi
    while true; do
        ans="$PORT"
        if [ "$PORT_SET" -eq 0 ] && [ -t 0 ]; then
            read -r -p "Web UI port [$PORT]: " ans || true
            ans="${ans:-$PORT}"
        fi
        if ! [[ "$ans" =~ ^[0-9]+$ ]] || [ "$ans" -lt 1024 ] || [ "$ans" -gt 65535 ]; then
            warn "Port must be a number between 1024 and 65535."
        elif port_in_use "$ans" && ! own_service_active; then
            warn "Port $ans is already in use by another program."
        else
            PORT="$ans"; return 0
        fi
        [ "$PORT_SET" -eq 1 ] || ! [ -t 0 ] && die "Invalid or busy port: $ans"
    done
}

echo -e "${C}TV Tools for Linux - installer${N}  (app dir: $APP_DIR)"

TOOLS_DIR="$APP_DIR/tools"
install_scrcpy() {
    local arch url tag name tmp
    arch="$(uname -m)"
    if [ "$arch" != "x86_64" ]; then
        warn "No official static scrcpy build for $arch; skipping (screen mirroring disabled)."; return 0
    fi
    url="$(curl -fsSL -o /dev/null -w '%{url_effective}' https://github.com/Genymobile/scrcpy/releases/latest)" \
        || { warn "Could not query latest scrcpy release; skipping."; return 0; }
    tag="${url##*/}"
    case "$tag" in v[0-9]*) ;; *) warn "Unexpected scrcpy tag '$tag'; skipping."; return 0 ;; esac
    name="scrcpy-linux-x86_64-$tag"
    if [ -x "$TOOLS_DIR/$name/scrcpy" ]; then
        ok "scrcpy $tag already installed"
    else
        mkdir -p "$TOOLS_DIR"; tmp="$(mktemp -d)"
        if curl -fL --retry 3 -o "$tmp/scrcpy.tar.gz" "https://github.com/Genymobile/scrcpy/releases/download/$tag/$name.tar.gz" \
           && tar xf "$tmp/scrcpy.tar.gz" -C "$TOOLS_DIR" && [ -x "$TOOLS_DIR/$name/scrcpy" ]; then
            ok "scrcpy $tag installed in $TOOLS_DIR/$name"
        else
            warn "scrcpy download/extract failed; skipping."; rm -rf "$tmp"; return 0
        fi
        rm -rf "$tmp"
    fi
    ln -sfn "$name" "$TOOLS_DIR/scrcpy"
}

[ "$DO_SERVICE" -eq 1 ] && choose_port

# 1. Distro / package manager
info "[1/6] Detecting distribution"
[ -f /etc/os-release ] && . /etc/os-release || true
IDS=" ${ID:-unknown} ${ID_LIKE:-} "
PM=""
case "$IDS" in
    *" arch "*|*" manjaro "*|*" endeavouros "*) PM=pacman ;;
    *" debian "*|*" ubuntu "*|*" linuxmint "*|*" pop "*|*" kali "*) PM=apt ;;
    *" fedora "*|*" rhel "*|*" centos "*|*" rocky "*|*" almalinux "*) PM=dnf ;;
    *" suse "*|*" opensuse "*|*" opensuse-leap "*|*" opensuse-tumbleweed "*) PM=zypper ;;
esac
if [ -z "$PM" ]; then
    for p in apt dnf pacman zypper; do command -v "$p" >/dev/null && PM="$p" && break; done
fi
[ -n "$PM" ] || die "No supported package manager found (apt, dnf, pacman, zypper)."
ok "${PRETTY_NAME:-unknown} (package manager: $PM)"

# 2. System packages
info "[2/6] Installing system packages (sudo)"
case "$PM" in
    apt)    sudo apt-get update -y
            sudo apt-get install -y python3 python3-venv python3-pip adb git curl ;;
    dnf)    sudo dnf install -y python3 python3-pip android-tools git curl ;;
    pacman) sudo pacman -S --needed --noconfirm python python-pip android-tools git curl ;;
    zypper) sudo zypper --non-interactive install python3 python3-pip android-tools git curl ;;
esac
command -v adb >/dev/null || die "adb is still missing after install."
ok "System packages ready"
info "Installing latest scrcpy (official release)"
install_scrcpy

# 3. Python check + venv
info "[3/6] Creating virtual environment"
python3 -c 'import sys; sys.exit(0 if sys.version_info >= (3,8) else 1)' || die "Python 3.8+ required."
python3 -m venv "$VENV_DIR" || die "venv creation failed (is python3-venv installed?)"
"$VENV_DIR/bin/pip" install --quiet --upgrade pip
REQ="$APP_DIR/requirements-web.txt"
[ -f "$REQ" ] || die "requirements-web.txt not found in $APP_DIR"
"$VENV_DIR/bin/pip" install --quiet -r "$REQ"
"$VENV_DIR/bin/pip" install --quiet Flask-CORS || warn "Flask-CORS not installed (optional)"
ok "Dependencies installed in $VENV_DIR"

# 4. Self-contained data dir (config, credentials, backups, ADB keys)
info "[4/6] Preparing data directory"
mkdir -p "$DATA_HOME/.android"
if [ -d "$HOME/.android" ] && ls "$HOME"/.android/adbkey* >/dev/null 2>&1 && [ ! -f "$DATA_HOME/.android/adbkey" ]; then
    cp -p "$HOME"/.android/adbkey* "$DATA_HOME/.android/"
    ok "Reused existing ADB key (TV will not ask to re-authorize)"
fi
chmod 700 "$DATA_HOME"
ok "$DATA_HOME"

# 5. Launcher + permissions
info "[5/6] Creating launcher and permissions"
cat > "$LAUNCHER" <<EOF
#!/usr/bin/env bash
DIR="$APP_DIR"
export HOME="\$DIR/data-home"
export PATH="\$DIR/tools/scrcpy:\$PATH"
exec "\$DIR/tv-tools-venv/bin/python" "\$DIR/android-tv-tools.py" "\$@"
EOF
chmod +x "$LAUNCHER"
ok "$LAUNCHER   (CLI: ./run.sh | Web: ./run.sh --web)"

for grp in adbusers plugdev; do
    if getent group "$grp" >/dev/null && ! id -nG "$USER" | grep -qw "$grp"; then
        sudo usermod -aG "$grp" "$USER" && warn "Added $USER to $grp (log out/in to apply; not needed for network ADB)"
    fi
done

# 6. systemd user service
if [ "$DO_SERVICE" -eq 1 ]; then
    info "[6/6] Installing Web UI service (systemd --user)"
    if ! command -v systemctl >/dev/null; then
        warn "systemd not found; skipping service. Start manually: ./run.sh --web --host $HOST --port $PORT"
    else
        mkdir -p "$UNIT_DIR"
        cat > "$UNIT_FILE" <<EOF
[Unit]
Description=TV Tools for Linux Web UI
After=network-online.target
Wants=network-online.target

[Service]
Type=simple
WorkingDirectory=$APP_DIR
Environment=HOME=$DATA_HOME
Environment=PYTHONUNBUFFERED=1
Environment=PATH=$TOOLS_DIR/scrcpy:/usr/local/bin:/usr/bin:/bin
ExecStartPre=-/usr/bin/env adb start-server
ExecStart=$VENV_DIR/bin/python $APP_DIR/android-tv-tools.py --web --host $HOST --port $PORT
Restart=on-failure
RestartSec=3

[Install]
WantedBy=default.target
EOF
        systemctl --user daemon-reload
        systemctl --user enable "$SERVICE_NAME"
        systemctl --user restart "$SERVICE_NAME"
        sudo loginctl enable-linger "$USER" 2>/dev/null && ok "Linger enabled (starts at boot, without login)" || warn "Could not enable linger; service starts at login"
        sleep 3
        if systemctl --user is-active --quiet "$SERVICE_NAME"; then
            ok "Service running: http://$([ "$HOST" = 0.0.0.0 ] && hostname -I | awk '{print $1}' || echo "$HOST"):$PORT"
        else
            warn "Service failed. Logs: journalctl --user -u $SERVICE_NAME -e"
        fi
    fi
else
    info "[6/6] Skipping service (--no-service)"
fi

echo
echo -e "${G}Done.${N}"
echo "  Web UI login : random admin password is printed on first start; find it with:"
echo "                 journalctl --user -u $SERVICE_NAME | head -n 40"
echo "  Logs         : journalctl --user -u $SERVICE_NAME -f"
echo "  Control      : systemctl --user {status|restart|stop} $SERVICE_NAME"
echo "  CLI          : $LAUNCHER"
echo "  Uninstall    : ./install.sh --uninstall"
[ "$HOST" = "0.0.0.0" ] && warn "Web UI is exposed on your LAN using Flask's dev server; keep it on a trusted network."
exit 0
