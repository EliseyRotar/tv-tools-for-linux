# TV Tools for Linux

![Status](https://img.shields.io/badge/status-production%20ready-brightgreen)
![Python](https://img.shields.io/badge/python-3.12%2B-blue)
![Platform](https://img.shields.io/badge/platform-Linux%20only-1793D1?logo=linux&logoColor=white)
![License](https://img.shields.io/badge/license-MIT-green)

**Control, manage, and de-bloat your Android TV from Linux** — over ADB, with no Windows or macOS required. TV Tools ships as both a **terminal CLI** and a **browser-based Web UI**, so you can drive your TV from a shell or from any device on your network.

> Built for Linux, by a Linux user. Auto-installs ADB and scrcpy across 40+ distributions.

**Author:** [@eli6](https://github.com/EliseyRotar) · **Repo:** [EliseyRotar/tv-tools-for-linux](https://github.com/EliseyRotar/tv-tools-for-linux)

---

## Screenshots

### Web UI

| Dashboard | Tools & Utilities |
| :---: | :---: |
| ![Dashboard](screenshots/web/dashboard.png) | ![Tools](screenshots/web/tools.png) |

| Device Settings | Advanced (Backup / Batch) |
| :---: | :---: |
| ![Settings](screenshots/web/settings.png) | ![Advanced](screenshots/web/advanced.png) |

| Multi-Device Management | Login |
| :---: | :---: |
| ![Devices](screenshots/web/devices.png) | ![Login](screenshots/web/login.png) |

### CLI

```text
╔══════════════════════════════════════════════════════════════════════════════╗
║                          🚀 TV Tools for Linux v1.0                            ║
║                Author: @eli6 | https://github.com/EliseyRotar                  ║
╠══════════════════════════════════════════════════════════════════════════════╣
║  📱 Connected: 192.168.1.11:5555 (Sony BRAVIA 4K)                              ║
╠══════════════════════════════════════════════════════════════════════════════╣

   Main Menu

   1.  📁 File Transfer            8.  ⚡ Optimizations
   2.  📦 App Management           9.  🎤 Voice Commands
   3.  💾 Backup & Restore        10.  🎮 Remote Control
   4.  ⚙️  Custom Settings        11.  🛡️  Ad Blocking
   5.  🖥️  Display Settings       12.  📊 Device Info
   6.  📸 Screenshot & Recording  13.  📈 System Monitor (btop)
   7.  ⬇️  Installation Helper    14.  🔌 Disconnect Device
                                   15.  🚪 Exit

   Enter your choice (1-15, 0 to exit):
```

---

## Features

### Device Management
- Connect over Wi-Fi (ADB IP) or USB
- Network scanner to auto-discover Android TV devices
- Wireless ADB setup, multi-device support
- Live connection status and reconnect to last device

### App Management
- Install / uninstall / enable / disable apps
- Batch operations across many packages at once
- Search and list packages with friendly names
- Bloatware removal with risk-tiered categories (safe → aggressive)

### One-Click App Installer
Auto-download and install popular TV apps:
- **SmartTube** (ad-free YouTube)
- **TiviMate**, **Kodi**, **TDTChannels** (IPTV)
- **Aurora Store**, **Aptoide TV** (app stores)
- **Projectivy**, **FLauncher**, **Google TV** (launchers)
- **Stremio**, **Shizuku**

### Backup & Restore
- Full APK backup with metadata tracking
- Batch backup/restore, archive management

### File Operations
- Push / pull files
- Built-in FTP server integration
- Clipboard text transfer to the device

### Screen Tools
- Screenshot capture with a gallery
- Screen recording
- **Live screen mirror via scrcpy**

### Settings Control
- Screen timeout, animation scale, display density, font size
- USB debugging, ADB-over-network, stay-awake, GPS, unknown sources
- Toggle automatic OTA updates

### Ad Blocking
- Private DNS (AdGuard, ControlD, Cloudflare)
- AdGuard app installation

### System Tools
- System monitor (CPU / memory / storage / battery / temps)
- Diagnostics: logcat, processes, storage management
- Permission manager, IME manager, accessibility helpers
- Icon generation for hidden apps, auto-update checker

### Web UI
A full-featured browser interface with feature parity to the CLI — manage your TV from your phone, laptop, or any device on your LAN.

---

## Quick Start

### 1. Clone

```bash
git clone https://github.com/EliseyRotar/tv-tools-for-linux.git
cd tv-tools-for-linux
```

### 2. Install (recommended)

```bash
chmod +x install.sh
./install.sh
```

Run it as your normal user; `sudo` is requested only for system packages. Everything else stays inside the project folder:

- a Python virtual environment in `tv-tools-venv/` (from `requirements-web.txt`)
- config, Web UI credentials and ADB keys in `data-home/`
- the latest official scrcpy release in `tools/` (x86_64; skipped elsewhere)
- a `run.sh` launcher, linked as `~/.local/bin/android-tv-tools`, and a desktop entry
- a Web UI service (`tv-tools-web`, systemd user service) that starts at boot

| Option | Effect |
| --- | --- |
| `--port 8080` | Web UI port (otherwise you are asked; default 5000) |
| `--lan` | Listen on `0.0.0.0` instead of `127.0.0.1` |
| `--no-service` | Skip the Web UI service |
| `--uninstall` | Remove the service, venv, launcher and desktop entry |
| `--update` | `git pull`, then reinstall; keeps the current port and host |
| `--reset-password` | Delete the Web UI login and restart the service |

Then open the Web UI at `http://127.0.0.1:5000` (or the port you chose). The first-run admin password is printed once in the service log:

```bash
journalctl --user -u tv-tools-web | head -n 40
```

Manage the service with `systemctl --user {status|restart|stop} tv-tools-web`. Re-running `./install.sh` restarts it so a changed port takes effect. To remove everything, run `./install.sh --uninstall` or `./uninstall.sh`.

### 3. Or run without installing

```bash
# Interactive CLI
python android-tv-tools.py

# Web UI (default: http://127.0.0.1:5000)
python android-tv-tools.py --web --port 8080
```

ADB is detected automatically and installed for you if missing. On first launch of the Web UI, a random admin password is generated and printed to your terminal.

---

## Connecting Your Device

1. **Enable ADB on your Android TV**
   - Settings → Device Preferences → About → click **Build** 7 times
   - Settings → Device Preferences → Developer Options → enable **Network debugging**
2. **Find your TV's IP**
   - Settings → Network & Internet → your network → Advanced → IP address
3. **Connect** — enter the IP in the CLI / Web UI, or type `FIND` in the CLI to scan your network.

---

## Web UI Extras

- **Device switcher:** every page has a device dropdown in the navbar. Devices you connect to are saved, and the Dashboard also lists them with Connect, Forget and Wake buttons.
- **Auto-connect and auto-reconnect:** the Web UI reconnects to the last device when you open it, and the service retries a dropped connection every 15 seconds until you press Disconnect.
- **Wake:** the power button next to a saved device sends a Wake-on-LAN packet (the TV's MAC address is learned from the ARP table) and a wake key, then connects. The TV must support Wake-on-LAN.
- **scrcpy button:** the screen icon in the navbar starts scrcpy for the connected device. It uses `--max-size=1280 --video-bit-rate=6M --max-fps=30 --no-audio` by default; set `TVTOOLS_SCRCPY_ARGS` to change it (an empty value uses scrcpy's defaults). Output is written to `scrcpy.log`.
- **Account:** change the Web UI password (6+ characters). When you open the Web UI on the same computer that runs it, a *Reset password* card also appears (no current password needed). Neither is available when `TVTOOLS_WEB_USER` and `TVTOOLS_WEB_PASSWORD` are set.
- **Diagnostics:** checks ADB, the connection, whether the TV's port is reachable, scrcpy and the display for scrcpy.
- **More menu:** *Remote* (phone-friendly remote with text entry), *Schedules* (wake, sleep, reboot, clear caches or screenshot at a set time and weekdays) and *App presets* (disable, enable or uninstall a saved list of packages).
- **Notifications:** desktop notifications (`notify-send`) when the connected TV goes offline or comes back, and when its storage passes 90%. Set `TVTOOLS_NOTIFY=0` to disable.

| Variable | Purpose |
| --- | --- |
| `TVTOOLS_WEB_USER` / `TVTOOLS_WEB_PASSWORD` | Fixed Web UI login (overrides the generated one) |
| `TVTOOLS_SCRCPY_ARGS` | Arguments for the navbar scrcpy button |
| `TVTOOLS_NOTIFY` | Set to `0` to turn off desktop notifications |

## Web UI Security

The Web UI is built for safe LAN use:

- **No default password.** A random admin password is generated on first run and stored hashed in `web_credentials.json` (see Configuration).
- **Override credentials** with environment variables for headless setups:
  ```bash
  TVTOOLS_WEB_USER=myuser TVTOOLS_WEB_PASSWORD=mypass python android-tv-tools.py --web
  ```
- Session secret is persisted (sessions survive restarts), cookies are `HttpOnly` + `SameSite=Lax`.
- Loopback (`127.0.0.1`) connections are trusted for local single-user convenience.

> The Web UI is served by [waitress](https://docs.pylonsproject.org/projects/waitress/). For exposure beyond your trusted LAN, place it behind a reverse proxy with TLS. With `--lan` the installer binds to all interfaces, so use it only on a network you trust.

---

## Supported Linux Distributions

ADB and scrcpy are auto-installed. The tool detects your package manager from `/etc/os-release` (`ID` / `ID_LIKE`) or by scanning for known package-manager binaries — so even unlisted distros generally work.

| Family | Distros | Package Manager |
| --- | --- | --- |
| Arch | Arch, Manjaro, EndeavourOS, Garuda, CachyOS, Artix, Parabola | `pacman` |
| Debian/Ubuntu | Ubuntu, Debian, Mint, Pop!_OS, Kali, Parrot, Zorin, Raspberry Pi OS, Elementary, MX, Deepin, Devuan | `apt` |
| Fedora/RHEL | Fedora, RHEL, CentOS, AlmaLinux, Rocky, Oracle, Nobara, Ultramarine | `dnf` |
| openSUSE | Leap, Tumbleweed, SLES | `zypper` |
| Alpine | Alpine | `apk` |
| Void | Void | `xbps-install` |
| Gentoo | Gentoo, Funtoo, Calculate | `emerge` |
| NixOS | NixOS | `nix-env` |
| Solus | Solus | `eopkg` |
| Clear Linux | Clear Linux OS | `swupd` |
| Slackware | Slackware | `slackpkg` |
| Mageia | Mageia | `urpmi` |

---

## Requirements

- A Linux distribution (see table above)
- Python 3.12+
- ADB (auto-installed) — and scrcpy for live screen mirroring (auto-installed)
- For the Web UI: the packages in `requirements-web.txt` (installed automatically by `install.sh`)
  ```bash
  pip install -r requirements-web.txt
  ```

---

## Configuration

Config lives at `~/.android-tv-tools/`. When installed with `install.sh`, `HOME` is set to the project's `data-home/` folder, so the files are in `data-home/.android-tv-tools/` instead.

| File | Purpose |
| --- | --- |
| `config.json` | App settings (timeout, scan range, directories) |
| `device_history.txt` | Connection history |
| `web_credentials.json` | Hashed Web UI credentials (mode `600`) |
| `flask_secret.key` | Persisted session secret (mode `600`) |
| `saved_devices.json` | Saved devices and the last one used |
| `schedules.json` · `presets.json` | Schedules and app presets |
| `scrcpy.log` | Output of the last scrcpy launch from the Web UI |
| `backups/` · `downloads/` | Backup archives and downloaded APKs |

---

## Troubleshooting

| Problem | Fix |
| --- | --- |
| **Cannot connect** | Verify the IP, enable Network debugging, ensure port `5555` is reachable, try `adb kill-server` |
| **Permission denied** | `sudo usermod -aG adbusers $USER`, then re-login |
| **APK install fails** | Enable "Unknown sources", check free space and APK architecture |
| **Web UI shows "Not Connected"** | Connect a device from the Dashboard before using device-specific pages. If it drops later, check `adb devices -l` and wake the TV; it may have gone to sleep |
| **Web UI not reachable or on the wrong port** | `systemctl --user status tv-tools-web`, then re-run `./install.sh --port <port>` |
| **Service errors** | `journalctl --user -u tv-tools-web -e` |
| **Change the Web UI password** | Use *Account* in the navbar |
| **scrcpy does not open or is slow** | Check *Diagnostics*; the service needs `DISPLAY` or `WAYLAND_DISPLAY`. Tune `TVTOOLS_SCRCPY_ARGS` |
| **Forgot Web UI password** | Open the Web UI on the same computer and use *Account > Reset password*, or run `./install.sh --reset-password` |

---

## Contributing

PRs welcome — clone, branch, and open a pull request. Issues and feature requests go in the [GitHub Issues](https://github.com/EliseyRotar/tv-tools-for-linux/issues) tab.

## License

MIT — see [LICENSE](LICENSE).

---

**Made for Linux by [@eli6](https://github.com/EliseyRotar)**
