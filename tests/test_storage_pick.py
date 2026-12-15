from core.system_monitor import SystemMonitor


def part(fs, size, used, pct, mount):
    return {'filesystem': fs, 'size': size, 'used': used, 'available': '0', 'use_percent': pct, 'mounted': mount}


def monitor():
    return SystemMonitor(None)


def test_prefers_data_over_system_root():
    storage = [part('/dev/root', '448M', '448M', '100%', '/'), part('/dev/block/dm-9', '25G', '10G', '41%', '/data')]
    assert monitor().pick_data_partition(storage)['mounted'] == '/data'


def test_uses_emulated_storage_when_data_missing():
    storage = [
        part('/dev/root', '448M', '448M', '100%', '/'),
        part('tmpfs', '1G', '1M', '1%', '/dev'),
        part('/dev/fuse', '25G', '10G', '41%', '/storage/emulated'),
    ]
    assert monitor().pick_data_partition(storage)['mounted'] == '/storage/emulated'


def test_falls_back_to_largest_real_partition():
    storage = [
        part('/dev/root', '448M', '448M', '100%', '/'),
        part('/dev/block/x', '2G', '1G', '50%', '/mnt/other'),
        part('/dev/block/y', '8G', '1G', '12%', '/mnt/big'),
    ]
    assert monitor().pick_data_partition(storage)['mounted'] == '/mnt/big'


def test_size_parsing():
    assert SystemMonitor._size_kb('448M') == 448 * 1024
    assert SystemMonitor._size_kb('1.5G') == 1.5 * 1024 * 1024
    assert SystemMonitor._size_kb('0') == 0
    assert SystemMonitor._size_kb('') == 0
