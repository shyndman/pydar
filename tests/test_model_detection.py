from pydar.ld2450 import LD2450_PROFILE, is_ld2450_name


def test_accepts_unprefixed_ld2450_name():
    assert is_ld2450_name("LD2450")


def test_accepts_hlk_prefixed_ld2450_name():
    assert is_ld2450_name("HLK-LD2450")


def test_accepts_names_containing_ld2450():
    assert is_ld2450_name("radar-LD2450-kitchen")


def test_rejects_empty_name():
    assert not is_ld2450_name("")
    assert not is_ld2450_name(None)


def test_rejects_adjacent_models():
    assert not is_ld2450_name("HLK-LD2450A")
    assert not is_ld2450_name("LD2451")
    assert not is_ld2450_name("LD2460")


def test_ld2450_ble_profile_uses_ae_characteristics():
    assert LD2450_PROFILE.service_uuid == "0000ae00-0000-1000-8000-00805f9b34fb"
    assert LD2450_PROFILE.notify_uuid == "0000ae02-0000-1000-8000-00805f9b34fb"
    assert LD2450_PROFILE.write_uuid == "0000ae01-0000-1000-8000-00805f9b34fb"
