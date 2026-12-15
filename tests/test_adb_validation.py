from core.adb_manager import ADBManager


def validator():
    return ADBManager.__new__(ADBManager)


def test_port_validation_accepts_ints_and_numeric_strings():
    v = validator()
    assert v._validate_port(5555)
    assert v._validate_port('5555')


def test_port_validation_rejects_bad_values():
    v = validator()
    for bad in (0, 70000, 'abc', None, ''):
        assert not v._validate_port(bad)
