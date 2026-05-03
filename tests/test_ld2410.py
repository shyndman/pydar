import asyncio

from pydar.ld2410 import (
    DistanceGateResolution,
    LD2410,
    LD2410_PROFILE,
    commands,
    is_ld2410_name,
    parse_config,
    parse_report,
)


class FakeClient:
    def __init__(self, address):
        self.address = address
        self.writes = []
        self.started_notify = []
        self.disconnected = False

    async def __aenter__(self):
        return self

    async def __aexit__(self, exc_type, exc, traceback):
        self.disconnected = True

    async def start_notify(self, uuid, callback):
        self.started_notify.append(uuid)
        callback(uuid, bytes.fromhex("FDFCFBFA0400A801000004030201"))
        callback(uuid, bytes.fromhex("F4F3F2F10D0002000164002DC8001EC8000000F8F7F6F5"))

    async def write_gatt_char(self, uuid, data, response=False):
        self.writes.append((uuid, data, response))


class FakeResponseClient(FakeClient):
    async def start_notify(self, uuid, callback):
        self.started_notify.append(uuid)
        self.callback = callback

    async def write_gatt_char(self, uuid, data, response=False):
        await super().write_gatt_char(uuid, data, response)
        if data in {commands.check_key(), commands.check_key("Secret")}:
            self.callback(uuid, bytes.fromhex("FDFCFBFA0400A801000004030201"))
        elif data == commands.set_key("Secret"):
            self.callback(uuid, bytes.fromhex("FDFCFBFA0400A901000004030201"))
        elif data == commands.enable_engineering_mode():
            self.callback(uuid, bytes.fromhex("FDFCFBFA0800FF0100000100400004030201"))
        elif data == commands.read_info():
            self.callback(uuid, bytes.fromhex("FDFCFBFA1C0061010000AA080808252D13120A0B080E0C0000280B0808070707050004030201"))
        elif data == commands.read_version():
            self.callback(uuid, bytes.fromhex("FDFCFBFA0C00A0010000000144021709072504030201"))
        elif data == commands.read_gate_resolution():
            self.callback(uuid, bytes.fromhex("FDFCFBFA0600AB010000010004030201"))
        elif data == commands.read_delay_time():
            self.callback(uuid, bytes.fromhex("FDFCFBFA0600D3010000320004030201"))
        elif data in {
            commands.set_gate_resolution(DistanceGateResolution.METERS_0_2),
            commands.set_gate_resolution(DistanceGateResolution.METERS_0_75),
        }:
            self.callback(uuid, bytes.fromhex("FDFCFBFA0400AA01000004030201"))
        elif data == commands.set_max_gate_and_hold_time(8, 5):
            self.callback(uuid, bytes.fromhex("FDFCFBFA04006001000004030201"))
        elif data == commands.set_gate_sensitivity(3, motion=45, static=11):
            self.callback(uuid, bytes.fromhex("FDFCFBFA04006401000004030201"))
        elif data == commands.set_delay_time(5.0):
            self.callback(uuid, bytes.fromhex("FDFCFBFA0400B301000004030201"))
        elif data == commands.start_ground_noise_calibration():
            self.callback(uuid, bytes.fromhex("FDFCFBFA04000B01000004030201"))
        elif data == commands.disable_engineering_mode():
            self.callback(uuid, bytes.fromhex("FDFCFBFA0400FE01000004030201"))


async def use_fake_client():
    radar = await LD2410.connect("A0:94:83:02:D0:52", client_factory=FakeClient)
    async with radar:
        await radar.reboot()
        report = await anext(radar.reports())
    return radar, report


async def read_version_with_fake_client():
    radar = await LD2410.connect("A0:94:83:02:D0:52", client_factory=FakeResponseClient)
    async with radar:
        return radar, await radar.read_version()


async def start_reporting_with_fake_client():
    radar = await LD2410.connect("A0:94:83:02:D0:52", client_factory=FakeResponseClient)
    async with radar:
        await radar.start_reporting()
    return radar


async def read_config_with_fake_client():
    radar = await LD2410.connect("A0:94:83:02:D0:52", client_factory=FakeResponseClient)
    async with radar:
        return radar, await radar.read_config()


async def read_gate_resolution_with_fake_client():
    radar = await LD2410.connect("A0:94:83:02:D0:52", client_factory=FakeResponseClient)
    async with radar:
        return radar, await radar.read_gate_resolution()


async def read_delay_time_with_fake_client():
    radar = await LD2410.connect("A0:94:83:02:D0:52", client_factory=FakeResponseClient)
    async with radar:
        return radar, await radar.read_delay_time()


async def set_safe_config_with_fake_client():
    radar = await LD2410.connect("A0:94:83:02:D0:52", client_factory=FakeResponseClient)
    async with radar:
        await radar.set_gate_resolution(DistanceGateResolution.METERS_0_2)
        await radar.set_max_gate_and_hold_time(8, 5)
        await radar.set_gate_sensitivity(3, motion=45, static=11)
        await radar.set_delay_time(5.0)
        await radar.start_ground_noise_calibration()
    return radar


async def use_custom_password_with_fake_client():
    radar = await LD2410.connect("A0:94:83:02:D0:52", password="Secret", client_factory=FakeResponseClient)
    async with radar:
        await radar.read_config()
    return radar


async def set_password_with_fake_client():
    radar = await LD2410.connect("A0:94:83:02:D0:52", client_factory=FakeResponseClient)
    async with radar:
        await radar.set_password("Secret")
    return radar


def test_ld2410c_name_detection_accepts_2410c_advertisement():
    assert is_ld2410_name("HLK-LD2410_D052")
    assert is_ld2410_name("HLK-LD2410C")


def test_ld2410_name_detection_rejects_unsupported_2410_variants():
    assert not is_ld2410_name("HLK-LD2410AA")
    assert not is_ld2410_name("2410D-B")
    assert not is_ld2410_name(None)


def test_ld2410_profile_uses_fff_characteristics():
    assert LD2410_PROFILE.service_uuid == "0000fff0-0000-1000-8000-00805f9b34fb"
    assert LD2410_PROFILE.notify_uuid == "0000fff1-0000-1000-8000-00805f9b34fb"
    assert LD2410_PROFILE.write_uuid == "0000fff2-0000-1000-8000-00805f9b34fb"
    assert LD2410_PROFILE.advertised_service_uuid == "0000af30-0000-1000-8000-00805f9b34fb"


def test_ld2410_common_commands_match_android_app():
    assert commands.check_key().hex().upper() == "FDFCFBFA0800A80048694C696E6B04030201"
    assert commands.check_key("Secret").hex().upper() == "FDFCFBFA0800A80053656372657404030201"
    assert commands.set_key("Secret").hex().upper() == "FDFCFBFA0800A90053656372657404030201"
    assert commands.read_version().hex().upper() == "FDFCFBFA0200A00004030201"
    assert commands.read_info().hex().upper() == "FDFCFBFA0200610004030201"
    assert commands.reboot().hex().upper() == "FDFCFBFA0200A30004030201"
    assert commands.factory_reset().hex().upper() == "FDFCFBFA0200A20004030201"
    assert commands.enable_engineering_mode().hex().upper() == "FDFCFBFA0400FF00010004030201"
    assert commands.disable_engineering_mode().hex().upper() == "FDFCFBFA0200FE0004030201"
    assert commands.read_gate_resolution().hex().upper() == "FDFCFBFA0200AB0004030201"
    assert commands.set_gate_resolution(DistanceGateResolution.METERS_0_2).hex().upper() == "FDFCFBFA0400AA00010004030201"
    assert commands.set_gate_resolution(DistanceGateResolution.METERS_0_75).hex().upper() == "FDFCFBFA0400AA00000004030201"
    assert commands.set_max_gate_and_hold_time(8, 5).hex().upper() == "FDFCFBFA1400600000000800000001000800000002000500000004030201"
    assert commands.set_gate_sensitivity(3, motion=45, static=11).hex().upper() == "FDFCFBFA1400640000000300000001002D00000002000B00000004030201"
    assert commands.set_delay_time(5.0).hex().upper() == "FDFCFBFA0400B300320004030201"
    assert commands.start_ground_noise_calibration().hex().upper() == "FDFCFBFA04000B003C0004030201"


def test_ld2410_passwords_must_be_six_bytes():
    for value in ("", "short", "toolong", "éééééé"):
        try:
            commands.check_key(value)
        except ValueError:
            pass
        else:
            raise AssertionError(f"accepted invalid password {value!r}")


def test_ld2410_config_response_parses_gate_settings():
    config = parse_config(bytes.fromhex("FDFCFBFA1C0061010000AA080808252D13120A0B080E0C0000280B0808070707050004030201"))

    assert config.max_gate == 8
    assert config.motion_max_gate == 8
    assert config.static_max_gate == 8
    assert config.motion_sensitivity == (37, 45, 19, 18, 10, 11, 8, 14, 12)
    assert config.static_sensitivity == (0, 0, 40, 11, 8, 8, 7, 7, 7)
    assert config.hold_time_seconds == 5


def test_ld2410_report_parses_basic_report():
    report = parse_report(bytes.fromhex("F4F3F2F10D0002000164002DC8001EC8000000F8F7F6F5"))

    assert report.mode == 2
    assert report.target_state == 1
    assert report.moving_distance_cm == 100
    assert report.moving_energy == 45
    assert report.static_distance_cm == 200
    assert report.static_energy == 30
    assert report.detection_distance_cm == 200


def test_ld2410_api_uses_fff_characteristics():
    radar, report = asyncio.run(use_fake_client())

    assert radar.client.started_notify == ["0000fff1-0000-1000-8000-00805f9b34fb"]
    assert radar.client.writes == [
        (
            "0000fff2-0000-1000-8000-00805f9b34fb",
            bytes.fromhex("FDFCFBFA0800A80048694C696E6B04030201"),
            False,
        ),
        (
            "0000fff2-0000-1000-8000-00805f9b34fb",
            bytes.fromhex("FDFCFBFA0200A30004030201"),
            False,
        )
    ]
    assert report.moving_distance_cm == 100


def test_ld2410_read_version_uses_android_app_sequence():
    radar, response = asyncio.run(read_version_with_fake_client())

    assert response.command == "A001"
    assert response.ok
    assert response.value == "2.44.25070917"
    assert radar.client.writes == [
        ("0000fff2-0000-1000-8000-00805f9b34fb", commands.check_key(), False),
        ("0000fff2-0000-1000-8000-00805f9b34fb", commands.enable_engineering_mode(), False),
        ("0000fff2-0000-1000-8000-00805f9b34fb", commands.read_info(), False),
        ("0000fff2-0000-1000-8000-00805f9b34fb", commands.read_version(), False),
        ("0000fff2-0000-1000-8000-00805f9b34fb", commands.disable_engineering_mode(), False),
    ]


def test_ld2410_start_reporting_uses_android_app_sequence():
    radar = asyncio.run(start_reporting_with_fake_client())

    assert radar.client.writes == [
        ("0000fff2-0000-1000-8000-00805f9b34fb", commands.check_key(), False),
        ("0000fff2-0000-1000-8000-00805f9b34fb", commands.enable_engineering_mode(), False),
        ("0000fff2-0000-1000-8000-00805f9b34fb", commands.read_info(), False),
        ("0000fff2-0000-1000-8000-00805f9b34fb", commands.read_version(), False),
        ("0000fff2-0000-1000-8000-00805f9b34fb", commands.disable_engineering_mode(), False),
    ]


def test_ld2410_read_config_uses_engineering_mode():
    _radar, config = asyncio.run(read_config_with_fake_client())

    assert config.max_gate == 8
    assert config.hold_time_seconds == 5


def test_ld2410_reads_resolution_and_delay_time():
    _radar, resolution = asyncio.run(read_gate_resolution_with_fake_client())
    _radar, delay_time = asyncio.run(read_delay_time_with_fake_client())

    assert resolution is DistanceGateResolution.METERS_0_2
    assert delay_time == 5.0


def test_ld2410_safe_config_setters_use_engineering_mode():
    radar = asyncio.run(set_safe_config_with_fake_client())

    assert commands.set_gate_resolution(DistanceGateResolution.METERS_0_2) in [write[1] for write in radar.client.writes]
    assert commands.set_max_gate_and_hold_time(8, 5) in [write[1] for write in radar.client.writes]
    assert commands.set_gate_sensitivity(3, motion=45, static=11) in [write[1] for write in radar.client.writes]
    assert commands.set_delay_time(5.0) in [write[1] for write in radar.client.writes]
    assert commands.start_ground_noise_calibration() in [write[1] for write in radar.client.writes]


def test_ld2410_uses_custom_password_for_authentication():
    radar = asyncio.run(use_custom_password_with_fake_client())

    assert radar.client.writes[0] == (
        "0000fff2-0000-1000-8000-00805f9b34fb",
        commands.check_key("Secret"),
        False,
    )


def test_ld2410_can_set_password():
    radar = asyncio.run(set_password_with_fake_client())

    assert commands.set_key("Secret") in [write[1] for write in radar.client.writes]
