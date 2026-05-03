from pydar.ld2450 import Area, FiltrationMode, TrackingMode, commands


def test_read_version_command_matches_android_app():
    assert commands.read_version().hex().upper() == "FDFCFBFA0200A00004030201"


def test_reboot_command_matches_android_app():
    assert commands.reboot().hex().upper() == "FDFCFBFA0200A30004030201"


def test_factory_reset_command_matches_android_app():
    assert commands.factory_reset().hex().upper() == "FDFCFBFA0200A20004030201"


def test_tracking_mode_commands_match_android_app():
    assert commands.set_tracking_mode(TrackingMode.SINGLE).hex().upper() == "FDFCFBFA0200800004030201"
    assert commands.set_tracking_mode(TrackingMode.MULTI).hex().upper() == "FDFCFBFA0200900004030201"
    assert commands.read_tracking_mode().hex().upper() == "FDFCFBFA0200910004030201"


def test_read_filtration_command_matches_android_app():
    assert commands.read_filtration().hex().upper() == "FDFCFBFA0200C10004030201"


def test_set_filtration_off_zeros_three_areas():
    assert commands.set_filtration(FiltrationMode.OFF).hex().upper() == (
        "FDFCFBFA1C00C2000000"
        "0000000000000000"
        "0000000000000000"
        "0000000000000000"
        "04030201"
    )


def test_set_filtration_only_area_encodes_signed_little_endian_coordinates():
    frame = commands.set_filtration(
        FiltrationMode.ONLY_AREA,
        [Area(x1_mm=-1000, y1_mm=2000, x2_mm=3000, y2_mm=4000)],
    )

    assert frame.hex().upper() == (
        "FDFCFBFA1C00C2000100"
        "18FC" "D007" "B80B" "A00F"
        "0000000000000000"
        "0000000000000000"
        "04030201"
    )
