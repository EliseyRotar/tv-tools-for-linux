#!/bin/bash
# TV Tools for Linux - installer
#   ./install.sh                 install everything (deps, venv, launcher, desktop entry, Web UI service)
#   ./install.sh --lan           Web UI listens on 0.0.0.0 (default: 127.0.0.1)
#   ./install.sh --port 8080     Web UI port (skips the prompt; default: 5000)
#   ./install.sh --no-service    skip the Web UI systemd user service
#   ./install.sh --uninstall     remove service, venv, launcher, desktop entry (keeps data-home/)
#   ./install.sh --update        git pull, then re-install keeping the current port and host
#   ./install.sh --reset-password  delete the Web UI login and restart the service

set -e

# Everything lives inside the project folder; nothing is copied to /opt
APP_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
VENV_DIR="$APP_DIR/tv-tools-venv"
DATA_HOME="$APP_DIR/data-home"
TOOLS_DIR="$APP_DIR/tools"
LAUNCHER="$APP_DIR/run.sh"
SCRIPT_NAME="android-tv-tools"
BIN_LINK="$HOME/.local/bin/$SCRIPT_NAME"
CONFIG_DIR="$DATA_HOME/.android-tv-tools"
DESKTOP_FILE="$HOME/.local/share/applications/android-tv-tools.desktop"
WEB_DESKTOP_FILE="$HOME/.local/share/applications/tv-tools-web.desktop"
SERVICE_NAME="tv-tools-web"
UNIT_DIR="$HOME/.config/systemd/user"
UNIT_FILE="$UNIT_DIR/$SERVICE_NAME.service"

HOST="127.0.0.1"
PORT="5000"
PORT_SET=0
DO_SERVICE=1
DO_UNINSTALL=0
DO_UPDATE=0
DO_RESET=0

GREEN='\033[0;32m'
RED='\033[0;31m'
YELLOW='\033[1;33m'
CYAN='\033[0;36m'
NC='\033[0m'

while [ $# -gt 0 ]; do
    case "$1" in
        --lan) HOST="0.0.0.0" ;;
        --port) PORT="${2:?--port needs a value}"; PORT_SET=1; shift ;;
        --no-service) DO_SERVICE=0 ;;
        --uninstall) DO_UNINSTALL=1 ;;
        --update) DO_UPDATE=1 ;;
        --reset-password) DO_RESET=1 ;;
        -h|--help) sed -n "2,9p" "$0"; exit 0 ;;
        *) echo -e "  ${RED}✗${NC} Unknown option: $1"; exit 1 ;;
    esac
    shift
done

echo -e "${CYAN}==========================================${NC}"
echo -e "${CYAN}  TV Tools for Linux - Installer${NC}"
echo -e "${CYAN}  Author: @eli6${NC}"
echo -e "${CYAN}  GitHub: https://github.com/EliseyRotar${NC}"
echo -e "${CYAN}==========================================${NC}"
echo ""

# The installer used to re-run itself with sudo, which turned $HOME into /root.
# It now runs as your normal user and calls sudo only for system packages.
if [ "$EUID" -eq 0 ]; then
    echo -e "${RED}✗${NC} Please run this installer as your normal user, not root."
    echo "  sudo is requested only where it is needed (system packages)."
    exit 1
fi

if [ "$DO_RESET" -eq 1 ]; then
    rm -f "$CONFIG_DIR/web_credentials.json"
    systemctl --user restart "$SERVICE_NAME"
    sleep 3
    echo -e "${CYAN}Web UI login after reset:${NC}"
    journalctl --user -u "$SERVICE_NAME" --since "1 min ago" --no-pager | grep -iE "password|admin" || \
        echo -e "  ${YELLOW}!${NC} No password line in the log. Open the Web UI from this computer and use Account > Reset password."
    exit 0
fi

if [ "$DO_UNINSTALL" -eq 1 ]; then
    echo -e "${CYAN}Removing TV Tools for Linux...${NC}"
    echo ""
    systemctl --user disable --now "$SERVICE_NAME" 2>/dev/null || true
    rm -f "$UNIT_FILE"
    systemctl --user daemon-reload 2>/dev/null || true
    echo -e "  ${GREEN}✓${NC} Removed Web UI service"
    rm -rf "$VENV_DIR"
    rm -f "$LAUNCHER" "$BIN_LINK" "$DESKTOP_FILE" "$WEB_DESKTOP_FILE"
    rm -f "$(xdg-user-dir DESKTOP 2>/dev/null || echo "$HOME/Desktop")/tv-tools-web.desktop"
    echo -e "  ${GREEN}✓${NC} Removed virtual environment, launcher and desktop entry"
    echo -e "  ${CYAN}→${NC} Configuration kept at $CONFIG_DIR (delete $DATA_HOME to remove it)"
    echo -e "  ${CYAN}→${NC} scrcpy kept at $TOOLS_DIR (delete it manually if unwanted)"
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
            echo -e "  ${YELLOW}!${NC} Port must be a number between 1024 and 65535."
        elif port_in_use "$ans" && ! own_service_active; then
            echo -e "  ${YELLOW}!${NC} Port $ans is already in use by another program."
        else
            PORT="$ans"
            return 0
        fi
        if [ "$PORT_SET" -eq 1 ] || ! [ -t 0 ]; then
            echo -e "  ${RED}✗${NC} Invalid or busy port: $ans"
            exit 1
        fi
    done
}

# Downloads the newest official scrcpy release (x86_64) into tools/; never fatal
install_scrcpy() {
    local arch url tag name tmp
    arch="$(uname -m)"
    if [ "$arch" != "x86_64" ]; then
        echo -e "  ${YELLOW}!${NC} No official static scrcpy build for $arch; skipping (screen mirroring disabled)"
        return 0
    fi
    url="$(curl -fsSL -o /dev/null -w '%{url_effective}' https://github.com/Genymobile/scrcpy/releases/latest)" || {
        echo -e "  ${YELLOW}!${NC} Could not query the latest scrcpy release; skipping"
        return 0
    }
    tag="${url##*/}"
    case "$tag" in
        v[0-9]*) ;;
        *) echo -e "  ${YELLOW}!${NC} Unexpected scrcpy tag '$tag'; skipping"; return 0 ;;
    esac
    name="scrcpy-linux-x86_64-$tag"
    if [ -x "$TOOLS_DIR/$name/scrcpy" ]; then
        echo -e "  ${GREEN}✓${NC} scrcpy $tag already installed"
    else
        mkdir -p "$TOOLS_DIR"
        tmp="$(mktemp -d)"
        if curl -fL --retry 3 -o "$tmp/scrcpy.tar.gz" "https://github.com/Genymobile/scrcpy/releases/download/$tag/$name.tar.gz" \
            && tar xf "$tmp/scrcpy.tar.gz" -C "$TOOLS_DIR" && [ -x "$TOOLS_DIR/$name/scrcpy" ]; then
            echo -e "  ${GREEN}✓${NC} scrcpy $tag installed in $TOOLS_DIR/$name"
        else
            echo -e "  ${YELLOW}!${NC} scrcpy download/extract failed; skipping"
            rm -rf "$tmp"
            return 0
        fi
        rm -rf "$tmp"
    fi
    ln -sfn "$name" "$TOOLS_DIR/scrcpy"
}

if [ "$DO_UPDATE" -eq 1 ]; then
    echo -e "${CYAN}Updating from git...${NC}"
    if [ -d "$APP_DIR/.git" ] && command -v git &> /dev/null; then
        git -C "$APP_DIR" pull --ff-only || { echo -e "  ${RED}✗${NC} git pull failed (local changes or diverged branch?)"; exit 1; }
        echo -e "  ${GREEN}✓${NC} Source updated"
    else
        echo -e "  ${RED}✗${NC} Not a git checkout; cannot update"
        exit 1
    fi
    if [ -f "$UNIT_FILE" ]; then
        prev_port="$(sed -n 's/.*--port \([0-9]\+\).*/\1/p' "$UNIT_FILE" | head -n1)"
        prev_host="$(sed -n 's/.*--host \([0-9.]\+\).*/\1/p' "$UNIT_FILE" | head -n1)"
        if [ "$PORT_SET" -eq 0 ] && [ -n "$prev_port" ]; then PORT="$prev_port"; PORT_SET=1; fi
        if [ "$HOST" = "127.0.0.1" ] && [ -n "$prev_host" ]; then HOST="$prev_host"; fi
    fi
    echo ""
fi

[ "$DO_SERVICE" -eq 1 ] && choose_port
echo ""

echo -e "${CYAN}[1/5] Detecting Linux distribution...${NC}"
if [ -f /etc/os-release ]; then
    . /etc/os-release
    DISTRO=$ID
    echo -e "  ${GREEN}✓${NC} Detected: $PRETTY_NAME"
else
    DISTRO="unknown"
    echo -e "  ${YELLOW}!${NC} Could not detect distribution"
fi

echo ""
echo -e "${CYAN}[2/5] Checking Python version...${NC}"

if ! command -v python3 &> /dev/null; then
    echo -e "  ${RED}✗${NC} Python 3 is required but not installed"
    exit 1
fi

PYTHON_VERSION=$(python3 -c 'import sys; print(".".join(map(str, sys.version_info[:2])))')
PYTHON_MAJOR=$(echo $PYTHON_VERSION | cut -d. -f1)
PYTHON_MINOR=$(echo $PYTHON_VERSION | cut -d. -f2)

if [ "$PYTHON_MAJOR" -lt 3 ] || ([ "$PYTHON_MAJOR" -eq 3 ] && [ "$PYTHON_MINOR" -lt 8 ]); then
    echo -e "  ${RED}✗${NC} Python 3.8+ is required (found Python $PYTHON_VERSION)"
    exit 1
fi

echo -e "  ${GREEN}✓${NC} Python $PYTHON_VERSION found"

echo ""
echo -e "${CYAN}[3/5] Checking system dependencies...${NC}"

if ! command -v adb &> /dev/null; then
    echo -e "  ${YELLOW}!${NC} ADB not found. Installing..."

    case "$DISTRO" in
        arch|manjaro|endeavouros|garuda)
            sudo pacman -S --noconfirm android-tools
            ;;
        ubuntu|debian|mint|pop|elementary|kali)
            sudo apt update && sudo apt install -y adb
            ;;
        fedora|rhel|centos|almalinux|rocky)
            sudo dnf install -y android-tools
            ;;
        opensuse|suse)
            sudo zypper install -y android-tools
            ;;
        *)
            echo -e "  ${RED}✗${NC} Please install 'adb' manually for your distribution"
            exit 1
            ;;
    esac
    echo -e "  ${GREEN}✓${NC} ADB installed"
else
    echo -e "  ${GREEN}✓${NC} ADB found"
fi

# python3-venv is a separate package on Debian/Ubuntu-based systems
if ! python3 -c 'import venv, ensurepip' 2>/dev/null; then
    echo -e "  ${YELLOW}!${NC} python3-venv not found. Installing..."
    case "$DISTRO" in
        ubuntu|debian|mint|pop|elementary|kali)
            sudo apt update && sudo apt install -y python3-venv python3-pip
            ;;
        *)
            echo -e "  ${RED}✗${NC} Please install the Python venv module for your distribution"
            exit 1
            ;;
    esac
    echo -e "  ${GREEN}✓${NC} python3-venv installed"
else
    echo -e "  ${GREEN}✓${NC} python3-venv found"
fi

for tool in git curl; do
    if ! command -v "$tool" &> /dev/null; then
        echo -e "  ${YELLOW}!${NC} $tool not found (needed for updates and scrcpy download)"
    fi
done

install_scrcpy

echo ""
echo -e "${CYAN}[4/5] Installing Python dependencies...${NC}"

python3 -m venv "$VENV_DIR" || { echo -e "  ${RED}✗${NC} Could not create virtual environment"; exit 1; }
"$VENV_DIR/bin/pip" install --quiet --upgrade pip

REQ_FILE=""
if [ -f "$APP_DIR/requirements.txt" ]; then
    REQ_FILE="$APP_DIR/requirements.txt"
elif [ -f "$APP_DIR/requirements-web.txt" ]; then
    REQ_FILE="$APP_DIR/requirements-web.txt"
fi

if [ -n "$REQ_FILE" ]; then
    "$VENV_DIR/bin/pip" install -r "$REQ_FILE" --quiet
    echo -e "  ${GREEN}✓${NC} Python dependencies installed in $VENV_DIR"
else
    echo -e "  ${YELLOW}!${NC} requirements.txt not found, skipping"
fi

echo ""
echo -e "${CYAN}[5/5] Installing TV Tools for Linux...${NC}"

mkdir -p "$DATA_HOME/.android"
if ls "$HOME"/.android/adbkey* >/dev/null 2>&1 && [ ! -f "$DATA_HOME/.android/adbkey" ]; then
    cp -p "$HOME"/.android/adbkey* "$DATA_HOME/.android/"
    echo -e "  ${GREEN}✓${NC} Reused existing ADB key (TV will not ask to re-authorize)"
fi
chmod 700 "$DATA_HOME"

cat > "$LAUNCHER" << EOF
#!/bin/bash
INSTALL_PATH="$APP_DIR"
export HOME="\$INSTALL_PATH/data-home"
export PATH="\$INSTALL_PATH/tools/scrcpy:\$PATH"
export PYTHONPATH="\$INSTALL_PATH:\$PYTHONPATH"
exec "\$INSTALL_PATH/tv-tools-venv/bin/python" "\$INSTALL_PATH/android-tv-tools.py" "\$@"
EOF
chmod +x "$LAUNCHER"

mkdir -p "$(dirname "$BIN_LINK")"
ln -sfn "$LAUNCHER" "$BIN_LINK"

echo -e "  ${GREEN}✓${NC} Installed in $APP_DIR"
echo -e "  ${GREEN}✓${NC} Wrapper script created at $LAUNCHER (linked as $BIN_LINK)"

for grp in adbusers plugdev; do
    if getent group "$grp" >/dev/null && ! id -nG "$USER" | grep -qw "$grp"; then
        sudo usermod -aG "$grp" "$USER" && echo -e "  ${YELLOW}!${NC} Added $USER to $grp (log out/in to apply; not needed for network ADB)"
    fi
done

echo ""
echo -e "${CYAN}Creating config directory...${NC}"
mkdir -p "$CONFIG_DIR"
touch "$CONFIG_DIR/.keep"
echo -e "  ${GREEN}✓${NC} Config directory created at $CONFIG_DIR"

echo ""
echo -e "${CYAN}Creating desktop entry...${NC}"

mkdir -p "$(dirname "$DESKTOP_FILE")"
cat > "$DESKTOP_FILE" << EOF
[Desktop Entry]
Version=1.0
Type=Application
Name=TV Tools for Linux
Comment=Manage Android TV devices from Linux
Exec=x-terminal-emulator -e $LAUNCHER
Icon=phone
Terminal=true
Categories=Development;Utility;
Keywords=android;adb;tv;tools;
EOF

echo -e "  ${GREEN}✓${NC} Desktop entry created"

if [ "$DO_SERVICE" -eq 1 ]; then
    WEB_URL="http://127.0.0.1:$PORT"
    cat > "$WEB_DESKTOP_FILE" << EOF
[Desktop Entry]
Version=1.0
Type=Application
Name=TV Tools Web UI
Comment=Open the TV Tools for Linux Web UI in your browser
Exec=xdg-open $WEB_URL
Icon=phone
Terminal=false
Categories=Network;Utility;
Keywords=android;adb;tv;web;
EOF
    echo -e "  ${GREEN}✓${NC} Web UI shortcut created ($WEB_URL)"
    DESKTOP_DIR="$(xdg-user-dir DESKTOP 2>/dev/null || echo "$HOME/Desktop")"
    if [ -d "$DESKTOP_DIR" ]; then
        cp "$WEB_DESKTOP_FILE" "$DESKTOP_DIR/tv-tools-web.desktop"
        chmod +x "$DESKTOP_DIR/tv-tools-web.desktop"
        gio set "$DESKTOP_DIR/tv-tools-web.desktop" metadata::trusted true 2>/dev/null || true
        echo -e "  ${GREEN}✓${NC} Web UI shortcut copied to $DESKTOP_DIR"
    fi
fi

if [ "$DO_SERVICE" -eq 1 ]; then
    echo ""
    echo -e "${CYAN}Installing Web UI service (systemd --user)...${NC}"
    if ! command -v systemctl &> /dev/null; then
        echo -e "  ${YELLOW}!${NC} systemd not found; skipping service. Start manually: $LAUNCHER --web --host $HOST --port $PORT"
    else
        mkdir -p "$UNIT_DIR"
        cat > "$UNIT_FILE" << EOF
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
        if sudo loginctl enable-linger "$USER" 2>/dev/null; then
            echo -e "  ${GREEN}✓${NC} Linger enabled (starts at boot, without login)"
        else
            echo -e "  ${YELLOW}!${NC} Could not enable linger; service starts at login"
        fi
        sleep 3
        if systemctl --user is-active --quiet "$SERVICE_NAME"; then
            if [ "$HOST" = "0.0.0.0" ]; then SHOW_HOST="$(hostname -I | awk '{print $1}')"; else SHOW_HOST="$HOST"; fi
            echo -e "  ${GREEN}✓${NC} Web UI running: http://$SHOW_HOST:$PORT"
        else
            echo -e "  ${YELLOW}!${NC} Service failed. Logs: journalctl --user -u $SERVICE_NAME -e"
        fi
    fi
fi

echo ""
echo -e "${GREEN}==========================================${NC}"
echo -e "${GREEN}  Installation complete!${NC}"
echo -e "${GREEN}==========================================${NC}"
echo ""
echo -e "${CYAN}Usage:${NC}"
echo -e "  • Run ${GREEN}android-tv-tools${NC} from anywhere to start"
echo -e "  • Or find it in your application menu"
echo -e "  • Config stored in: ${YELLOW}$CONFIG_DIR${NC}"
if [ "$DO_SERVICE" -eq 1 ]; then
    echo -e "  • Web UI: ${GREEN}http://$HOST:$PORT${NC} (login password is printed on first start:"
    echo -e "    ${YELLOW}journalctl --user -u $SERVICE_NAME | head -n 40${NC})"
    echo -e "  • Service control: ${YELLOW}systemctl --user {status|restart|stop} $SERVICE_NAME${NC}"
fi
echo -e "  • Forgot the Web UI password: ${YELLOW}./install.sh --reset-password${NC}"
echo -e "    (or open the Web UI on this computer: Account > Reset password)"
echo -e "  • Uninstall: ${YELLOW}./install.sh --uninstall${NC}"
echo ""
echo -e "${CYAN}Next steps:${NC}"
echo -e "  1. Connect your Android TV device to the same network"
echo -e "  2. Enable USB debugging on your TV"
echo -e "  3. Run ${GREEN}android-tv-tools${NC} and enter your TV's IP address"
echo ""
if [ "$HOST" = "0.0.0.0" ] && [ "$DO_SERVICE" -eq 1 ]; then
    echo -e "${YELLOW}!${NC} Web UI is exposed on your LAN using Flask's development server; keep it on a trusted network."
    echo ""
fi
