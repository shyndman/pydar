import asyncio

from pydar.discovery import DiscoveredRadar, scan_radars


class FakeDevice:
    def __init__(self, name, address):
        self.name = name
        self.address = address


class FakeAdvertisement:
    def __init__(self, rssi, local_name=None, service_uuids=()):
        self.rssi = rssi
        self.local_name = local_name
        self.service_uuids = service_uuids


class FakeScanner:
    @staticmethod
    async def discover(timeout, return_adv=False):
        return {
            "ld2410": (
                FakeDevice("HLK-LD2410_D052", "A0:94:83:02:D0:52"),
                FakeAdvertisement(-51, service_uuids=["0000af30-0000-1000-8000-00805f9b34fb"]),
            ),
            "ld2450": (FakeDevice(None, "BB"), FakeAdvertisement(-60, "HLK-LD2450")),
            "ignored": (FakeDevice("HLK-LD2450A", "AA"), FakeAdvertisement(-50)),
        }


async def scan_with_fake_scanner(include_all=False):
    return await scan_radars(scanner=FakeScanner, include_all=include_all)


def test_scan_radars_finds_supported_models():
    devices = asyncio.run(scan_with_fake_scanner())

    assert devices == [
        DiscoveredRadar(
            model="ld2410",
            name="HLK-LD2410_D052",
            address="A0:94:83:02:D0:52",
            rssi=-51,
            service_uuids=("0000af30-0000-1000-8000-00805f9b34fb",),
        ),
        DiscoveredRadar(model="ld2450", name="HLK-LD2450", address="BB", rssi=-60),
    ]
