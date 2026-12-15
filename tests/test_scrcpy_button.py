from test_web_smoke import server, remote_client, login  # noqa: F401


def test_scrcpy_endpoint_requires_login(server):
    assert remote_client(server).post('/api/navbar/scrcpy').status_code == 401


def test_scrcpy_endpoint_without_device(server):
    client = remote_client(server)
    login(server, client)
    server._quick_connected = lambda: False
    r = client.post('/api/navbar/scrcpy')
    assert r.status_code == 400
    assert r.get_json()['error'] == 'No device connected'


def test_current_device_reports_offline(server):
    client = remote_client(server)
    login(server, client)
    with client.session_transaction() as sess:
        sess['current_device'] = '10.0.0.5:5555'
    server.connected_devices['10.0.0.5:5555'] = {'device_id': '10.0.0.5:5555'}
    server._quick_connected = lambda: False
    assert client.get('/api/devices/current').status_code == 404
    server._quick_connected = lambda: True
    assert client.get('/api/devices/current').status_code == 200
