import secrets

import pytest

REMOTE = '192.168.0.50'
URL = '/api/account/reset-local'


@pytest.fixture
def server(tmp_path, monkeypatch):
    monkeypatch.setenv('HOME', str(tmp_path))
    monkeypatch.delenv('TVTOOLS_WEB_USER', raising=False)
    monkeypatch.delenv('TVTOOLS_WEB_PASSWORD', raising=False)
    from web_server import WebServer
    return WebServer()


def client_for(server, addr):
    client = server.app.test_client()
    client.environ_base['REMOTE_ADDR'] = addr
    return client


def login(server, client, password=None):
    return client.post('/login', json={'username': 'admin',
                                       'password': password or server._generated_password})


def test_route_registered(server):
    assert URL in {r.rule for r in server.app.url_map.iter_rules()}


def test_remote_client_is_refused(server):
    client = client_for(server, REMOTE)
    assert login(server, client).status_code == 200
    assert client.post(URL, json={}).status_code == 403


def test_proxy_header_is_refused(server):
    client = client_for(server, '127.0.0.1')
    login(server, client)
    resp = client.post(URL, json={}, headers={'X-Forwarded-For': '203.0.113.9'})
    assert resp.status_code in (401, 403)


def test_local_reset_generates_password(server):
    old = server._generated_password
    client = client_for(server, '127.0.0.1')
    login(server, client)
    data = client.post(URL, json={}).get_json()
    assert data['success'] is True
    assert data['username'] == 'admin'
    assert len(data['password']) >= 6
    other = client_for(server, REMOTE)
    assert login(server, other, password=old).status_code == 401
    assert login(server, other, password=data['password']).status_code == 200


def test_local_reset_with_typed_password(server):
    typed = secrets.token_hex(8)
    client = client_for(server, '127.0.0.1')
    login(server, client)
    assert client.post(URL, json={'new_password': 'abc'}).status_code == 400
    data = client.post(URL, json={'new_password': typed}).get_json()
    assert data['success'] is True and data['password'] is None
    other = client_for(server, REMOTE)
    assert login(server, other, password=typed).status_code == 200


def test_env_managed_credentials_cannot_be_reset(tmp_path, monkeypatch):
    env_user = 'u' + secrets.token_hex(4)
    env_pw = secrets.token_hex(8)
    monkeypatch.setenv('HOME', str(tmp_path))
    monkeypatch.setenv('TVTOOLS_WEB_USER', env_user)
    monkeypatch.setenv('TVTOOLS_WEB_PASSWORD', env_pw)
    from web_server import WebServer
    server = WebServer()
    client = client_for(server, '127.0.0.1')
    assert client.post(URL, json={}).status_code == 409
