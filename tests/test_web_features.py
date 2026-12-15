import pytest
from test_web_smoke import server, remote_client, login  # noqa: F401


def test_schedule_lifecycle(server):
    client = remote_client(server)
    login(server, client)
    bad = client.post('/api/schedules', json={'action': 'wake', 'time': '25:00'})
    assert bad.status_code == 400
    ok = client.post('/api/schedules', json={'action': 'wake', 'time': '07:30', 'days': [0, 1]})
    assert ok.status_code == 200
    items = client.get('/api/schedules').get_json()['schedules']
    assert items[0]['time'] == '07:30'
    client.post('/api/schedules/delete', json={'id': items[0]['id']})
    assert client.get('/api/schedules').get_json()['schedules'] == []


def test_preset_validation_and_lifecycle(server):
    client = remote_client(server)
    login(server, client)
    assert client.post('/api/presets', json={'name': 'x', 'action': 'disable', 'packages': ['bad name; rm']}).status_code == 400
    assert client.post('/api/presets', json={'name': 'Bloat', 'action': 'disable', 'packages': ['com.a.b']}).status_code == 200
    presets = client.get('/api/presets').get_json()['presets']
    assert presets[0]['packages'] == ['com.a.b']
    client.post('/api/presets/delete', json={'id': presets[0]['id']})
    assert client.get('/api/presets').get_json()['presets'] == []


def test_remote_rejects_unknown_key_and_bad_text(server):
    client = remote_client(server)
    login(server, client)
    assert client.post('/api/remote-pad/key', json={'key': 'explode'}).status_code == 400
    assert client.post('/api/remote-pad/text', json={'text': 'hi; reboot'}).status_code == 400
