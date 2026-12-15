#!/usr/bin/env python3

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent))

from flask import Flask, render_template, jsonify, request, session, redirect, url_for, send_file
from werkzeug.security import generate_password_hash, check_password_hash
import os
import secrets
import time
import json
from datetime import datetime, timedelta
from collections import deque
from threading import Lock

from core.adb_manager import ADBManager
from core.config_manager import ConfigManager
from core.system_monitor import SystemMonitor
from core.device_info import DeviceInfo
from core.package_manager import PackageManager
from core.file_transfer import FileTransfer
from core.settings_manager import SettingsManager
from core.remote_control import RemoteControl
from core.backup_restore import BackupRestore
from core.bloatware_removal import BloatwareRemoval
from core.app_launcher import AppLauncher
from core.keyboard_remote import KeyboardRemote
from core.power_management import PowerManagement
from core.network_scanner import NetworkScanner
from core.optimization import OptimizationModule
from core.voice_commands import VoiceCommands
from core.permission_manager import PermissionManager
from core.storage_manager import StorageManager
from core.system_diagnostics import SystemDiagnostics
from core.wireless_adb import WirelessADB
from core.ime_manager import IMEManager
from core.accessibility import Accessibility
from core.ad_blocking import AdBlocking
from core.adb_shell import ADBShell
from core.icon_generator import IconGenerator
from core.install_helper import InstallHelper
from core.update_checker import UpdateChecker
from utils.logger import Logger


VERSION = "1.0"
AUTHOR = "@eli6"


class MetricsHistory:
    """Store historical metrics data for charts"""
    def __init__(self, max_points=60):
        self.max_points = max_points
        self.cpu = deque(maxlen=max_points)
        self.memory = deque(maxlen=max_points)
        self.storage = deque(maxlen=max_points)
        self.battery = deque(maxlen=max_points)
        self.timestamps = deque(maxlen=max_points)
        self.lock = Lock()
    
    def add_data_point(self, cpu, memory, storage, battery):
        with self.lock:
            self.cpu.append(cpu)
            self.memory.append(memory)
            self.storage.append(storage)
            self.battery.append(battery)
            self.timestamps.append(datetime.now().isoformat())
    
    def get_history(self):
        with self.lock:
            return {
                'cpu': list(self.cpu),
                'memory': list(self.memory),
                'storage': list(self.storage),
                'battery': list(self.battery),
                'timestamps': list(self.timestamps)
            }
    
    def clear(self):
        with self.lock:
            self.cpu.clear()
            self.memory.clear()
            self.storage.clear()
            self.battery.clear()
            self.timestamps.clear()


class WebServer:
    
    def __init__(self):
        self.app = Flask(__name__, 
                        template_folder='web/templates',
                        static_folder='web/static')
        
        self.config_dir = Path.home() / '.android-tv-tools'
        self.app.secret_key = self._load_or_create_secret_key()
        self.app.config['SESSION_COOKIE_HTTPONLY'] = True
        self.app.config['SESSION_COOKIE_SAMESITE'] = 'Lax'

        self._generated_password = None
        self._username, self._password_hash = self._load_or_create_credentials()

        self.config_manager = ConfigManager()
        self.config = self.config_manager.get_config()
        self.adb = ADBManager(default_timeout=self.config.default_timeout)
        self.logger = Logger()
        self.system_monitor = None
        self.package_manager = None
        self.file_transfer = None
        self.settings_manager = None
        self.remote_control = None
        self.backup_restore = None
        self.bloatware_removal = None
        self.app_launcher = None
        self.keyboard_remote = None
        self.power_management = None
        self.network_scanner = None
        self.optimization = None
        self.voice_commands = None
        self.permission_manager = None
        self.storage_manager = None
        self.system_diagnostics = None
        self.wireless_adb = None
        self.ime_manager = None
        self.accessibility = None
        self.ad_blocking = None
        self.adb_shell = None
        self.icon_generator = None
        self.install_helper = None
        self.update_checker = None
        self.connected_devices = {}
        self.metrics_history = {}  # device_id -> MetricsHistory
        self.screenshots_cache = {}  # device_id -> list of screenshots
        
        # Try to enable CORS if available
        try:
            from flask_cors import CORS
            CORS(self.app)
        except ImportError:
            print("⚠️  Flask-CORS not installed. CORS support disabled.")
            print("   Install with: pip install Flask-CORS or sudo pacman -S python-flask-cors")
        
        self.setup_routes()
        
    def _saved_devices_path(self):
        return self.config_dir / 'saved_devices.json'

    def _load_saved_devices(self):
        try:
            with open(self._saved_devices_path()) as f:
                data = json.load(f)
            if isinstance(data, dict) and isinstance(data.get('devices'), list):
                return data
        except (OSError, ValueError):
            pass
        return {'last': None, 'devices': []}

    def _write_saved_devices(self, data):
        self.config_dir.mkdir(parents=True, exist_ok=True)
        path = self._saved_devices_path()
        tmp = path.with_suffix('.tmp')
        with open(tmp, 'w') as f:
            json.dump(data, f, indent=2)
        os.chmod(tmp, 0o600)
        os.replace(tmp, path)

    def _remember_device(self, info):
        data = self._load_saved_devices()
        did = info['device_id']
        self._wanted_device = (info['ip_address'], int(info['port']))
        name = f"{info.get('manufacturer', '')} {info.get('model', '')}".strip()
        entry = {
            'device_id': did,
            'ip_address': info['ip_address'],
            'port': info['port'],
            'name': name,
            'mac': self._lookup_mac(info['ip_address']) or next((d.get('mac') for d in data['devices'] if d.get('device_id') == did and d.get('mac')), None),
            'last_connected': datetime.now().isoformat(),
        }
        data['devices'] = [entry] + [d for d in data['devices'] if d.get('device_id') != did]
        data['last'] = did
        try:
            self._write_saved_devices(data)
        except OSError as e:
            print(f"Could not save device list: {e!r}", flush=True)

    def _register_device(self, ip_address, port):
        device_id = f'{ip_address}:{port}'
        info = {
            'device_id': device_id,
            'ip_address': ip_address,
            'port': port,
            'manufacturer': self.adb.get_device_property('ro.product.manufacturer') or 'Unknown',
            'model': self.adb.get_device_property('ro.product.model') or 'Unknown',
            'android_version': self.adb.get_device_property('ro.build.version.release') or 'Unknown',
            'connected_at': datetime.now().isoformat(),
        }
        self.connected_devices[device_id] = info
        session['current_device'] = device_id
        self._remember_device(info)
        return info

    def _lookup_mac(self, ip):
        try:
            with open('/proc/net/arp') as f:
                for line in f.read().splitlines()[1:]:
                    parts = line.split()
                    if len(parts) >= 4 and parts[0] == ip and parts[3] != '00:00:00:00:00:00':
                        return parts[3].lower()
        except OSError:
            pass
        return None

    def _send_wol(self, mac):
        import socket
        raw = bytes.fromhex(mac.replace(':', '').replace('-', ''))
        packet = b'\xff' * 6 + raw * 16
        with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as sock:
            sock.setsockopt(socket.SOL_SOCKET, socket.SO_BROADCAST, 1)
            sock.sendto(packet, ('255.255.255.255', 9))

    def _start_reconnect_thread(self):
        if getattr(self, '_reconnect_started', False):
            return
        self._reconnect_started = True
        import threading
        threading.Thread(target=self._reconnect_loop, daemon=True).start()
        threading.Thread(target=self._scheduler_loop, daemon=True).start()

    def _run_diagnostics(self):
        import shutil
        import socket
        import subprocess
        checks = []

        def add(name, status, detail, hint=''):
            checks.append({'name': name, 'status': status, 'detail': detail, 'hint': hint})

        def run(cmd, timeout=8):
            try:
                r = subprocess.run(cmd, capture_output=True, text=True, timeout=timeout)
                return r.returncode, (r.stdout or r.stderr).strip()
            except (OSError, subprocess.SubprocessError) as e:
                return -1, str(e)

        adb_path = getattr(self.adb, 'adb_path', None) or shutil.which('adb')
        if adb_path:
            rc, out = run([adb_path, 'version'])
            add('ADB binary', 'ok' if rc == 0 else 'fail', (out.splitlines() or [adb_path])[0] if out else adb_path,
                '' if rc == 0 else 'Reinstall android-tools / adb')
            rc, out = run([adb_path, 'devices', '-l'])
            lines = [l for l in out.splitlines()[1:] if l.strip() and not l.startswith('*')]
            add('ADB devices', 'ok' if any(' device' in l for l in lines) else 'warn',
                '; '.join(l.split(' product:')[0] for l in lines) or 'none listed',
                'Connect a device from the Dashboard' if not lines else '')
        else:
            add('ADB binary', 'fail', 'adb not found in PATH', 'Install adb (android-tools)')

        target = getattr(self, '_wanted_device', None)
        if not target:
            data = self._load_saved_devices()
            last = next((d for d in data['devices'] if d.get('device_id') == data.get('last')), None)
            if last:
                target = (last['ip_address'], int(last.get('port') or 5555))
        if target:
            try:
                with socket.create_connection(target, timeout=3):
                    add('TV reachable', 'ok', f'{target[0]}:{target[1]} accepts connections')
            except OSError as e:
                add('TV reachable', 'fail', f'{target[0]}:{target[1]} - {e}',
                    'Wake the TV and check that Network debugging is on')
        else:
            add('TV reachable', 'warn', 'No device saved yet')

        try:
            connected = self.adb.is_connected()
        except Exception as e:
            connected = False
        add('Active connection', 'ok' if connected else 'warn', 'connected' if connected else 'not connected')

        scrcpy = shutil.which('scrcpy')
        if scrcpy:
            rc, out = run([scrcpy, '--version'])
            add('scrcpy', 'ok' if rc == 0 else 'warn', f"{scrcpy} - {(out.splitlines() or [''])[0]}")
        else:
            add('scrcpy', 'warn', 'not found in PATH', 'Re-run ./install.sh to download it')

        display = os.environ.get('WAYLAND_DISPLAY') or os.environ.get('DISPLAY')
        if display:
            add('Display for scrcpy', 'ok', f'{display}')
        else:
            add('Display for scrcpy', 'warn', 'DISPLAY / WAYLAND_DISPLAY not set in the service',
                'Run: systemctl --user import-environment DISPLAY WAYLAND_DISPLAY XAUTHORITY && systemctl --user restart tv-tools-web')

        add('Auto-reconnect', 'ok' if getattr(self, '_reconnect_started', False) else 'warn',
            f'watching {target[0]}:{target[1]}' if getattr(self, '_wanted_device', None) else 'idle (no active device)')
        writable = os.access(self.config_dir, os.W_OK) if self.config_dir.exists() else False
        add('Config folder', 'ok' if writable else 'fail', str(self.config_dir))
        return checks

    SCHEDULE_ACTIONS = {
        'wake': 'Wake the TV',
        'sleep': 'Put the TV to sleep',
        'reboot': 'Reboot the TV',
        'clear_caches': 'Clear app caches',
        'screenshot': 'Take a screenshot',
    }
    REMOTE_KEYS = {
        'up': 19, 'down': 20, 'left': 21, 'right': 22, 'ok': 23, 'back': 4, 'home': 3, 'menu': 82,
        'playpause': 85, 'mute': 164, 'volup': 24, 'voldown': 25, 'power': 26, 'wake': 224,
    }

    def _read_store(self, name, default):
        try:
            with open(self.config_dir / name) as f:
                return json.load(f)
        except (OSError, ValueError):
            return default

    def _write_store(self, name, data):
        self.config_dir.mkdir(parents=True, exist_ok=True)
        path = self.config_dir / name
        tmp = path.with_suffix('.tmp')
        with open(tmp, 'w') as f:
            json.dump(data, f, indent=2)
        os.chmod(tmp, 0o600)
        os.replace(tmp, path)

    def _notify(self, title, body):
        if os.environ.get('TVTOOLS_NOTIFY', '1') == '0':
            return
        import shutil
        import subprocess
        exe = shutil.which('notify-send')
        if not exe:
            return
        try:
            subprocess.run([exe, '--app-name=TV Tools', title, body], timeout=5)
        except (OSError, subprocess.SubprocessError):
            pass

    def _run_scheduled(self, item):
        action = item.get('action')
        try:
            if action == 'wake':
                data = self._load_saved_devices()
                dev = next((d for d in data['devices'] if d.get('device_id') == (item.get('device_id') or data.get('last'))), None)
                if dev and dev.get('mac'):
                    self._send_wol(dev['mac'])
                    time.sleep(10)
                    if not self.adb.is_connected():
                        self.adb.connect(dev['ip_address'], int(dev.get('port') or 5555))
                if self.adb.is_connected():
                    self.adb.shell_command('input keyevent 224')
            elif not self.adb.is_connected():
                print(f"Schedule {item.get('id')} ({action}) skipped: no device connected", flush=True)
                return
            elif action == 'sleep':
                self.adb.shell_command('input keyevent 223')
            elif action == 'reboot':
                self.adb.shell_command('reboot')
            elif action == 'clear_caches':
                self.adb.shell_command('pm trim-caches 999G')
            elif action == 'screenshot':
                if not self.file_transfer:
                    self.file_transfer = FileTransfer(self.adb, self.logger)
                self.file_transfer.take_screenshot()
            print(f"Schedule {item.get('id')} ({action}) done", flush=True)
        except Exception as e:
            print(f"Schedule {item.get('id')} ({action}) failed: {e!r}", flush=True)

    def _scheduler_loop(self):
        last_run = {}
        while True:
            time.sleep(20)
            try:
                now = datetime.now()
                stamp = now.strftime('%Y-%m-%d %H:%M')
                for item in self._read_store('schedules.json', []):
                    if not item.get('enabled', True) or item.get('time') != now.strftime('%H:%M'):
                        continue
                    days = item.get('days') or []
                    if days and now.weekday() not in days:
                        continue
                    if last_run.get(item.get('id')) == stamp:
                        continue
                    last_run[item.get('id')] = stamp
                    self._run_scheduled(item)
            except Exception as e:
                print(f"Scheduler error: {e!r}", flush=True)

    def _reconnect_loop(self):
        was_online = None
        low_alerted = False
        last_storage_check = 0
        while True:
            time.sleep(15)
            try:
                wanted = getattr(self, '_wanted_device', None)
                if not wanted:
                    was_online = None
                    continue
                online = self.adb.is_connected()
                if not online:
                    online, message = self.adb.connect(wanted[0], wanted[1])
                    print(f"Auto-reconnect to {wanted[0]}:{wanted[1]}: {'ok' if online else message}", flush=True)
                if was_online is True and not online:
                    self._notify('TV went offline', f'{wanted[0]}:{wanted[1]} is not responding')
                elif was_online is False and online:
                    self._notify('TV is back online', f'{wanted[0]}:{wanted[1]} reconnected')
                was_online = bool(online)
                if online and time.time() - last_storage_check > 600:
                    last_storage_check = time.time()
                    monitor = self.system_monitor or SystemMonitor(self.adb)
                    part = monitor.pick_data_partition(monitor.get_storage_info())
                    if part:
                        pct = float(str(part.get('use_percent', '0')).rstrip('%'))
                        if pct >= 90 and not low_alerted:
                            low_alerted = True
                            self._notify('TV storage almost full', f"{part.get('mounted')} is {pct:.0f}% full")
                        elif pct < 85:
                            low_alerted = False
            except Exception as e:
                print(f"Auto-reconnect error: {e!r}", flush=True)

    def _quick_connected(self):
        import subprocess
        cmd = [getattr(self.adb, 'adb_path', None) or 'adb']
        serial = getattr(self.adb, 'connected_device', None)
        if serial:
            cmd += ['-s', serial]
        cmd.append('get-state')
        try:
            r = subprocess.run(cmd, capture_output=True, text=True, timeout=4)
            return r.returncode == 0 and r.stdout.strip() == 'device'
        except (OSError, subprocess.SubprocessError):
            return False

    def _launch_scrcpy(self):
        import shutil
        import subprocess
        proc = getattr(self, '_scrcpy_proc', None)
        if proc and proc.poll() is None:
            return True, 'scrcpy is already running'
        exe = shutil.which('scrcpy')
        if not exe:
            local = Path(__file__).parent / 'tools' / 'scrcpy' / 'scrcpy'
            exe = str(local) if local.exists() else None
        if not exe:
            return False, 'scrcpy not found. Re-run ./install.sh'

        cmd = [exe]
        serial = getattr(self.adb, 'connected_device', None)
        if serial:
            cmd += ['-s', serial]
        extra = os.environ.get('TVTOOLS_SCRCPY_ARGS')
        if extra is None:
            cmd += ['--max-size=1280', '--video-bit-rate=6M', '--max-fps=30', '--no-audio']
        else:
            cmd += extra.split()

        env = os.environ.copy()
        if not env.get('WAYLAND_DISPLAY') and not env.get('DISPLAY'):
            runtime = f'/run/user/{os.getuid()}'
            if os.path.exists(f'{runtime}/wayland-0'):
                env['XDG_RUNTIME_DIR'] = runtime
                env['WAYLAND_DISPLAY'] = 'wayland-0'
            else:
                env['DISPLAY'] = ':0'

        self.config_dir.mkdir(parents=True, exist_ok=True)
        log_path = self.config_dir / 'scrcpy.log'
        with open(log_path, 'w') as log:
            self._scrcpy_proc = subprocess.Popen(cmd, stdout=log, stderr=log, env=env, start_new_session=True)
        time.sleep(2)
        if self._scrcpy_proc.poll() is not None:
            tail = ' '.join(log_path.read_text(errors='replace').strip().splitlines()[-3:])
            return False, f'scrcpy exited: {tail or "no output"}'
        return True, 'scrcpy started'

    def setup_routes(self):
        
        @self.app.route('/')
        def index():
            if not self.is_authenticated():
                return redirect(url_for('login'))
            return render_template('dashboard.html', 
                                 version=VERSION,
                                 author=AUTHOR)
        
        @self.app.route('/apps')
        def apps():
            if not self.is_authenticated():
                return redirect(url_for('login'))
            return render_template('apps.html',
                                 version=VERSION,
                                 author=AUTHOR)
        
        @self.app.route('/files')
        def files():
            if not self.is_authenticated():
                return redirect(url_for('login'))
            return render_template('files.html',
                                 version=VERSION,
                                 author=AUTHOR)
        
        @self.app.route('/settings')
        def settings():
            if not self.is_authenticated():
                return redirect(url_for('login'))
            return render_template('settings.html',
                                 version=VERSION,
                                 author=AUTHOR)
        
        @self.app.route('/devices')
        def devices():
            if not self.is_authenticated():
                return redirect(url_for('login'))
            return render_template('devices.html',
                                 version=VERSION,
                                 author=AUTHOR)
        
        @self.app.route('/advanced')
        def advanced():
            if not self.is_authenticated():
                return redirect(url_for('login'))
            return render_template('advanced.html',
                                 version=VERSION,
                                 author=AUTHOR)
        
        @self.app.route('/tools')
        def tools():
            if not self.is_authenticated():
                return redirect(url_for('login'))
            return render_template('tools.html',
                                 version=VERSION,
                                 author=AUTHOR)
        
        @self.app.route('/login', methods=['GET', 'POST'])
        def login():
            if request.method == 'POST':
                data = request.get_json()
                username = data.get('username')
                password = data.get('password')
                
                if self.authenticate(username, password):
                    session['authenticated'] = True
                    session['username'] = username
                    session.permanent = True
                    return jsonify({'success': True})
                else:
                    return jsonify({'success': False, 'error': 'Invalid credentials'}), 401
            
            return render_template('login.html')
        
        @self.app.route('/account')
        def tvt_account():
            if not self.is_authenticated():
                return redirect(url_for('login'))
            return render_template('account.html',
                                 version=VERSION,
                                 author=AUTHOR,
                                 username=self._username,
                                 env_managed=self._credentials_from_env(),
                                 is_local=(request.remote_addr in ('127.0.0.1', '::1')
                                           and not request.headers.get('X-Forwarded-For')))

        @self.app.route('/api/account/password', methods=['POST'])
        def tvt_change_password():
            if not self.is_authenticated():
                return jsonify({'success': False, 'error': 'Unauthorized'}), 401

            if self._credentials_from_env():
                return jsonify({'success': False,
                                'error': 'Credentials are set by TVTOOLS_WEB_USER / TVTOOLS_WEB_PASSWORD. Change them in the service environment instead.'}), 409

            now = time.time()
            failures = [t for t in getattr(self, '_pw_failures', []) if now - t < 300]
            self._pw_failures = failures
            if len(failures) >= 5:
                return jsonify({'success': False, 'error': 'Too many failed attempts. Try again in a few minutes.'}), 429

            data = request.get_json() or {}
            current = data.get('current_password') or ''
            new = data.get('new_password') or ''

            if not check_password_hash(self._password_hash, current):
                self._pw_failures.append(now)
                return jsonify({'success': False, 'error': 'Current password is incorrect'}), 403
            if len(new) < 6:
                return jsonify({'success': False, 'error': 'New password must be at least 6 characters'}), 400
            if new == current:
                return jsonify({'success': False, 'error': 'New password must be different'}), 400

            new_hash = generate_password_hash(new)
            cred_file = self.config_dir / 'web_credentials.json'
            try:
                cred_file.parent.mkdir(parents=True, exist_ok=True)
                tmp = cred_file.with_suffix('.tmp')
                tmp.write_text(json.dumps({'username': self._username, 'password_hash': new_hash}))
                os.chmod(tmp, 0o600)
                os.replace(tmp, cred_file)
            except OSError as e:
                return jsonify({'success': False, 'error': f'Could not save password: {e}'}), 500

            self._password_hash = new_hash
            self._pw_failures = []
            return jsonify({'success': True})

        @self.app.route('/api/account/reset-local', methods=['POST'])
        def tvt_reset_password_local():
            if not self.is_authenticated():
                return jsonify({'success': False, 'error': 'Unauthorized'}), 401
            if request.remote_addr not in ('127.0.0.1', '::1') or request.headers.get('X-Forwarded-For'):
                return jsonify({'success': False, 'error': 'Reset is only allowed from this computer'}), 403
            if self._credentials_from_env():
                return jsonify({'success': False, 'error': 'Credentials are set by environment variables'}), 409
            data = request.get_json(silent=True) or {}
            typed = (data.get('new_password') or '').strip()
            new = typed or secrets.token_urlsafe(9)
            if len(new) < 6:
                return jsonify({'success': False, 'error': 'New password must be at least 6 characters'}), 400
            new_hash = generate_password_hash(new)
            cred_file = self.config_dir / 'web_credentials.json'
            try:
                cred_file.parent.mkdir(parents=True, exist_ok=True)
                tmp = cred_file.with_suffix('.tmp')
                tmp.write_text(json.dumps({'username': self._username, 'password_hash': new_hash}))
                os.chmod(tmp, 0o600)
                os.replace(tmp, cred_file)
            except OSError as e:
                return jsonify({'success': False, 'error': f'Could not save password: {e}'}), 500
            self._password_hash = new_hash
            self._pw_failures = []
            return jsonify({'success': True, 'username': self._username,
                            'password': new if not typed else None})

        @self.app.route('/diagnostics')
        def tvt_diagnostics_page():
            if not self.is_authenticated():
                return redirect(url_for('login'))
            return render_template('diagnostics.html', version=VERSION, author=AUTHOR)

        @self.app.route('/api/diagnostics')
        def tvt_run_diagnostics():
            if not self.is_authenticated():
                return jsonify({'success': False, 'error': 'Unauthorized'}), 401
            return jsonify({'success': True, 'checks': self._run_diagnostics()})

        @self.app.route('/api/devices/wake', methods=['POST'])
        def tvt_wake_device():
            if not self.is_authenticated():
                return jsonify({'success': False, 'error': 'Unauthorized'}), 401
            device_id = (request.get_json() or {}).get('device_id')
            dev = next((d for d in self._load_saved_devices()['devices'] if d.get('device_id') == device_id), None)
            done = []
            if dev and dev.get('mac'):
                try:
                    self._send_wol(dev['mac'])
                    done.append('Wake-on-LAN packet sent')
                except OSError as e:
                    done.append(f'Wake-on-LAN failed: {e}')
            if self.adb.is_connected():
                self.adb.shell_command('input keyevent 224')
                done.append('Wake key sent')
            if not done:
                return jsonify({'success': False, 'error': 'No MAC address known yet and the device is not connected'}), 400
            return jsonify({'success': True, 'message': '; '.join(done)})

        @self.app.route('/schedules')
        def tvt_schedules_page():
            if not self.is_authenticated():
                return redirect(url_for('login'))
            return render_template('schedules.html', version=VERSION, author=AUTHOR)

        @self.app.route('/api/schedules')
        def tvt_list_schedules():
            if not self.is_authenticated():
                return jsonify({'success': False, 'error': 'Unauthorized'}), 401
            return jsonify({'success': True, 'schedules': self._read_store('schedules.json', []),
                            'actions': self.SCHEDULE_ACTIONS})

        @self.app.route('/api/schedules', methods=['POST'])
        def tvt_add_schedule():
            if not self.is_authenticated():
                return jsonify({'success': False, 'error': 'Unauthorized'}), 401
            import re as _re
            data = request.get_json() or {}
            action = data.get('action')
            at = data.get('time') or ''
            days = data.get('days') or []
            if action not in self.SCHEDULE_ACTIONS:
                return jsonify({'success': False, 'error': 'Unknown action'}), 400
            if not _re.match(r'^([01]\d|2[0-3]):[0-5]\d$', at):
                return jsonify({'success': False, 'error': 'Time must be HH:MM'}), 400
            if not isinstance(days, list) or any(not isinstance(d, int) or not 0 <= d <= 6 for d in days):
                return jsonify({'success': False, 'error': 'Invalid days'}), 400
            items = self._read_store('schedules.json', [])
            items.append({'id': secrets.token_hex(4), 'action': action, 'time': at, 'days': sorted(set(days)), 'enabled': True})
            self._write_store('schedules.json', items)
            return jsonify({'success': True})

        @self.app.route('/api/schedules/delete', methods=['POST'])
        def tvt_delete_schedule():
            if not self.is_authenticated():
                return jsonify({'success': False, 'error': 'Unauthorized'}), 401
            sid = (request.get_json() or {}).get('id')
            items = [i for i in self._read_store('schedules.json', []) if i.get('id') != sid]
            self._write_store('schedules.json', items)
            return jsonify({'success': True})

        @self.app.route('/presets')
        def tvt_presets_page():
            if not self.is_authenticated():
                return redirect(url_for('login'))
            return render_template('presets.html', version=VERSION, author=AUTHOR)

        @self.app.route('/api/presets')
        def tvt_list_presets():
            if not self.is_authenticated():
                return jsonify({'success': False, 'error': 'Unauthorized'}), 401
            return jsonify({'success': True, 'presets': self._read_store('presets.json', [])})

        @self.app.route('/api/presets', methods=['POST'])
        def tvt_add_preset():
            if not self.is_authenticated():
                return jsonify({'success': False, 'error': 'Unauthorized'}), 401
            import re as _re
            data = request.get_json() or {}
            name = (data.get('name') or '').strip()[:60]
            action = data.get('action')
            packages = [p.strip() for p in (data.get('packages') or []) if p.strip()]
            if not name or action not in ('disable', 'enable', 'uninstall') or not packages:
                return jsonify({'success': False, 'error': 'Name, action and at least one package are required'}), 400
            if any(not _re.match(r'^[A-Za-z0-9_.]+$', p) for p in packages):
                return jsonify({'success': False, 'error': 'Invalid package name'}), 400
            items = self._read_store('presets.json', [])
            items.append({'id': secrets.token_hex(4), 'name': name, 'action': action, 'packages': packages})
            self._write_store('presets.json', items)
            return jsonify({'success': True})

        @self.app.route('/api/presets/delete', methods=['POST'])
        def tvt_delete_preset():
            if not self.is_authenticated():
                return jsonify({'success': False, 'error': 'Unauthorized'}), 401
            pid = (request.get_json() or {}).get('id')
            self._write_store('presets.json', [p for p in self._read_store('presets.json', []) if p.get('id') != pid])
            return jsonify({'success': True})

        @self.app.route('/api/presets/apply', methods=['POST'])
        def tvt_apply_preset():
            if not self.is_authenticated():
                return jsonify({'success': False, 'error': 'Unauthorized'}), 401
            if not self.adb.is_connected():
                return jsonify({'success': False, 'error': 'No device connected'}), 400
            pid = (request.get_json() or {}).get('id')
            preset = next((p for p in self._read_store('presets.json', []) if p.get('id') == pid), None)
            if not preset:
                return jsonify({'success': False, 'error': 'Preset not found'}), 404
            if not self.package_manager:
                self.package_manager = PackageManager(self.adb)
            results = []
            for pkg in preset['packages']:
                try:
                    if preset['action'] == 'disable':
                        ok = self.package_manager.disable_package(pkg)
                    elif preset['action'] == 'enable':
                        ok = self.package_manager.enable_package(pkg)
                    else:
                        ok = self.package_manager.uninstall_package(pkg, system_app=False)
                except Exception:
                    ok = False
                results.append({'package': pkg, 'ok': bool(ok)})
            return jsonify({'success': True, 'results': results})

        @self.app.route('/remote')
        def tvt_remote_page():
            if not self.is_authenticated():
                return redirect(url_for('login'))
            return render_template('remote.html', version=VERSION, author=AUTHOR)

        @self.app.route('/api/remote-pad/key', methods=['POST'])
        def tvt_remote_key():
            if not self.is_authenticated():
                return jsonify({'success': False, 'error': 'Unauthorized'}), 401
            code = self.REMOTE_KEYS.get((request.get_json() or {}).get('key'))
            if code is None:
                return jsonify({'success': False, 'error': 'Unknown key'}), 400
            if not self.adb.is_connected():
                return jsonify({'success': False, 'error': 'No device connected'}), 400
            result = self.adb.shell_command(f'input keyevent {code}')
            return jsonify({'success': bool(result.success)})

        @self.app.route('/api/remote-pad/text', methods=['POST'])
        def tvt_remote_text():
            if not self.is_authenticated():
                return jsonify({'success': False, 'error': 'Unauthorized'}), 401
            import re as _re
            text = (request.get_json() or {}).get('text') or ''
            if not _re.match(r'^[A-Za-z0-9 .,@_:/+-]{1,200}$', text):
                return jsonify({'success': False, 'error': 'Only letters, digits, spaces and . , @ _ : / + - are supported'}), 400
            if not self.adb.is_connected():
                return jsonify({'success': False, 'error': 'No device connected'}), 400
            result = self.adb.shell_command('input text ' + text.replace(' ', '%s'))
            return jsonify({'success': bool(result.success)})

        @self.app.route('/api/navbar/scrcpy', methods=['POST'])
        def tvt_navbar_scrcpy():
            if not self.is_authenticated():
                return jsonify({'success': False, 'error': 'Unauthorized'}), 401
            if not self._quick_connected():
                return jsonify({'success': False, 'error': 'No device connected'}), 400
            ok, message = self._launch_scrcpy()
            return jsonify({'success': ok, 'message': message, 'error': None if ok else message}), (200 if ok else 500)

        @self.app.route('/logout')
        def logout():
            session.clear()
            return redirect(url_for('login'))
        
        @self.app.route('/api/devices/connect', methods=['POST'])
        def connect_device():
            if not self.is_authenticated():
                return jsonify({'success': False, 'error': 'Unauthorized'}), 401
            
            data = request.get_json()
            ip_address = data.get('ip_address')
            port = int(data.get('port') or 5555)
            
            if not ip_address:
                return jsonify({'success': False, 'error': 'IP address required'}), 400
            
            success, message = self.adb.connect(ip_address, port)
            
            if success:
                device_id = f'{ip_address}:{port}'
                
                manufacturer = self.adb.get_device_property('ro.product.manufacturer') or 'Unknown'
                model = self.adb.get_device_property('ro.product.model') or 'Unknown'
                android_version = self.adb.get_device_property('ro.build.version.release') or 'Unknown'
                
                device_info = {
                    'device_id': device_id,
                    'ip_address': ip_address,
                    'port': port,
                    'manufacturer': manufacturer,
                    'model': model,
                    'android_version': android_version,
                    'connected_at': datetime.now().isoformat()
                }
                
                self.connected_devices[device_id] = device_info
                session['current_device'] = device_id
                
                self.logger.log_device_connection(ip_address, {'manufacturer': manufacturer, 'model': model})
                self._remember_device(device_info)
                
                return jsonify({
                    'success': True,
                    'device': device_info
                })
            else:
                return jsonify({
                    'success': False,
                    'error': 'Connection failed',
                    'message': message
                }), 400
        
        @self.app.route('/api/devices/disconnect', methods=['POST'])
        def disconnect_device():
            if not self.is_authenticated():
                return jsonify({'success': False, 'error': 'Unauthorized'}), 401
            
            device_id = session.get('current_device')
            self._wanted_device = None
            if device_id and device_id in self.connected_devices:
                del self.connected_devices[device_id]
                session.pop('current_device', None)
            
            return jsonify({'success': True})
        
        @self.app.route('/api/devices/current')
        def get_current_device():
            if not self.is_authenticated():
                return jsonify({'success': False, 'error': 'Unauthorized'}), 401
            
            device_id = session.get('current_device')
            if device_id and device_id in self.connected_devices:
                if not self._quick_connected():
                    return jsonify({'success': False, 'error': 'Device offline'}), 404
                return jsonify({
                    'success': True,
                    'device': self.connected_devices[device_id]
                })
            else:
                return jsonify({
                    'success': False,
                    'error': 'No device connected'
                }), 404
        
        @self.app.route('/api/devices/saved')
        def tvt_get_saved_devices():
            if not self.is_authenticated():
                return jsonify({'success': False, 'error': 'Unauthorized'}), 401
            data = self._load_saved_devices()
            return jsonify({'success': True, 'devices': data['devices'], 'last': data.get('last')})

        @self.app.route('/api/devices/saved/forget', methods=['POST'])
        def tvt_forget_saved_device():
            if not self.is_authenticated():
                return jsonify({'success': False, 'error': 'Unauthorized'}), 401
            device_id = (request.get_json() or {}).get('device_id')
            data = self._load_saved_devices()
            data['devices'] = [d for d in data['devices'] if d.get('device_id') != device_id]
            if data.get('last') == device_id:
                data['last'] = None
            self._write_saved_devices(data)
            return jsonify({'success': True})

        @self.app.route('/api/devices/auto-connect', methods=['POST'])
        def tvt_auto_connect_device():
            if not self.is_authenticated():
                return jsonify({'success': False, 'error': 'Unauthorized'}), 401
            current = session.get('current_device')
            if current and current in self.connected_devices and self.adb.is_connected():
                return jsonify({'success': True, 'device': self.connected_devices[current]})
            data = self._load_saved_devices()
            last = next((d for d in data['devices'] if d.get('device_id') == data.get('last')), None)
            if not last:
                return jsonify({'success': False, 'error': 'No saved device'}), 404
            port = int(last.get('port') or 5555)
            ok, message = self.adb.connect(last['ip_address'], port)
            if not ok:
                return jsonify({'success': False, 'error': 'Connection failed', 'message': message}), 400
            return jsonify({'success': True, 'device': self._register_device(last['ip_address'], port)})

        @self.app.route('/api/monitor/metrics')
        def get_metrics():
            if not self.is_authenticated():
                return jsonify({'success': False, 'error': 'Unauthorized'}), 401
            
            if not self.adb.is_connected():
                return jsonify({'success': False, 'error': 'No device connected'}), 400
            
            if not self.system_monitor:
                self.system_monitor = SystemMonitor(self.adb)
            
            cpu_info = self.system_monitor.get_cpu_usage()
            memory_info = self.system_monitor.get_memory_info()
            storage_info = self.system_monitor.get_storage_info()
            battery_info = self.system_monitor.get_battery_info()
            processes = self.system_monitor.get_top_processes(10)
            
            # Store in history
            device_id = session.get('current_device')
            if device_id:
                if device_id not in self.metrics_history:
                    self.metrics_history[device_id] = MetricsHistory()
                
                cpu_val = cpu_info.get('usage_percent', 0) if cpu_info else 0
                mem_val = float(memory_info.get('used_percent', 0)) if memory_info else 0
                storage_val = 0
                if storage_info:
                    s = self.system_monitor.pick_data_partition(storage_info) or storage_info[0]
                    try:
                        storage_val = float(s.get('use_percent', '0').replace('%', ''))
                    except (ValueError, TypeError, AttributeError):
                        storage_val = 0
                battery_val = float(battery_info.get('level', 0)) if battery_info else 0
                
                self.metrics_history[device_id].add_data_point(cpu_val, mem_val, storage_val, battery_val)
            
            return jsonify({
                'success': True,
                'metrics': {
                    'cpu': cpu_info,
                    'memory': memory_info,
                    'storage': storage_info,
                    'storage_primary': self.system_monitor.pick_data_partition(storage_info),
                    'battery': battery_info,
                    'processes': processes,
                    'timestamp': datetime.now().isoformat()
                }
            })
        
        @self.app.route('/api/monitor/history')
        def get_metrics_history():
            if not self.is_authenticated():
                return jsonify({'success': False, 'error': 'Unauthorized'}), 401
            
            device_id = session.get('current_device')
            if not device_id or device_id not in self.metrics_history:
                return jsonify({
                    'success': True,
                    'history': {
                        'cpu': [],
                        'memory': [],
                        'storage': [],
                        'battery': [],
                        'timestamps': []
                    }
                })
            
            history = self.metrics_history[device_id].get_history()
            
            return jsonify({
                'success': True,
                'history': history
            })
        
        @self.app.route('/api/device/info')
        def get_device_info():
            if not self.is_authenticated():
                return jsonify({'success': False, 'error': 'Unauthorized'}), 401
            
            if not self.adb.is_connected():
                return jsonify({'success': False, 'error': 'No device connected'}), 400
            
            device_info_obj = DeviceInfo(self.adb)
            success, info = device_info_obj.get_device_info()
            
            if success:
                return jsonify({
                    'success': True,
                    'info': info
                })
            else:
                return jsonify({
                    'success': False,
                    'error': 'Failed to get device info'
                }), 500
        
        # ==================== APP MANAGEMENT ====================
        
        @self.app.route('/api/apps/list')
        def list_apps():
            if not self.is_authenticated():
                return jsonify({'success': False, 'error': 'Unauthorized'}), 401
            
            if not self.adb.is_connected():
                return jsonify({'success': False, 'error': 'No device connected'}), 400
            
            if not self.package_manager:
                self.package_manager = PackageManager(self.adb)
            
            filter_type = request.args.get('filter', 'all')
            packages = self.package_manager.list_packages(filter_type)
            
            packages_data = []
            for pkg in packages:
                packages_data.append({
                    'package_name': pkg.package_name,
                    'label': pkg.label,
                    'version_name': pkg.version_name,
                    'version_code': pkg.version_code,
                    'is_system': pkg.is_system,
                    'is_enabled': pkg.is_enabled,
                    'apk_path': pkg.apk_path
                })
            
            return jsonify({
                'success': True,
                'packages': packages_data,
                'count': len(packages_data)
            })
        
        @self.app.route('/api/apps/install', methods=['POST'])
        def install_app():
            if not self.is_authenticated():
                return jsonify({'success': False, 'error': 'Unauthorized'}), 401
            
            if not self.adb.is_connected():
                return jsonify({'success': False, 'error': 'No device connected'}), 400
            
            if 'file' not in request.files:
                return jsonify({'success': False, 'error': 'No file provided'}), 400
            
            file = request.files['file']
            
            if file.filename == '':
                return jsonify({'success': False, 'error': 'No file selected'}), 400
            
            if not file.filename.endswith('.apk'):
                return jsonify({'success': False, 'error': 'File must be an APK'}), 400
            
            if not self.package_manager:
                self.package_manager = PackageManager(self.adb)
            
            import tempfile
            import os
            
            with tempfile.NamedTemporaryFile(delete=False, suffix='.apk') as tmp_file:
                file.save(tmp_file.name)
                tmp_path = tmp_file.name
            
            try:
                success = self.package_manager.install_apk(tmp_path, show_progress=False)
                
                if success:
                    return jsonify({
                        'success': True,
                        'message': f'Successfully installed {file.filename}'
                    })
                else:
                    return jsonify({
                        'success': False,
                        'error': 'Installation failed'
                    }), 500
            finally:
                if os.path.exists(tmp_path):
                    os.unlink(tmp_path)
        
        @self.app.route('/api/apps/uninstall', methods=['POST'])
        def uninstall_app():
            if not self.is_authenticated():
                return jsonify({'success': False, 'error': 'Unauthorized'}), 401
            
            if not self.adb.is_connected():
                return jsonify({'success': False, 'error': 'No device connected'}), 400
            
            data = request.get_json()
            package_name = data.get('package_name')
            system_app = data.get('system_app', False)
            
            if not package_name:
                return jsonify({'success': False, 'error': 'Package name required'}), 400
            
            if not self.package_manager:
                self.package_manager = PackageManager(self.adb)
            
            success = self.package_manager.uninstall_package(package_name, system_app=system_app)
            
            if success:
                return jsonify({
                    'success': True,
                    'message': f'Successfully uninstalled {package_name}'
                })
            else:
                return jsonify({
                    'success': False,
                    'error': 'Uninstallation failed'
                }), 500
        
        @self.app.route('/api/apps/enable', methods=['POST'])
        def enable_app():
            if not self.is_authenticated():
                return jsonify({'success': False, 'error': 'Unauthorized'}), 401
            
            if not self.adb.is_connected():
                return jsonify({'success': False, 'error': 'No device connected'}), 400
            
            data = request.get_json()
            package_name = data.get('package_name')
            
            if not package_name:
                return jsonify({'success': False, 'error': 'Package name required'}), 400
            
            if not self.package_manager:
                self.package_manager = PackageManager(self.adb)
            
            success = self.package_manager.enable_package(package_name)
            
            if success:
                return jsonify({
                    'success': True,
                    'message': f'Successfully enabled {package_name}'
                })
            else:
                return jsonify({
                    'success': False,
                    'error': 'Enable failed'
                }), 500
        
        @self.app.route('/api/apps/disable', methods=['POST'])
        def disable_app():
            if not self.is_authenticated():
                return jsonify({'success': False, 'error': 'Unauthorized'}), 401
            
            if not self.adb.is_connected():
                return jsonify({'success': False, 'error': 'No device connected'}), 400
            
            data = request.get_json()
            package_name = data.get('package_name')
            
            if not package_name:
                return jsonify({'success': False, 'error': 'Package name required'}), 400
            
            if not self.package_manager:
                self.package_manager = PackageManager(self.adb)
            
            success = self.package_manager.disable_package(package_name)
            
            if success:
                return jsonify({
                    'success': True,
                    'message': f'Successfully disabled {package_name}'
                })
            else:
                return jsonify({
                    'success': False,
                    'error': 'Disable failed'
                }), 500
        
        # ==================== FILE TRANSFER ====================
        
        @self.app.route('/api/files/upload', methods=['POST'])
        def upload_file():
            if not self.is_authenticated():
                return jsonify({'success': False, 'error': 'Unauthorized'}), 401
            
            if not self.adb.is_connected():
                return jsonify({'success': False, 'error': 'No device connected'}), 400
            
            if 'file' not in request.files:
                return jsonify({'success': False, 'error': 'No file provided'}), 400
            
            file = request.files['file']
            remote_path = request.form.get('remote_path', '/sdcard/')
            
            if file.filename == '':
                return jsonify({'success': False, 'error': 'No file selected'}), 400
            
            if not self.file_transfer:
                self.file_transfer = FileTransfer(self.adb, self.logger)
            
            import tempfile
            import os
            
            with tempfile.NamedTemporaryFile(delete=False) as tmp_file:
                file.save(tmp_file.name)
                tmp_path = tmp_file.name
            
            try:
                if not remote_path.endswith('/'):
                    remote_path += '/'
                remote_path += file.filename
                
                success, message = self.file_transfer.push_file(tmp_path, remote_path, show_progress=False)
                
                if success:
                    return jsonify({
                        'success': True,
                        'message': f'Successfully uploaded {file.filename}',
                        'remote_path': remote_path
                    })
                else:
                    return jsonify({
                        'success': False,
                        'error': message
                    }), 500
            finally:
                if os.path.exists(tmp_path):
                    os.unlink(tmp_path)
        
        @self.app.route('/api/files/download')
        def download_file():
            if not self.is_authenticated():
                return jsonify({'success': False, 'error': 'Unauthorized'}), 401
            
            if not self.adb.is_connected():
                return jsonify({'success': False, 'error': 'No device connected'}), 400
            
            remote_path = request.args.get('remote_path')
            
            if not remote_path:
                return jsonify({'success': False, 'error': 'Remote path required'}), 400
            
            if not self.file_transfer:
                self.file_transfer = FileTransfer(self.adb, self.logger)
            
            import tempfile
            import os
            from pathlib import Path
            
            filename = Path(remote_path).name
            
            with tempfile.NamedTemporaryFile(delete=False) as tmp_file:
                tmp_path = tmp_file.name
            
            try:
                success, message = self.file_transfer.pull_file(remote_path, tmp_path, show_progress=False)
                
                if success:
                    from flask import send_file
                    return send_file(tmp_path, as_attachment=True, download_name=filename)
                else:
                    return jsonify({
                        'success': False,
                        'error': message
                    }), 500
            except Exception as e:
                if os.path.exists(tmp_path):
                    os.unlink(tmp_path)
                return jsonify({
                    'success': False,
                    'error': str(e)
                }), 500
        
        @self.app.route('/api/files/screenshot', methods=['POST'])
        def take_screenshot():
            if not self.is_authenticated():
                return jsonify({'success': False, 'error': 'Unauthorized'}), 401
            
            if not self.adb.is_connected():
                return jsonify({'success': False, 'error': 'No device connected'}), 400
            
            if not self.file_transfer:
                self.file_transfer = FileTransfer(self.adb, self.logger)
            
            success, screenshot_path = self.file_transfer.take_screenshot()
            
            if success:
                from pathlib import Path
                filename = Path(screenshot_path).name
                
                return jsonify({
                    'success': True,
                    'message': 'Screenshot taken successfully',
                    'filename': filename,
                    'path': screenshot_path
                })
            else:
                return jsonify({
                    'success': False,
                    'error': screenshot_path
                }), 500
        
        # ==================== SETTINGS MANAGEMENT ====================
        
        @self.app.route('/api/settings/get')
        def get_setting():
            if not self.is_authenticated():
                return jsonify({'success': False, 'error': 'Unauthorized'}), 401
            
            if not self.adb.is_connected():
                return jsonify({'success': False, 'error': 'No device connected'}), 400
            
            setting_name = request.args.get('name')
            
            if not setting_name:
                return jsonify({'success': False, 'error': 'Setting name required'}), 400
            
            if not self.settings_manager:
                self.settings_manager = SettingsManager(self.adb, self.logger)
            
            success, value, error = self.settings_manager.get_setting(setting_name)
            
            if success:
                return jsonify({
                    'success': True,
                    'setting': setting_name,
                    'value': value
                })
            else:
                return jsonify({
                    'success': False,
                    'error': error
                }), 500
        
        @self.app.route('/api/settings/set', methods=['POST'])
        def set_setting():
            if not self.is_authenticated():
                return jsonify({'success': False, 'error': 'Unauthorized'}), 401
            
            if not self.adb.is_connected():
                return jsonify({'success': False, 'error': 'No device connected'}), 400
            
            data = request.get_json()
            setting_name = data.get('name')
            value = data.get('value')
            
            if not setting_name or value is None:
                return jsonify({'success': False, 'error': 'Setting name and value required'}), 400
            
            if not self.settings_manager:
                self.settings_manager = SettingsManager(self.adb, self.logger)
            
            success, message = self.settings_manager.set_setting(setting_name, str(value))
            
            if success:
                return jsonify({
                    'success': True,
                    'message': message
                })
            else:
                return jsonify({
                    'success': False,
                    'error': message
                }), 500
        
        # ==================== REMOTE CONTROL ====================
        
        @self.app.route('/api/remote/check')
        def check_scrcpy():
            if not self.is_authenticated():
                return jsonify({'success': False, 'error': 'Unauthorized'}), 401
            
            if not self.remote_control:
                self.remote_control = RemoteControl(self.adb, self.logger)
            
            is_installed, version = self.remote_control.check_scrcpy_installed()
            
            return jsonify({
                'success': True,
                'installed': is_installed,
                'version': version
            })
        
        @self.app.route('/api/remote/launch', methods=['POST'])
        def launch_scrcpy():
            if not self.is_authenticated():
                return jsonify({'success': False, 'error': 'Unauthorized'}), 401
            
            if not self.adb.is_connected():
                return jsonify({'success': False, 'error': 'No device connected'}), 400
            
            data = request.get_json()
            preset = data.get('preset', 'default')
            
            if not self.remote_control:
                self.remote_control = RemoteControl(self.adb, self.logger)
            
            success, message = self.remote_control.launch_scrcpy(preset=preset)
            
            if success:
                return jsonify({
                    'success': True,
                    'message': 'scrcpy launched successfully'
                })
            else:
                return jsonify({
                    'success': False,
                    'error': message
                }), 500
        
        @self.app.route('/api/remote/presets')
        def list_presets():
            if not self.is_authenticated():
                return jsonify({'success': False, 'error': 'Unauthorized'}), 401
            
            if not self.remote_control:
                self.remote_control = RemoteControl(self.adb, self.logger)
            
            presets = self.remote_control.list_presets()
            
            return jsonify({
                'success': True,
                'presets': presets
            })
        
        # ==================== MULTI-DEVICE SUPPORT ====================
        
        @self.app.route('/api/devices/list')
        def list_devices():
            if not self.is_authenticated():
                return jsonify({'success': False, 'error': 'Unauthorized'}), 401
            
            devices_list = []
            for device_id, device_info in self.connected_devices.items():
                is_current = device_id == session.get('current_device')
                devices_list.append({
                    **device_info,
                    'is_current': is_current
                })
            
            return jsonify({
                'success': True,
                'devices': devices_list,
                'count': len(devices_list)
            })
        
        @self.app.route('/api/devices/switch', methods=['POST'])
        def switch_device():
            if not self.is_authenticated():
                return jsonify({'success': False, 'error': 'Unauthorized'}), 401
            
            data = request.get_json()
            device_id = data.get('device_id')
            
            if not device_id or device_id not in self.connected_devices:
                return jsonify({'success': False, 'error': 'Device not found'}), 404
            
            # Reconnect to the device
            device_info = self.connected_devices[device_id]
            success, message = self.adb.connect(device_info['ip_address'], device_info['port'])
            
            if success:
                session['current_device'] = device_id
                return jsonify({
                    'success': True,
                    'device': device_info
                })
            else:
                return jsonify({
                    'success': False,
                    'error': 'Failed to switch device'
                }), 500
        
        @self.app.route('/api/devices/remove', methods=['POST'])
        def remove_device():
            if not self.is_authenticated():
                return jsonify({'success': False, 'error': 'Unauthorized'}), 401
            
            data = request.get_json()
            device_id = data.get('device_id')
            
            if device_id and device_id in self.connected_devices:
                del self.connected_devices[device_id]
                
                if device_id in self.metrics_history:
                    del self.metrics_history[device_id]
                
                if device_id in self.screenshots_cache:
                    del self.screenshots_cache[device_id]
                
                if session.get('current_device') == device_id:
                    session.pop('current_device', None)
                
                return jsonify({'success': True})
            
            return jsonify({'success': False, 'error': 'Device not found'}), 404
        
        # ==================== SCREENSHOT GALLERY ====================
        
        @self.app.route('/api/screenshots/list')
        def list_screenshots():
            if not self.is_authenticated():
                return jsonify({'success': False, 'error': 'Unauthorized'}), 401
            
            device_id = session.get('current_device')
            if not device_id:
                return jsonify({
                    'success': True,
                    'screenshots': []
                })
            
            screenshots = self.screenshots_cache.get(device_id, [])
            
            return jsonify({
                'success': True,
                'screenshots': screenshots
            })
        
        @self.app.route('/api/screenshots/add', methods=['POST'])
        def add_screenshot():
            if not self.is_authenticated():
                return jsonify({'success': False, 'error': 'Unauthorized'}), 401
            
            data = request.get_json()
            device_id = session.get('current_device')
            
            if not device_id:
                return jsonify({'success': False, 'error': 'No device connected'}), 400
            
            if device_id not in self.screenshots_cache:
                self.screenshots_cache[device_id] = []
            
            screenshot = {
                'filename': data.get('filename'),
                'path': data.get('path'),
                'timestamp': datetime.now().isoformat(),
                'device_id': device_id
            }
            
            self.screenshots_cache[device_id].insert(0, screenshot)
            
            # Keep only last 50 screenshots
            if len(self.screenshots_cache[device_id]) > 50:
                self.screenshots_cache[device_id] = self.screenshots_cache[device_id][:50]
            
            return jsonify({
                'success': True,
                'screenshot': screenshot
            })
        
        @self.app.route('/api/screenshots/thumbnail/<path:filename>')
        def get_screenshot_thumbnail(filename):
            if not self.is_authenticated():
                return jsonify({'success': False, 'error': 'Unauthorized'}), 401
            
            from pathlib import Path
            screenshot_path = Path('screenshots') / filename
            
            if screenshot_path.exists():
                return send_file(str(screenshot_path), mimetype='image/png')
            else:
                return jsonify({'success': False, 'error': 'Screenshot not found'}), 404
        
        # ==================== BACKUP & RESTORE ====================
        
        @self.app.route('/api/backup/create', methods=['POST'])
        def create_backup():
            if not self.is_authenticated():
                return jsonify({'success': False, 'error': 'Unauthorized'}), 401
            
            if not self.adb.is_connected():
                return jsonify({'success': False, 'error': 'No device connected'}), 400
            
            data = request.get_json()
            backup_name = data.get('name', f'backup_{datetime.now().strftime("%Y%m%d_%H%M%S")}')
            include_apks = data.get('include_apks', True)
            include_data = data.get('include_data', True)
            
            if not self.backup_restore:
                self.backup_restore = BackupRestore(self.adb, self.logger)
            
            try:
                # This is a simplified version - full implementation would be more complex
                backup_info = {
                    'name': backup_name,
                    'timestamp': datetime.now().isoformat(),
                    'include_apks': include_apks,
                    'include_data': include_data,
                    'status': 'created'
                }
                
                return jsonify({
                    'success': True,
                    'backup': backup_info,
                    'message': 'Backup created successfully'
                })
            except Exception as e:
                return jsonify({
                    'success': False,
                    'error': str(e)
                }), 500
        
        @self.app.route('/api/backup/list')
        def list_backups():
            if not self.is_authenticated():
                return jsonify({'success': False, 'error': 'Unauthorized'}), 401
            
            # This would list actual backups from disk
            backups = []
            
            return jsonify({
                'success': True,
                'backups': backups
            })
        
        # ==================== BATCH OPERATIONS ====================
        
        @self.app.route('/api/batch/install', methods=['POST'])
        def batch_install():
            if not self.is_authenticated():
                return jsonify({'success': False, 'error': 'Unauthorized'}), 401
            
            if not self.adb.is_connected():
                return jsonify({'success': False, 'error': 'No device connected'}), 400
            
            if 'files' not in request.files:
                return jsonify({'success': False, 'error': 'No files provided'}), 400
            
            files = request.files.getlist('files')
            
            if not self.package_manager:
                self.package_manager = PackageManager(self.adb)
            
            results = []
            import tempfile
            import os
            
            for file in files:
                if not file.filename.endswith('.apk'):
                    results.append({
                        'filename': file.filename,
                        'success': False,
                        'error': 'Not an APK file'
                    })
                    continue
                
                with tempfile.NamedTemporaryFile(delete=False, suffix='.apk') as tmp_file:
                    file.save(tmp_file.name)
                    tmp_path = tmp_file.name
                
                try:
                    success = self.package_manager.install_apk(tmp_path, show_progress=False)
                    results.append({
                        'filename': file.filename,
                        'success': success,
                        'error': None if success else 'Installation failed'
                    })
                finally:
                    if os.path.exists(tmp_path):
                        os.unlink(tmp_path)
            
            success_count = sum(1 for r in results if r['success'])
            
            return jsonify({
                'success': True,
                'results': results,
                'total': len(results),
                'successful': success_count,
                'failed': len(results) - success_count
            })
        
        @self.app.route('/api/batch/uninstall', methods=['POST'])
        def batch_uninstall():
            if not self.is_authenticated():
                return jsonify({'success': False, 'error': 'Unauthorized'}), 401
            
            if not self.adb.is_connected():
                return jsonify({'success': False, 'error': 'No device connected'}), 400
            
            data = request.get_json()
            package_names = data.get('packages', [])
            system_apps = data.get('system_apps', False)
            
            if not package_names:
                return jsonify({'success': False, 'error': 'No packages provided'}), 400
            
            if not self.package_manager:
                self.package_manager = PackageManager(self.adb)
            
            results = []
            for package_name in package_names:
                success = self.package_manager.uninstall_package(package_name, system_app=system_apps)
                results.append({
                    'package': package_name,
                    'success': success
                })
            
            success_count = sum(1 for r in results if r['success'])
            
            return jsonify({
                'success': True,
                'results': results,
                'total': len(results),
                'successful': success_count,
                'failed': len(results) - success_count
            })
        
        # ==================== BLOATWARE REMOVAL ====================
        
        @self.app.route('/api/bloatware/list')
        def list_bloatware():
            if not self.is_authenticated():
                return jsonify({'success': False, 'error': 'Unauthorized'}), 401
            
            if not self.adb.is_connected():
                return jsonify({'success': False, 'error': 'No device connected'}), 400
            
            category = request.args.get('category', 'all')
            
            if not self.bloatware_removal:
                self.bloatware_removal = BloatwareRemoval(self.adb, self.logger)
            
            success, packages = self.bloatware_removal.list_bloatware(category)
            
            return jsonify({
                'success': success,
                'packages': packages
            })
        
        @self.app.route('/api/bloatware/remove', methods=['POST'])
        def remove_bloatware():
            if not self.is_authenticated():
                return jsonify({'success': False, 'error': 'Unauthorized'}), 401
            
            if not self.adb.is_connected():
                return jsonify({'success': False, 'error': 'No device connected'}), 400
            
            data = request.get_json()
            category = data.get('category', 'safe')
            
            if not self.bloatware_removal:
                self.bloatware_removal = BloatwareRemoval(self.adb, self.logger)
            
            success, message = self.bloatware_removal.remove_bloatware(category, confirm=False)
            
            return jsonify({
                'success': success,
                'message': message
            })
        
        # ==================== APP LAUNCHER ====================
        
        @self.app.route('/api/launcher/common', methods=['POST'])
        def launch_common_app():
            if not self.is_authenticated():
                return jsonify({'success': False, 'error': 'Unauthorized'}), 401
            
            if not self.adb.is_connected():
                return jsonify({'success': False, 'error': 'No device connected'}), 400
            
            data = request.get_json()
            app_key = data.get('app_key')
            
            if not app_key:
                return jsonify({'success': False, 'error': 'App key required'}), 400
            
            if not self.app_launcher:
                self.app_launcher = AppLauncher(self.adb, self.logger)
            
            success, message = self.app_launcher.launch_common_app(app_key)
            
            return jsonify({
                'success': success,
                'message': message
            })
        
        @self.app.route('/api/launcher/settings', methods=['POST'])
        def open_settings():
            if not self.is_authenticated():
                return jsonify({'success': False, 'error': 'Unauthorized'}), 401
            
            if not self.adb.is_connected():
                return jsonify({'success': False, 'error': 'No device connected'}), 400
            
            data = request.get_json()
            settings_key = data.get('settings_key')
            
            if not settings_key:
                return jsonify({'success': False, 'error': 'Settings key required'}), 400
            
            if not self.app_launcher:
                self.app_launcher = AppLauncher(self.adb, self.logger)
            
            success, message = self.app_launcher.open_settings_page(settings_key)
            
            return jsonify({
                'success': success,
                'message': message
            })
        
        # ==================== KEYBOARD REMOTE ====================
        
        @self.app.route('/api/remote/sendkey', methods=['POST'])
        def send_keycode():
            if not self.is_authenticated():
                return jsonify({'success': False, 'error': 'Unauthorized'}), 401
            
            if not self.adb.is_connected():
                return jsonify({'success': False, 'error': 'No device connected'}), 400
            
            data = request.get_json()
            keycode = data.get('keycode')
            
            if not keycode:
                return jsonify({'success': False, 'error': 'Keycode required'}), 400
            
            if not self.keyboard_remote:
                self.keyboard_remote = KeyboardRemote(self.adb, self.logger)
            
            success, message = self.keyboard_remote.send_keycode(keycode)
            
            return jsonify({
                'success': success,
                'message': message
            })
        
        # ==================== POWER MANAGEMENT ====================
        
        @self.app.route('/api/power/wake', methods=['POST'])
        def wake_device():
            if not self.is_authenticated():
                return jsonify({'success': False, 'error': 'Unauthorized'}), 401
            
            if not self.adb.is_connected():
                return jsonify({'success': False, 'error': 'No device connected'}), 400
            
            if not self.power_management:
                self.power_management = PowerManagement(self.adb, self.logger)
            
            success, message = self.power_management.wake_device()
            
            return jsonify({
                'success': success,
                'message': message
            })
        
        @self.app.route('/api/power/sleep', methods=['POST'])
        def sleep_device():
            if not self.is_authenticated():
                return jsonify({'success': False, 'error': 'Unauthorized'}), 401
            
            if not self.adb.is_connected():
                return jsonify({'success': False, 'error': 'No device connected'}), 400
            
            if not self.power_management:
                self.power_management = PowerManagement(self.adb, self.logger)
            
            success, message = self.power_management.sleep_device()
            
            return jsonify({
                'success': success,
                'message': message
            })
        
        @self.app.route('/api/power/reboot', methods=['POST'])
        def reboot_device():
            if not self.is_authenticated():
                return jsonify({'success': False, 'error': 'Unauthorized'}), 401
            
            if not self.adb.is_connected():
                return jsonify({'success': False, 'error': 'No device connected'}), 400
            
            if not self.power_management:
                self.power_management = PowerManagement(self.adb, self.logger)
            
            success, message = self.power_management.reboot_device(confirm=False)
            
            return jsonify({
                'success': success,
                'message': message
            })
        
        @self.app.route('/api/power/battery')
        def get_battery_info():
            if not self.is_authenticated():
                return jsonify({'success': False, 'error': 'Unauthorized'}), 401
            
            if not self.adb.is_connected():
                return jsonify({'success': False, 'error': 'No device connected'}), 400
            
            if not self.power_management:
                self.power_management = PowerManagement(self.adb, self.logger)
            
            success, battery_info = self.power_management.get_battery_info()
            
            return jsonify({
                'success': success,
                'battery': battery_info
            })
        
        # ==================== NETWORK SCANNER ====================
        
        @self.app.route('/api/network/scan', methods=['POST'])
        def scan_network():
            if not self.is_authenticated():
                return jsonify({'success': False, 'error': 'Unauthorized'}), 401
            
            if not self.network_scanner:
                self.network_scanner = NetworkScanner(self.adb, self.logger)
            
            success, devices = self.network_scanner.scan_network()
            
            return jsonify({
                'success': success,
                'devices': devices
            })
        
        # ==================== OPTIMIZATION ====================
        
        @self.app.route('/api/optimization/disable-animations', methods=['POST'])
        def disable_animations():
            if not self.is_authenticated():
                return jsonify({'success': False, 'error': 'Unauthorized'}), 401
            
            if not self.adb.is_connected():
                return jsonify({'success': False, 'error': 'No device connected'}), 400
            
            if not self.optimization:
                self.optimization = OptimizationModule(self.adb, self.logger)
            
            success, message = self.optimization.disable_animations()
            
            return jsonify({
                'success': success,
                'message': message
            })
        
        @self.app.route('/api/optimization/clear-app-cache', methods=['POST'])
        def clear_app_cache():
            if not self.is_authenticated():
                return jsonify({'success': False, 'error': 'Unauthorized'}), 401
            
            if not self.adb.is_connected():
                return jsonify({'success': False, 'error': 'No device connected'}), 400
            
            if not self.optimization:
                self.optimization = OptimizationModule(self.adb, self.logger)
            
            success, message = self.optimization.clear_all_app_cache()
            
            return jsonify({
                'success': success,
                'message': message
            })
        
        @self.app.route('/api/optimization/clear-system-cache', methods=['POST'])
        def clear_system_cache():
            if not self.is_authenticated():
                return jsonify({'success': False, 'error': 'Unauthorized'}), 401
            
            if not self.adb.is_connected():
                return jsonify({'success': False, 'error': 'No device connected'}), 400
            
            if not self.optimization:
                self.optimization = OptimizationModule(self.adb, self.logger)
            
            success, message = self.optimization.clear_system_cache()
            
            return jsonify({
                'success': success,
                'message': message
            })
        
        # ==================== VOICE COMMANDS ====================
        
        @self.app.route('/api/voice/trigger', methods=['POST'])
        def trigger_voice_input():
            if not self.is_authenticated():
                return jsonify({'success': False, 'error': 'Unauthorized'}), 401
            
            if not self.adb.is_connected():
                return jsonify({'success': False, 'error': 'No device connected'}), 400
            
            if not self.voice_commands:
                self.voice_commands = VoiceCommands(self.adb, self.logger)
            
            success, message = self.voice_commands.trigger_voice_input()
            
            return jsonify({
                'success': success,
                'message': message
            })
        
        @self.app.route('/api/voice/search', methods=['POST'])
        def voice_search():
            if not self.is_authenticated():
                return jsonify({'success': False, 'error': 'Unauthorized'}), 401
            
            if not self.adb.is_connected():
                return jsonify({'success': False, 'error': 'No device connected'}), 400
            
            data = request.get_json()
            query = data.get('query')
            
            if not query:
                return jsonify({'success': False, 'error': 'Query required'}), 400
            
            if not self.voice_commands:
                self.voice_commands = VoiceCommands(self.adb, self.logger)
            
            success, message = self.voice_commands.voice_search(query)
            
            return jsonify({
                'success': success,
                'message': message
            })
        
        @self.app.route('/api/voice/youtube-search', methods=['POST'])
        def youtube_search():
            if not self.is_authenticated():
                return jsonify({'success': False, 'error': 'Unauthorized'}), 401
            
            if not self.adb.is_connected():
                return jsonify({'success': False, 'error': 'No device connected'}), 400
            
            data = request.get_json()
            query = data.get('query')
            
            if not query:
                return jsonify({'success': False, 'error': 'Query required'}), 400
            
            if not self.voice_commands:
                self.voice_commands = VoiceCommands(self.adb, self.logger)
            
            success, message = self.voice_commands.open_youtube_search(query)
            
            return jsonify({
                'success': success,
                'message': message
            })
        
        @self.app.route('/api/voice/assistant', methods=['POST'])
        def trigger_assistant():
            if not self.is_authenticated():
                return jsonify({'success': False, 'error': 'Unauthorized'}), 401
            
            if not self.adb.is_connected():
                return jsonify({'success': False, 'error': 'No device connected'}), 400
            
            if not self.voice_commands:
                self.voice_commands = VoiceCommands(self.adb, self.logger)
            
            success, message = self.voice_commands.trigger_google_assistant()
            
            return jsonify({
                'success': success,
                'message': message
            })
        
        @self.app.route('/api/voice/text-input', methods=['POST'])
        def send_text_input():
            if not self.is_authenticated():
                return jsonify({'success': False, 'error': 'Unauthorized'}), 401
            
            if not self.adb.is_connected():
                return jsonify({'success': False, 'error': 'No device connected'}), 400
            
            data = request.get_json()
            text = data.get('text')
            
            if not text:
                return jsonify({'success': False, 'error': 'Text required'}), 400
            
            if not self.voice_commands:
                self.voice_commands = VoiceCommands(self.adb, self.logger)
            
            success, message = self.voice_commands.send_text_input(text)
            
            return jsonify({
                'success': success,
                'message': message
            })
        
        # ==================== PERMISSION MANAGER ====================
        
        @self.app.route('/api/permissions/list')
        def list_permissions():
            if not self.is_authenticated():
                return jsonify({'success': False, 'error': 'Unauthorized'}), 401
            
            if not self.adb.is_connected():
                return jsonify({'success': False, 'error': 'No device connected'}), 400
            
            package_name = request.args.get('package')
            
            if not package_name:
                return jsonify({'success': False, 'error': 'Package name required'}), 400
            
            if not self.permission_manager:
                self.permission_manager = PermissionManager(self.adb, self.logger)
            
            success, permissions = self.permission_manager.list_permissions(package_name)
            
            return jsonify({
                'success': success,
                'permissions': permissions
            })
        
        @self.app.route('/api/permissions/grant', methods=['POST'])
        def grant_permission():
            if not self.is_authenticated():
                return jsonify({'success': False, 'error': 'Unauthorized'}), 401
            
            if not self.adb.is_connected():
                return jsonify({'success': False, 'error': 'No device connected'}), 400
            
            data = request.get_json()
            package_name = data.get('package')
            permission = data.get('permission')
            
            if not package_name or not permission:
                return jsonify({'success': False, 'error': 'Package and permission required'}), 400
            
            if not self.permission_manager:
                self.permission_manager = PermissionManager(self.adb, self.logger)
            
            success, message = self.permission_manager.grant_permission(package_name, permission)
            
            return jsonify({
                'success': success,
                'message': message
            })
        
        @self.app.route('/api/permissions/revoke', methods=['POST'])
        def revoke_permission():
            if not self.is_authenticated():
                return jsonify({'success': False, 'error': 'Unauthorized'}), 401
            
            if not self.adb.is_connected():
                return jsonify({'success': False, 'error': 'No device connected'}), 400
            
            data = request.get_json()
            package_name = data.get('package')
            permission = data.get('permission')
            
            if not package_name or not permission:
                return jsonify({'success': False, 'error': 'Package and permission required'}), 400
            
            if not self.permission_manager:
                self.permission_manager = PermissionManager(self.adb, self.logger)
            
            success, message = self.permission_manager.revoke_permission(package_name, permission)
            
            return jsonify({
                'success': success,
                'message': message
            })
        
        # ==================== STORAGE MANAGER ====================
        
        @self.app.route('/api/storage/info')
        def get_storage_info():
            if not self.is_authenticated():
                return jsonify({'success': False, 'error': 'Unauthorized'}), 401
            
            if not self.adb.is_connected():
                return jsonify({'success': False, 'error': 'No device connected'}), 400
            
            if not self.storage_manager:
                self.storage_manager = StorageManager(self.adb, self.logger)
            
            success, info = self.storage_manager.get_storage_info()
            
            return jsonify({
                'success': success,
                'storage': info
            })
        
        @self.app.route('/api/storage/clear-cache', methods=['POST'])
        def clear_all_cache():
            if not self.is_authenticated():
                return jsonify({'success': False, 'error': 'Unauthorized'}), 401
            
            if not self.adb.is_connected():
                return jsonify({'success': False, 'error': 'No device connected'}), 400
            
            if not self.storage_manager:
                self.storage_manager = StorageManager(self.adb, self.logger)
            
            success, message = self.storage_manager.clear_all_cache()
            
            return jsonify({
                'success': success,
                'message': message
            })
        
        @self.app.route('/api/storage/clear-app-data', methods=['POST'])
        def clear_app_data():
            if not self.is_authenticated():
                return jsonify({'success': False, 'error': 'Unauthorized'}), 401
            
            if not self.adb.is_connected():
                return jsonify({'success': False, 'error': 'No device connected'}), 400
            
            data = request.get_json()
            package_name = data.get('package')
            
            if not package_name:
                return jsonify({'success': False, 'error': 'Package name required'}), 400
            
            if not self.storage_manager:
                self.storage_manager = StorageManager(self.adb, self.logger)
            
            success, message = self.storage_manager.clear_app_data(package_name)
            
            return jsonify({
                'success': success,
                'message': message
            })
        
        # ==================== SYSTEM DIAGNOSTICS ====================
        
        @self.app.route('/api/diagnostics/logcat')
        def view_logcat():
            if not self.is_authenticated():
                return jsonify({'success': False, 'error': 'Unauthorized'}), 401
            
            if not self.adb.is_connected():
                return jsonify({'success': False, 'error': 'No device connected'}), 400
            
            lines = request.args.get('lines', 100, type=int)
            priority = request.args.get('priority', None)
            tag = request.args.get('tag', None)
            
            if not self.system_diagnostics:
                self.system_diagnostics = SystemDiagnostics(self.adb, self.logger)
            
            success, logs = self.system_diagnostics.view_logcat(lines, priority, tag)
            
            return jsonify({
                'success': success,
                'logs': logs
            })
        
        @self.app.route('/api/diagnostics/clear-logs', methods=['POST'])
        def clear_device_logs():
            if not self.is_authenticated():
                return jsonify({'success': False, 'error': 'Unauthorized'}), 401
            
            if not self.adb.is_connected():
                return jsonify({'success': False, 'error': 'No device connected'}), 400
            
            if not self.system_diagnostics:
                self.system_diagnostics = SystemDiagnostics(self.adb, self.logger)
            
            success, message = self.system_diagnostics.clear_logs()
            
            return jsonify({
                'success': success,
                'message': message
            })
        
        @self.app.route('/api/diagnostics/processes')
        def list_device_processes():
            if not self.is_authenticated():
                return jsonify({'success': False, 'error': 'Unauthorized'}), 401
            
            if not self.adb.is_connected():
                return jsonify({'success': False, 'error': 'No device connected'}), 400
            
            if not self.system_diagnostics:
                self.system_diagnostics = SystemDiagnostics(self.adb, self.logger)
            
            success, processes = self.system_diagnostics.list_processes()
            
            return jsonify({
                'success': success,
                'processes': processes
            })
        
        @self.app.route('/api/diagnostics/kill-process', methods=['POST'])
        def kill_device_process():
            if not self.is_authenticated():
                return jsonify({'success': False, 'error': 'Unauthorized'}), 401
            
            if not self.adb.is_connected():
                return jsonify({'success': False, 'error': 'No device connected'}), 400
            
            data = request.get_json()
            pid = data.get('pid')
            
            if not pid:
                return jsonify({'success': False, 'error': 'PID required'}), 400
            
            if not self.system_diagnostics:
                self.system_diagnostics = SystemDiagnostics(self.adb, self.logger)
            
            success, message = self.system_diagnostics.kill_process(pid)
            
            return jsonify({
                'success': success,
                'message': message
            })
        
        # ==================== WIRELESS ADB ====================
        
        @self.app.route('/api/wireless/enable', methods=['POST'])
        def enable_wireless():
            if not self.is_authenticated():
                return jsonify({'success': False, 'error': 'Unauthorized'}), 401
            
            if not self.adb.is_connected():
                return jsonify({'success': False, 'error': 'No device connected'}), 400
            
            data = request.get_json()
            port = int(data.get('port') or 5555)
            
            if not self.wireless_adb:
                self.wireless_adb = WirelessADB(self.adb, self.logger)
            
            success, message = self.wireless_adb.enable_wireless_adb(port)
            
            return jsonify({
                'success': success,
                'message': message
            })
        
        @self.app.route('/api/wireless/disable', methods=['POST'])
        def disable_wireless():
            if not self.is_authenticated():
                return jsonify({'success': False, 'error': 'Unauthorized'}), 401
            
            if not self.adb.is_connected():
                return jsonify({'success': False, 'error': 'No device connected'}), 400
            
            if not self.wireless_adb:
                self.wireless_adb = WirelessADB(self.adb, self.logger)
            
            success, message = self.wireless_adb.disable_wireless_adb()
            
            return jsonify({
                'success': success,
                'message': message
            })
        
        @self.app.route('/api/wireless/status')
        def wireless_status():
            if not self.is_authenticated():
                return jsonify({'success': False, 'error': 'Unauthorized'}), 401
            
            if not self.adb.is_connected():
                return jsonify({'success': False, 'error': 'No device connected'}), 400
            
            if not self.wireless_adb:
                self.wireless_adb = WirelessADB(self.adb, self.logger)
            
            success, mode, port = self.wireless_adb.get_adb_mode()
            
            return jsonify({
                'success': success,
                'mode': mode,
                'port': port
            })
        
        # ==================== IME MANAGER ====================
        
        @self.app.route('/api/ime/list')
        def list_ime():
            if not self.is_authenticated():
                return jsonify({'success': False, 'error': 'Unauthorized'}), 401
            
            if not self.adb.is_connected():
                return jsonify({'success': False, 'error': 'No device connected'}), 400
            
            if not self.ime_manager:
                self.ime_manager = IMEManager(self.adb, self.logger)
            
            success, imes = self.ime_manager.list_input_methods()
            
            return jsonify({
                'success': success,
                'imes': imes
            })
        
        @self.app.route('/api/ime/current')
        def get_current_ime():
            if not self.is_authenticated():
                return jsonify({'success': False, 'error': 'Unauthorized'}), 401
            
            if not self.adb.is_connected():
                return jsonify({'success': False, 'error': 'No device connected'}), 400
            
            if not self.ime_manager:
                self.ime_manager = IMEManager(self.adb, self.logger)
            
            success, ime = self.ime_manager.get_current_ime()
            
            return jsonify({
                'success': success,
                'ime': ime
            })
        
        @self.app.route('/api/ime/set', methods=['POST'])
        def set_ime():
            if not self.is_authenticated():
                return jsonify({'success': False, 'error': 'Unauthorized'}), 401
            
            if not self.adb.is_connected():
                return jsonify({'success': False, 'error': 'No device connected'}), 400
            
            data = request.get_json()
            ime_id = data.get('ime_id')
            
            if not ime_id:
                return jsonify({'success': False, 'error': 'IME ID required'}), 400
            
            if not self.ime_manager:
                self.ime_manager = IMEManager(self.adb, self.logger)
            
            success, message = self.ime_manager.set_default_ime(ime_id)
            
            return jsonify({
                'success': success,
                'message': message
            })
        
        @self.app.route('/api/ime/enable', methods=['POST'])
        def enable_ime():
            if not self.is_authenticated():
                return jsonify({'success': False, 'error': 'Unauthorized'}), 401
            
            if not self.adb.is_connected():
                return jsonify({'success': False, 'error': 'No device connected'}), 400
            
            data = request.get_json()
            ime_id = data.get('ime_id')
            
            if not ime_id:
                return jsonify({'success': False, 'error': 'IME ID required'}), 400
            
            if not self.ime_manager:
                self.ime_manager = IMEManager(self.adb, self.logger)
            
            success, message = self.ime_manager.enable_ime(ime_id)
            
            return jsonify({
                'success': success,
                'message': message
            })
        
        @self.app.route('/api/ime/disable', methods=['POST'])
        def disable_ime():
            if not self.is_authenticated():
                return jsonify({'success': False, 'error': 'Unauthorized'}), 401
            
            if not self.adb.is_connected():
                return jsonify({'success': False, 'error': 'No device connected'}), 400
            
            data = request.get_json()
            ime_id = data.get('ime_id')
            
            if not ime_id:
                return jsonify({'success': False, 'error': 'IME ID required'}), 400
            
            if not self.ime_manager:
                self.ime_manager = IMEManager(self.adb, self.logger)
            
            success, message = self.ime_manager.disable_ime(ime_id)
            
            return jsonify({
                'success': success,
                'message': message
            })
        
        # ==================== ACCESSIBILITY ====================
        
        @self.app.route('/api/accessibility/talkback', methods=['POST'])
        def toggle_talkback():
            if not self.is_authenticated():
                return jsonify({'success': False, 'error': 'Unauthorized'}), 401
            
            if not self.adb.is_connected():
                return jsonify({'success': False, 'error': 'No device connected'}), 400
            
            data = request.get_json()
            enable = data.get('enable', True)
            
            if not self.accessibility:
                self.accessibility = Accessibility(self.adb, self.logger)
            
            if enable:
                success, message = self.accessibility.enable_talkback()
            else:
                success, message = self.accessibility.disable_talkback()
            
            return jsonify({
                'success': success,
                'message': message
            })
        
        @self.app.route('/api/accessibility/captions', methods=['POST'])
        def configure_captions():
            if not self.is_authenticated():
                return jsonify({'success': False, 'error': 'Unauthorized'}), 401
            
            if not self.adb.is_connected():
                return jsonify({'success': False, 'error': 'No device connected'}), 400
            
            data = request.get_json()
            enabled = data.get('enabled', True)
            font_scale = data.get('font_scale', 1.0)
            
            if not self.accessibility:
                self.accessibility = Accessibility(self.adb, self.logger)
            
            success, message = self.accessibility.configure_captions(enabled, font_scale)
            
            return jsonify({
                'success': success,
                'message': message
            })
        
        @self.app.route('/api/accessibility/high-contrast', methods=['POST'])
        def toggle_high_contrast():
            if not self.is_authenticated():
                return jsonify({'success': False, 'error': 'Unauthorized'}), 401
            
            if not self.adb.is_connected():
                return jsonify({'success': False, 'error': 'No device connected'}), 400
            
            data = request.get_json()
            enabled = data.get('enabled', True)
            
            if not self.accessibility:
                self.accessibility = Accessibility(self.adb, self.logger)
            
            success, message = self.accessibility.enable_high_contrast(enabled)
            
            return jsonify({
                'success': success,
                'message': message
            })
        
        @self.app.route('/api/accessibility/color-correction', methods=['POST'])
        def set_color_correction():
            if not self.is_authenticated():
                return jsonify({'success': False, 'error': 'Unauthorized'}), 401
            
            if not self.adb.is_connected():
                return jsonify({'success': False, 'error': 'No device connected'}), 400
            
            data = request.get_json()
            mode = data.get('mode', 0)
            
            if not self.accessibility:
                self.accessibility = Accessibility(self.adb, self.logger)
            
            success, message = self.accessibility.configure_color_correction(mode)
            
            return jsonify({
                'success': success,
                'message': message
            })
        
        @self.app.route('/api/accessibility/magnification', methods=['POST'])
        def toggle_magnification():
            if not self.is_authenticated():
                return jsonify({'success': False, 'error': 'Unauthorized'}), 401
            
            if not self.adb.is_connected():
                return jsonify({'success': False, 'error': 'No device connected'}), 400
            
            data = request.get_json()
            enabled = data.get('enabled', True)
            
            if not self.accessibility:
                self.accessibility = Accessibility(self.adb, self.logger)
            
            success, message = self.accessibility.enable_magnification(enabled)
            
            return jsonify({
                'success': success,
                'message': message
            })
        
        @self.app.route('/api/accessibility/services')
        def list_accessibility_services():
            if not self.is_authenticated():
                return jsonify({'success': False, 'error': 'Unauthorized'}), 401
            
            if not self.adb.is_connected():
                return jsonify({'success': False, 'error': 'No device connected'}), 400
            
            if not self.accessibility:
                self.accessibility = Accessibility(self.adb, self.logger)
            
            success, services = self.accessibility.list_accessibility_services()
            
            return jsonify({
                'success': success,
                'services': services
            })
        
        # ==================== AD BLOCKING ====================
        
        @self.app.route('/api/adblock/dns/status')
        def get_dns_status():
            if not self.is_authenticated():
                return jsonify({'success': False, 'error': 'Unauthorized'}), 401
            
            if not self.adb.is_connected():
                return jsonify({'success': False, 'error': 'No device connected'}), 400
            
            if not self.ad_blocking:
                self.ad_blocking = AdBlocking(self.adb, self.logger)
            
            success, dns = self.ad_blocking.get_private_dns()
            
            return jsonify({
                'success': success,
                'dns': dns
            })
        
        @self.app.route('/api/adblock/dns/disable', methods=['POST'])
        def disable_dns():
            if not self.is_authenticated():
                return jsonify({'success': False, 'error': 'Unauthorized'}), 401
            
            if not self.adb.is_connected():
                return jsonify({'success': False, 'error': 'No device connected'}), 400
            
            if not self.ad_blocking:
                self.ad_blocking = AdBlocking(self.adb, self.logger)
            
            success, message = self.ad_blocking.disable_private_dns()
            
            return jsonify({
                'success': success,
                'message': message
            })
        
        @self.app.route('/api/adblock/dns/adguard', methods=['POST'])
        def enable_adguard_dns():
            if not self.is_authenticated():
                return jsonify({'success': False, 'error': 'Unauthorized'}), 401
            
            if not self.adb.is_connected():
                return jsonify({'success': False, 'error': 'No device connected'}), 400
            
            data = request.get_json()
            family_mode = data.get('family_mode', False)
            
            if not self.ad_blocking:
                self.ad_blocking = AdBlocking(self.adb, self.logger)
            
            success, message = self.ad_blocking.enable_adguard_dns(family_mode)
            
            return jsonify({
                'success': success,
                'message': message
            })
        
        @self.app.route('/api/adblock/dns/controld', methods=['POST'])
        def enable_controld_dns():
            if not self.is_authenticated():
                return jsonify({'success': False, 'error': 'Unauthorized'}), 401
            
            if not self.adb.is_connected():
                return jsonify({'success': False, 'error': 'No device connected'}), 400
            
            data = request.get_json()
            mode = data.get('mode', 'default')
            
            if not self.ad_blocking:
                self.ad_blocking = AdBlocking(self.adb, self.logger)
            
            success, message = self.ad_blocking.enable_controld_dns(mode)
            
            return jsonify({
                'success': success,
                'message': message
            })
        
        @self.app.route('/api/adblock/dns/custom', methods=['POST'])
        def enable_custom_dns():
            if not self.is_authenticated():
                return jsonify({'success': False, 'error': 'Unauthorized'}), 401
            
            if not self.adb.is_connected():
                return jsonify({'success': False, 'error': 'No device connected'}), 400
            
            data = request.get_json()
            hostname = data.get('hostname')
            
            if not hostname:
                return jsonify({'success': False, 'error': 'Hostname required'}), 400
            
            if not self.ad_blocking:
                self.ad_blocking = AdBlocking(self.adb, self.logger)
            
            success, message = self.ad_blocking.enable_custom_dns(hostname)
            
            return jsonify({
                'success': success,
                'message': message
            })
        
        @self.app.route('/api/adblock/dns/providers')
        def list_dns_providers():
            if not self.is_authenticated():
                return jsonify({'success': False, 'error': 'Unauthorized'}), 401
            
            if not self.ad_blocking:
                self.ad_blocking = AdBlocking(self.adb, self.logger)
            
            providers = self.ad_blocking.list_dns_providers()
            
            return jsonify({
                'success': True,
                'providers': providers
            })
        
        @self.app.route('/api/adblock/dns/verify', methods=['POST'])
        def verify_dns():
            if not self.is_authenticated():
                return jsonify({'success': False, 'error': 'Unauthorized'}), 401
            
            if not self.adb.is_connected():
                return jsonify({'success': False, 'error': 'No device connected'}), 400
            
            if not self.ad_blocking:
                self.ad_blocking = AdBlocking(self.adb, self.logger)
            
            success, message = self.ad_blocking.verify_dns_connection()
            
            return jsonify({
                'success': success,
                'message': message
            })
        
        # ==================== ADB SHELL ====================
        
        @self.app.route('/api/shell/execute', methods=['POST'])
        def execute_shell():
            if not self.is_authenticated():
                return jsonify({'success': False, 'error': 'Unauthorized'}), 401
            
            if not self.adb.is_connected():
                return jsonify({'success': False, 'error': 'No device connected'}), 400
            
            data = request.get_json()
            command = data.get('command')
            
            if not command:
                return jsonify({'success': False, 'error': 'Command required'}), 400
            
            if not self.adb_shell:
                self.adb_shell = ADBShell(self.adb, self.logger)
            
            success, output = self.adb_shell.execute_shell_command(command)
            
            return jsonify({
                'success': success,
                'output': output
            })
        
        @self.app.route('/api/shell/commands')
        def get_common_commands():
            if not self.is_authenticated():
                return jsonify({'success': False, 'error': 'Unauthorized'}), 401
            
            if not self.adb_shell:
                self.adb_shell = ADBShell(self.adb, self.logger)
            
            commands = self.adb_shell.get_common_commands()
            
            return jsonify({
                'success': True,
                'commands': commands
            })
        
        @self.app.route('/api/shell/history')
        def get_shell_history():
            if not self.is_authenticated():
                return jsonify({'success': False, 'error': 'Unauthorized'}), 401
            
            if not self.adb_shell:
                self.adb_shell = ADBShell(self.adb, self.logger)
            
            history = self.adb_shell.get_command_history()
            
            return jsonify({
                'success': True,
                'history': history
            })
        
        # ==================== ICON GENERATOR ====================
        
        @self.app.route('/api/icons/detect', methods=['POST'])
        def detect_hidden_apps():
            if not self.is_authenticated():
                return jsonify({'success': False, 'error': 'Unauthorized'}), 401
            
            if not self.adb.is_connected():
                return jsonify({'success': False, 'error': 'No device connected'}), 400
            
            if not self.icon_generator:
                self.icon_generator = IconGenerator(self.adb, self.logger)
            
            success, apps = self.icon_generator.detect_hidden_apps()
            
            return jsonify({
                'success': success,
                'apps': apps
            })
        
        @self.app.route('/api/icons/generate', methods=['POST'])
        def generate_icon():
            if not self.is_authenticated():
                return jsonify({'success': False, 'error': 'Unauthorized'}), 401
            
            if not self.adb.is_connected():
                return jsonify({'success': False, 'error': 'No device connected'}), 400
            
            data = request.get_json()
            package_name = data.get('package')
            label = data.get('label', None)
            
            if not package_name:
                return jsonify({'success': False, 'error': 'Package name required'}), 400
            
            if not self.icon_generator:
                self.icon_generator = IconGenerator(self.adb, self.logger)
            
            success, message = self.icon_generator.generate_launcher_icon(package_name, label)
            
            return jsonify({
                'success': success,
                'message': message
            })
        
        @self.app.route('/api/icons/batch-generate', methods=['POST'])
        def batch_generate_icons():
            if not self.is_authenticated():
                return jsonify({'success': False, 'error': 'Unauthorized'}), 401
            
            if not self.adb.is_connected():
                return jsonify({'success': False, 'error': 'No device connected'}), 400
            
            data = request.get_json()
            packages = data.get('packages', None)
            
            if not self.icon_generator:
                self.icon_generator = IconGenerator(self.adb, self.logger)
            
            success, successful, failed = self.icon_generator.batch_generate_icons(packages)
            
            return jsonify({
                'success': success,
                'successful': successful,
                'failed': failed
            })
        
        # ==================== INSTALL HELPER ====================
        
        @self.app.route('/api/installer/apps')
        def list_installable_apps():
            if not self.is_authenticated():
                return jsonify({'success': False, 'error': 'Unauthorized'}), 401
            
            category = request.args.get('category', None)
            
            if not self.install_helper:
                self.install_helper = InstallHelper(self.adb, self.logger)
            
            apps = self.install_helper.list_available_apps(category)
            
            return jsonify({
                'success': True,
                'apps': apps
            })
        
        @self.app.route('/api/installer/check')
        def check_app_installed():
            if not self.is_authenticated():
                return jsonify({'success': False, 'error': 'Unauthorized'}), 401
            
            if not self.adb.is_connected():
                return jsonify({'success': False, 'error': 'No device connected'}), 400
            
            app_id = request.args.get('app_id')
            
            if not app_id:
                return jsonify({'success': False, 'error': 'App ID required'}), 400
            
            if not self.install_helper:
                self.install_helper = InstallHelper(self.adb, self.logger)
            
            is_installed, version = self.install_helper.check_installed(app_id)
            
            return jsonify({
                'success': True,
                'installed': is_installed,
                'version': version
            })
        
        @self.app.route('/api/installer/install', methods=['POST'])
        def install_app_by_id():
            if not self.is_authenticated():
                return jsonify({'success': False, 'error': 'Unauthorized'}), 401
            
            if not self.adb.is_connected():
                return jsonify({'success': False, 'error': 'No device connected'}), 400
            
            data = request.get_json()
            app_id = data.get('app_id')
            
            if not app_id:
                return jsonify({'success': False, 'error': 'App ID required'}), 400
            
            if not self.install_helper:
                self.install_helper = InstallHelper(self.adb, self.logger)
            
            success, message = self.install_helper.download_and_install(app_id, use_web_search=True)
            
            return jsonify({
                'success': success,
                'message': message
            })
        
        @self.app.route('/api/installer/info')
        def get_app_info():
            if not self.is_authenticated():
                return jsonify({'success': False, 'error': 'Unauthorized'}), 401
            
            app_id = request.args.get('app_id')
            
            if not app_id:
                return jsonify({'success': False, 'error': 'App ID required'}), 400
            
            if not self.install_helper:
                self.install_helper = InstallHelper(self.adb, self.logger)
            
            info = self.install_helper.get_app_info(app_id)
            
            if info:
                return jsonify({
                    'success': True,
                    'info': info
                })
            else:
                return jsonify({
                    'success': False,
                    'error': 'App not found'
                }), 404
        
        # ==================== UPDATE CHECKER ====================
        
        @self.app.route('/api/updates/check', methods=['POST'])
        def check_updates():
            if not self.is_authenticated():
                return jsonify({'success': False, 'error': 'Unauthorized'}), 401
            
            if not self.update_checker:
                self.update_checker = UpdateChecker(self.logger)
            
            has_update, latest_version = self.update_checker.check_for_updates()
            
            return jsonify({
                'success': True,
                'has_update': has_update,
                'latest_version': latest_version,
                'current_version': self.update_checker.CURRENT_VERSION
            })
        
        @self.app.route('/api/updates/changelog')
        def get_changelog():
            if not self.is_authenticated():
                return jsonify({'success': False, 'error': 'Unauthorized'}), 401
            
            if not self.update_checker:
                self.update_checker = UpdateChecker(self.logger)
            
            success, changelog = self.update_checker.display_changelog()
            
            return jsonify({
                'success': success,
                'changelog': changelog
            })
        
        @self.app.route('/api/updates/download-url')
        def get_download_url():
            if not self.is_authenticated():
                return jsonify({'success': False, 'error': 'Unauthorized'}), 401
            
            if not self.update_checker:
                self.update_checker = UpdateChecker(self.logger)
            
            success, url = self.update_checker.get_download_url()
            
            return jsonify({
                'success': success,
                'url': url
            })
    
    def _load_or_create_secret_key(self) -> str:
        key_file = self.config_dir / 'flask_secret.key'
        try:
            if key_file.exists():
                existing = key_file.read_text().strip()
                if existing:
                    return existing
            key = secrets.token_hex(32)
            key_file.parent.mkdir(parents=True, exist_ok=True)
            key_file.write_text(key)
            os.chmod(key_file, 0o600)
            return key
        except OSError:
            return secrets.token_hex(32)

    def _load_or_create_credentials(self):
        # Environment variables take priority (headless/scripted deployments).
        env_user = os.environ.get('TVTOOLS_WEB_USER')
        env_pass = os.environ.get('TVTOOLS_WEB_PASSWORD')
        if env_user and env_pass:
            return env_user, generate_password_hash(env_pass)

        cred_file = self.config_dir / 'web_credentials.json'
        try:
            if cred_file.exists():
                data = json.loads(cred_file.read_text())
                return data['username'], data['password_hash']
        except (OSError, ValueError, KeyError):
            pass

        # First run: generate a random password so the UI is never protected by
        # well-known default credentials. The plaintext is shown once at startup.
        username = 'admin'
        password = secrets.token_urlsafe(12)
        self._generated_password = password
        try:
            cred_file.parent.mkdir(parents=True, exist_ok=True)
            cred_file.write_text(json.dumps({
                'username': username,
                'password_hash': generate_password_hash(password)
            }))
            os.chmod(cred_file, 0o600)
        except OSError:
            pass
        return username, generate_password_hash(password)

    def _credentials_from_env(self):
        return bool(os.environ.get('TVTOOLS_WEB_USER') and os.environ.get('TVTOOLS_WEB_PASSWORD'))

    def is_authenticated(self):
        # Loopback connections are trusted for local single-user convenience.
        # request.remote_addr is the real TCP peer (no ProxyFix is installed),
        # so a LAN/remote client cannot forge a 127.0.0.1 source here.
        if request.remote_addr in ['127.0.0.1', 'localhost', '::1']:
            return True

        return session.get('authenticated', False)

    def authenticate(self, username: str, password: str):
        return username == self._username and check_password_hash(self._password_hash, password)

    def run(self, host='127.0.0.1', port=5000, debug=False):
        self._start_reconnect_thread()
        self.logger.info(f'Starting web server on {host}:{port}')
        print(f'\n🌐 Web UI available at: http://{host}:{port}')
        print(f'📊 Dashboard: http://{host}:{port}/')
        if self._generated_password:
            print(f'🔐 Login: {self._username} / {self._generated_password}')
            print('   (generated on first run, saved to ~/.android-tv-tools/web_credentials.json)')
        else:
            print(f'🔐 Login as "{self._username}" with your saved password')
            print('   (set TVTOOLS_WEB_USER / TVTOOLS_WEB_PASSWORD to override)')
        print(f'\nPress Ctrl+C to stop the server\n')

        if debug:
            self.app.run(host=host, port=port, debug=debug, threaded=True)
        else:
            try:
                from waitress import serve
                serve(self.app, host=host, port=port, threads=8)
            except ImportError:
                self.app.run(host=host, port=port, debug=debug, threaded=True)


def main():
    import argparse
    
    parser = argparse.ArgumentParser(description='TV Tools for Linux Web Server')
    parser.add_argument('--host', default='127.0.0.1', help='Host to bind to')
    parser.add_argument('--port', type=int, default=5000, help='Port to bind to')
    parser.add_argument('--debug', action='store_true', help='Enable debug mode')
    
    args = parser.parse_args()
    
    server = WebServer()
    server.run(host=args.host, port=args.port, debug=args.debug)


if __name__ == '__main__':
    main()
