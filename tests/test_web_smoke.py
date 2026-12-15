import json
import pytest

REMOTE = '192.168.0.50'


@pytest.fixture
def server(tmp_path, monkeypatch):
    monkeypatch.setenv('HOME', str(tmp_path))
    monkeypatch.delenv('TVTOOLS_WEB_USER', raising=False)
    monkeypatch.delenv('TVTOOLS_WEB_PASSWORD', raising=False)
    from web_server import WebServer
    return WebServer()


def remote_client(server):
    client = server.app.test_client()
    client.environ_base['REMOTE_ADDR'] = REMOTE
    return client


def login(server, client, password=None, username='admin'):
    return client.post('/login', json={'username': username, 'password': password or server._generated_password})


def test_server_builds_and_has_expected_routes(server):
    rules = {r.rule for r in server.app.url_map.iter_rules()}
    for path in ('/api/devices/saved', '/api/devices/auto-connect', '/api/account/password',
                 '/api/diagnostics', '/api/devices/wake', '/account', '/diagnostics'):
        assert path in rules


def test_no_url_registered_twice(server):
    seen = {}
    for rule in server.app.url_map.iter_rules():
        methods = frozenset(rule.methods - {'HEAD', 'OPTIONS'})
        for other_methods, other in seen.get(rule.rule, []):
            assert not (methods & other_methods), f'{rule.rule} registered twice'
        seen.setdefault(rule.rule, []).append((methods, rule.endpoint))


def test_api_requires_login_for_remote_clients(server):
    client = remote_client(server)
    assert client.get('/api/devices/saved').status_code == 401


def test_login_rejects_wrong_password(server):
    client = remote_client(server)
    assert login(server, client, password='wrong-password').status_code == 401
    assert login(server, client).status_code == 200


def test_saved_devices_roundtrip(server):
    client = remote_client(server)
    login(server, client)
    info = {'device_id': '10.0.0.5:5555', 'ip_address': '10.0.0.5', 'port': 5555,
            'manufacturer': 'onn', 'model': 'TV'}
    with server.app.test_request_context():
        server._remember_device(info)
    data = client.get('/api/devices/saved').get_json()
    assert data['last'] == '10.0.0.5:5555'
    assert data['devices'][0]['name'] == 'onn TV'
    client.post('/api/devices/saved/forget', json={'device_id': '10.0.0.5:5555'})
    assert client.get('/api/devices/saved').get_json()['devices'] == []


def test_password_change(server, tmp_path):
    client = remote_client(server)
    old = server._generated_password
    login(server, client)
    url = '/api/account/password'
    assert client.post(url, json={'current_password': 'nope', 'new_password': 'a-long-new-password'}).status_code == 403
    assert client.post(url, json={'current_password': old, 'new_password': 'short'}).status_code == 400
    assert client.post(url, json={'current_password': old, 'new_password': 'a-long-new-password'}).status_code == 200

    other = remote_client(server)
    assert login(server, other, password=old).status_code == 401
    assert login(server, other, password='a-long-new-password').status_code == 200
    cred = tmp_path / '.android-tv-tools' / 'web_credentials.json'
    assert 'password_hash' in json.loads(cred.read_text())
