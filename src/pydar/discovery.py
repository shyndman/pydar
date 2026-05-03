from __future__ import annotations

from dataclasses import dataclass

from pydar.ld2410 import is_ld2410_name
from pydar.ld2450 import is_ld2450_name


@dataclass(frozen=True)
class DiscoveredRadar:
    model: str
    name: str
    address: str
    rssi: int | None = None
    service_uuids: tuple[str, ...] = ()


async def scan_radars(*, timeout: float = 5.0, scanner=None, include_all: bool = False) -> list[DiscoveredRadar]:
    if scanner is None:
        from bleak import BleakScanner

        scanner = BleakScanner

    discovered = await _discover(scanner, timeout)
    devices = []
    for device, advertisement in _iter_discovered(discovered):
        name = _device_name(device, advertisement)
        model = _model_for_name(name)
        if not include_all and model == "unknown":
            continue
        devices.append(
            DiscoveredRadar(
                model=model,
                name=name or "<unnamed>",
                address=getattr(device, "address"),
                rssi=_rssi(device, advertisement),
                service_uuids=_service_uuids(advertisement),
            )
        )
    return devices


async def _discover(scanner, timeout: float):
    try:
        return await scanner.discover(timeout=timeout, return_adv=True)
    except TypeError:
        return await scanner.discover(timeout=timeout)


def _iter_discovered(discovered):
    if isinstance(discovered, dict):
        values = discovered.values()
    else:
        values = discovered

    for item in values:
        if isinstance(item, tuple):
            yield item[0], item[1]
        else:
            yield item, None


def _device_name(device, advertisement) -> str | None:
    if advertisement is not None and getattr(advertisement, "local_name", None):
        return advertisement.local_name
    return getattr(device, "name", None)


def _model_for_name(name: str | None) -> str:
    if is_ld2410_name(name):
        return "ld2410"
    if is_ld2450_name(name):
        return "ld2450"
    return "unknown"


def _rssi(device, advertisement) -> int | None:
    if advertisement is not None and hasattr(advertisement, "rssi"):
        return advertisement.rssi
    return getattr(device, "rssi", None)


def _service_uuids(advertisement) -> tuple[str, ...]:
    if advertisement is None:
        return ()
    return tuple(getattr(advertisement, "service_uuids", ()) or ())
