import asyncio

from pydar import LD2450
from pydar.ld2450 import DiscoveredRadar


class FakeDevice:
    def __init__(self, name, address):
        self.name = name
        self.address = address


class FakeAdvertisement:
    def __init__(self, rssi, local_name=None):
        self.rssi = rssi
        self.local_name = local_name
        self.service_uuids = []


class FakeScanner:
    @staticmethod
    async def discover(timeout, return_adv=False):
        return {
            "ignored": (FakeDevice("HLK-LD2450A", "AA"), FakeAdvertisement(-50)),
            "target": (FakeDevice("HLK-LD2450", "BB"), FakeAdvertisement(-60)),
        }


class FakeAdvertisementNameScanner:
    @staticmethod
    async def discover(timeout, return_adv=False):
        return {
            "target": (FakeDevice(None, "BB"), FakeAdvertisement(-60, "HLK-LD2450")),
        }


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
        callback(uuid, bytes.fromhex("AAFF0300E803D087648000000000000000000000000000000000"))

    async def write_gatt_char(self, uuid, data, response=False):
        self.writes.append((uuid, data, response))


async def scan_with_fake_scanner():
    return await LD2450.scan(scanner=FakeScanner)


async def scan_with_advertisement_name():
    return await LD2450.scan(scanner=FakeAdvertisementNameScanner)


async def use_fake_client():
    radar = await LD2450.connect("BB", client_factory=FakeClient)
    async with radar:
        await radar.reboot()
        report = await anext(radar.reports())
    return radar, report


def test_scan_filters_to_ld2450_devices():
    devices = asyncio.run(scan_with_fake_scanner())

    assert devices == [DiscoveredRadar(name="HLK-LD2450", address="BB", rssi=-60)]


def test_scan_uses_advertisement_local_name():
    devices = asyncio.run(scan_with_advertisement_name())

    assert devices == [DiscoveredRadar(name="HLK-LD2450", address="BB", rssi=-60)]


def test_api_uses_ld2450_characteristics():
    radar, report = asyncio.run(use_fake_client())

    assert radar.client.started_notify == ["0000ae02-0000-1000-8000-00805f9b34fb"]
    assert radar.client.writes == [
        (
            "0000ae01-0000-1000-8000-00805f9b34fb",
            bytes.fromhex("FDFCFBFA0200A30004030201"),
            False,
        )
    ]
    assert report.targets[0].x_mm == -1000
