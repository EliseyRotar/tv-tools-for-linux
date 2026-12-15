#!/bin/bash

# Removes what install.sh created inside the project folder.
# Run as your normal user; no sudo is needed.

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
UNIT_FILE="$HOME/.config/systemd/user/$SERVICE_NAME.service"

GREEN='\033[0;32m'
RED='\033[0;31m'
YELLOW='\033[1;33m'
CYAN='\033[0;36m'
NC='\033[0m'

echo -e "${CYAN}==========================================${NC}"
echo -e "${CYAN}  TV Tools for Linux - Uninstaller${NC}"
echo -e "${CYAN}==========================================${NC}"
echo ""

if [ "$EUID" -eq 0 ]; then
    echo -e "${RED}✗${NC} Please run this uninstaller as your normal user, not root."
    exit 1
fi

echo -e "${CYAN}Removing TV Tools for Linux...${NC}"
echo ""

if [ -f "$UNIT_FILE" ]; then
    systemctl --user disable --now "$SERVICE_NAME" 2>/dev/null || true
    rm -f "$UNIT_FILE"
    systemctl --user daemon-reload 2>/dev/null || true
    echo -e "  ${GREEN}✓${NC} Removed Web UI service"
else
    echo -e "  ${YELLOW}!${NC} Web UI service not found"
fi

if [ -d "$VENV_DIR" ]; then
    rm -rf "$VENV_DIR"
    echo -e "  ${GREEN}✓${NC} Removed virtual environment"
else
    echo -e "  ${YELLOW}!${NC} Virtual environment not found"
fi

if [ -e "$LAUNCHER" ] || [ -L "$BIN_LINK" ]; then
    rm -f "$LAUNCHER" "$BIN_LINK"
    echo -e "  ${GREEN}✓${NC} Removed wrapper script"
else
    echo -e "  ${YELLOW}!${NC} Wrapper script not found"
fi

rm -f "$WEB_DESKTOP_FILE" "$(xdg-user-dir DESKTOP 2>/dev/null || echo "$HOME/Desktop")/tv-tools-web.desktop"

if [ -f "$DESKTOP_FILE" ]; then
    rm -f "$DESKTOP_FILE"
    echo -e "  ${GREEN}✓${NC} Removed desktop entry"
else
    echo -e "  ${YELLOW}!${NC} Desktop entry not found"
fi

echo ""
echo -e "${YELLOW}Configuration directory:${NC} $CONFIG_DIR"
read -p "Remove $DATA_HOME? This deletes saved settings, history, Web UI credentials and ADB keys. [y/N]: " -n 1 -r || true
echo
if [[ $REPLY =~ ^[Yy]$ ]]; then
    if [ -d "$DATA_HOME" ]; then
        rm -rf "$DATA_HOME"
        echo -e "  ${GREEN}✓${NC} Removed configuration directory"
    else
        echo -e "  ${YELLOW}!${NC} Configuration directory not found"
    fi
else
    echo -e "  ${CYAN}→${NC} Configuration kept at $DATA_HOME"
fi

REPLY=""
if [ -d "$TOOLS_DIR" ]; then
    read -p "Remove the downloaded scrcpy in $TOOLS_DIR? [y/N]: " -n 1 -r || true
    echo
    if [[ $REPLY =~ ^[Yy]$ ]]; then
        rm -rf "$TOOLS_DIR"
        echo -e "  ${GREEN}✓${NC} Removed scrcpy"
    else
        echo -e "  ${CYAN}→${NC} scrcpy kept at $TOOLS_DIR"
    fi
fi

echo ""
echo -e "${GREEN}==========================================${NC}"
echo -e "${GREEN}  Uninstallation complete!${NC}"
echo -e "${GREEN}==========================================${NC}"
echo ""
echo -e "${CYAN}The project folder itself ($APP_DIR) was not deleted.${NC}"
echo -e "${CYAN}Thank you for using TV Tools for Linux!${NC}"
echo ""
