(function () {
    const menu = document.getElementById('deviceSwitcherMenu');
    const label = document.getElementById('deviceSwitcherLabel');
    if (!menu || !label) return;

    async function getJson(url, options) {
        try {
            const response = await fetch(url, options);
            return await response.json();
        } catch (e) {
            return {};
        }
    }

    function item(text, opts = {}) {
        const li = document.createElement('li');
        const a = document.createElement('a');
        a.className = 'dropdown-item' + (opts.active ? ' active' : '');
        a.href = opts.href || '#';
        if (opts.icon) {
            const i = document.createElement('i');
            i.className = 'bi ' + opts.icon + ' me-2';
            a.appendChild(i);
        }
        a.appendChild(document.createTextNode(text));
        if (opts.ip) {
            a.dataset.ip = opts.ip;
            a.dataset.port = opts.port;
        }
        if (opts.action) a.dataset.action = opts.action;
        li.appendChild(a);
        return li;
    }

    function divider() {
        const li = document.createElement('li');
        const hr = document.createElement('hr');
        hr.className = 'dropdown-divider';
        li.appendChild(hr);
        return li;
    }

    async function refresh() {
        const [saved, current] = await Promise.all([
            getJson('/api/devices/saved'),
            getJson('/api/devices/current')
        ]);
        const devices = saved.devices || [];
        const cur = current.success && current.device ? current.device : null;
        label.textContent = cur ? (cur.model || cur.device_id) : 'No device';

        menu.innerHTML = '';
        if (!devices.length) {
            const li = document.createElement('li');
            const span = document.createElement('span');
            span.className = 'dropdown-item-text text-muted';
            span.textContent = 'No saved devices yet';
            li.appendChild(span);
            menu.appendChild(li);
        }
        devices.forEach(d => {
            const title = (d.name || 'Android TV') + '  (' + d.ip_address + ':' + d.port + ')';
            menu.appendChild(item(title, {
                icon: cur && cur.device_id === d.device_id ? 'bi-check-circle-fill' : 'bi-tv',
                active: cur && cur.device_id === d.device_id,
                ip: d.ip_address,
                port: d.port
            }));
        });
        menu.appendChild(divider());
        menu.appendChild(item('Manage devices', { href: '/devices', icon: 'bi-hdd-network' }));
        if (cur) menu.appendChild(item('Disconnect', { icon: 'bi-plug', action: 'disconnect' }));
    }

    menu.addEventListener('click', async (e) => {
        const target = e.target.closest('a.dropdown-item');
        if (!target || target.getAttribute('href') !== '#') return;
        e.preventDefault();
        if (target.dataset.action === 'disconnect') {
            await getJson('/api/devices/disconnect', { method: 'POST' });
            location.reload();
            return;
        }
        if (!target.dataset.ip) return;
        label.textContent = 'Connecting...';
        const result = await getJson('/api/devices/connect', {
            method: 'POST',
            headers: { 'Content-Type': 'application/json' },
            body: JSON.stringify({ ip_address: target.dataset.ip, port: parseInt(target.dataset.port) || 5555 })
        });
        if (result.success) {
            location.reload();
        } else {
            if (typeof showToast === 'function') {
                showToast('Connection failed: ' + (result.message || result.error || 'Unknown error'), 'error');
            }
            refresh();
        }
    });

    refresh();
})();
