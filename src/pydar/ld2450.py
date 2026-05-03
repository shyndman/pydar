from __future__ import annotations

import asyncio
import json
import math
import re
from dataclasses import asdict, dataclass
from enum import Enum

from pydar.frames import CONFIG_FOOTER, CONFIG_HEADER, FrameError, build_config_frame, iter_hlk_frames


LD2450_NAME_PATTERN = re.compile(r"(?<![A-Z0-9])LD2450(?![A-Z0-9])", re.IGNORECASE)


class ParseError(ValueError):
    pass


class TrackingMode(Enum):
    SINGLE = "single"
    MULTI = "multi"


class FiltrationMode(Enum):
    OFF = "off"
    ONLY_AREA = "only_area"
    EXCLUDE_AREA = "exclude_area"


@dataclass(frozen=True)
class BleProfile:
    service_uuid: str
    notify_uuid: str
    write_uuid: str


@dataclass(frozen=True)
class DiscoveredRadar:
    name: str
    address: str
    rssi: int | None = None
    service_uuids: tuple[str, ...] = ()


@dataclass(frozen=True)
class Area:
    x1_mm: int
    y1_mm: int
    x2_mm: int
    y2_mm: int


@dataclass(frozen=True)
class Target:
    x_mm: int
    y_mm: int
    speed_cm_s: int
    distance_mm: int
    angle_degrees: float


@dataclass(frozen=True)
class LD2450Report:
    targets: tuple[Target, ...]
    raw: bytes


@dataclass(frozen=True)
class Response:
    command: str
    ok: bool
    value: object | None
    raw: bytes


LD2450_PROFILE = BleProfile(
    service_uuid="0000ae00-0000-1000-8000-00805f9b34fb",
    notify_uuid="0000ae02-0000-1000-8000-00805f9b34fb",
    write_uuid="0000ae01-0000-1000-8000-00805f9b34fb",
)


class _Commands:
    def read_version(self) -> bytes:
        return build_config_frame(0xA000)

    def reboot(self) -> bytes:
        return build_config_frame(0xA300)

    def factory_reset(self) -> bytes:
        return build_config_frame(0xA200)

    def set_tracking_mode(self, mode: TrackingMode) -> bytes:
        if mode is TrackingMode.SINGLE:
            return build_config_frame(0x8000)
        if mode is TrackingMode.MULTI:
            return build_config_frame(0x9000)
        raise ValueError(f"unsupported tracking mode: {mode!r}")

    def read_tracking_mode(self) -> bytes:
        return build_config_frame(0x9100)

    def read_filtration(self) -> bytes:
        return build_config_frame(0xC100)

    def set_filtration(self, mode: FiltrationMode, areas: list[Area] | tuple[Area, ...] = ()) -> bytes:
        mode_payload = _filtration_mode_payload(mode)
        area_payload = b"".join(_encode_area(area) for area in areas[:3])
        area_payload += b"\x00" * (24 - len(area_payload))
        return build_config_frame(0xC200, mode_payload + area_payload)


commands = _Commands()


def is_ld2450_name(name: str | None) -> bool:
    return bool(name and LD2450_NAME_PATTERN.search(name))


def parse_report(data: bytes) -> LD2450Report:
    if not data.startswith(bytes.fromhex("AAFF0300")):
        raise ParseError("not an LD2450 target report")
    if len(data) < 12:
        raise ParseError("incomplete LD2450 target report")

    targets = []
    for offset in (4, 12, 20):
        if len(data) < offset + 8:
            break
        slot = data[offset:offset + 8]
        if slot == b"\x00" * 8:
            continue

        x_mm = _decode_app_signed(slot[0:2])
        y_mm = _decode_app_signed(slot[2:4])
        speed_cm_s = _decode_app_signed(slot[4:6])
        distance_mm = round(math.hypot(x_mm, y_mm))
        angle_degrees = 90 - math.degrees(math.atan2(y_mm, x_mm))
        targets.append(Target(x_mm, y_mm, speed_cm_s, distance_mm, angle_degrees))

    return LD2450Report(tuple(targets), data)


def parse_response(data: bytes) -> Response:
    try:
        frame = next(iter_hlk_frames([data], flush=True))
    except (FrameError, StopIteration) as error:
        raise ParseError("not an HLK config response") from error

    if not frame.startswith(CONFIG_HEADER) or not frame.endswith(CONFIG_FOOTER):
        raise ParseError("not an HLK config response")

    command = frame[6:8].hex().upper()
    ok = frame[8:10] == b"\x00\x00"
    payload = frame[10:-4]
    value = _parse_response_value(command, payload)
    return Response(command, ok, value, frame)


class LD2450:
    def __init__(self, address: str, *, client_factory=None):
        self.address = address
        self.client_factory = client_factory
        self.client = None
        self._client_context = None
        self._reports = asyncio.Queue()
        self._responses = asyncio.Queue()

    @classmethod
    async def scan(cls, *, timeout: float = 5.0, scanner=None, include_all: bool = False) -> list[DiscoveredRadar]:
        if scanner is None:
            from bleak import BleakScanner

            scanner = BleakScanner

        discovered = await _discover(scanner, timeout)
        devices = []
        for device, advertisement in _iter_discovered(discovered):
            name = _device_name(device, advertisement)
            if not include_all and not is_ld2450_name(name):
                continue
            devices.append(
                DiscoveredRadar(
                    name=name or "<unnamed>",
                    address=getattr(device, "address"),
                    rssi=_rssi(device, advertisement),
                    service_uuids=_service_uuids(advertisement),
                )
            )
        return devices

    @classmethod
    async def connect(cls, address: str, *, client_factory=None) -> LD2450:
        return cls(address, client_factory=client_factory)

    @classmethod
    async def find(cls, *, timeout: float = 5.0, scanner=None, client_factory=None) -> LD2450:
        devices = await cls.scan(timeout=timeout, scanner=scanner)
        if not devices:
            raise RuntimeError("no LD2450 radar found")
        return await cls.connect(devices[0].address, client_factory=client_factory)

    async def __aenter__(self) -> LD2450:
        if self.client_factory is None:
            from bleak import BleakClient

            self.client_factory = BleakClient

        client = self.client_factory(self.address)
        self.client = client
        if hasattr(client, "__aenter__"):
            self._client_context = client
            self.client = await client.__aenter__()
        elif hasattr(client, "connect"):
            await client.connect()
        await self.client.start_notify(LD2450_PROFILE.notify_uuid, self._on_notification)
        return self

    async def __aexit__(self, exc_type, exc, traceback) -> None:
        if self._client_context is not None:
            await self._client_context.__aexit__(exc_type, exc, traceback)
            return
        if self.client is not None and hasattr(self.client, "disconnect"):
            await self.client.disconnect()

    async def reports(self):
        while True:
            yield await self._reports.get()

    async def write(self, data: bytes) -> None:
        await self.client.write_gatt_char(LD2450_PROFILE.write_uuid, data, response=False)

    async def reboot(self) -> None:
        await self.write(commands.reboot())

    async def factory_reset(self) -> None:
        await self.write(commands.factory_reset())

    async def set_tracking_mode(self, mode: TrackingMode) -> None:
        await self.write(commands.set_tracking_mode(mode))

    async def set_filtration(self, mode: FiltrationMode, areas: list[Area] | tuple[Area, ...] = ()) -> None:
        await self.write(commands.set_filtration(mode, areas))

    async def read_version(self, *, timeout: float = 2.0) -> Response:
        await self.write(commands.read_version())
        return await self._next_response("A001", timeout=timeout)

    async def read_tracking_mode(self, *, timeout: float = 2.0) -> Response:
        await self.write(commands.read_tracking_mode())
        return await self._next_response("9101", timeout=timeout)

    async def read_filtration(self, *, timeout: float = 2.0) -> Response:
        await self.write(commands.read_filtration())
        return await self._next_response("C101", timeout=timeout)

    async def _next_response(self, command: str, *, timeout: float) -> Response:
        while True:
            response = await asyncio.wait_for(self._responses.get(), timeout=timeout)
            if response.command == command:
                return response

    def _on_notification(self, _sender, data: bytearray | bytes) -> None:
        payload = bytes(data)
        try:
            if payload.startswith(bytes.fromhex("AAFF0300")):
                self._reports.put_nowait(parse_report(payload))
            elif payload.startswith(CONFIG_HEADER):
                self._responses.put_nowait(parse_response(payload))
        except ParseError:
            return


def report_to_json(report: LD2450Report) -> str:
    return json.dumps({"targets": [asdict(target) for target in report.targets]})


def _decode_app_signed(data: bytes) -> int:
    raw = int.from_bytes(data, "little")
    if data[1] >= 0x80:
        return raw - 32768
    return -raw


def _filtration_mode_payload(mode: FiltrationMode) -> bytes:
    if mode is FiltrationMode.OFF:
        return bytes.fromhex("0000")
    if mode is FiltrationMode.ONLY_AREA:
        return bytes.fromhex("0100")
    if mode is FiltrationMode.EXCLUDE_AREA:
        return bytes.fromhex("0200")
    raise ValueError(f"unsupported filtration mode: {mode!r}")


def _encode_area(area: Area) -> bytes:
    return b"".join(
        value.to_bytes(2, "little", signed=True)
        for value in (area.x1_mm, area.y1_mm, area.x2_mm, area.y2_mm)
    )


def _parse_response_value(command: str, payload: bytes):
    if command == "A001" and len(payload) >= 6:
        version = payload[2:4][::-1].hex().upper()
        build = payload[4:][::-1].hex().upper()
        return f"{int(version[:2], 16)}.{version[2:4]}.{build}"
    if command == "9101" and len(payload) >= 2:
        return TrackingMode.SINGLE if payload[:2] == bytes.fromhex("0100") else TrackingMode.MULTI
    if command in {"C101", "C201"}:
        return payload
    return None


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


def _rssi(device, advertisement) -> int | None:
    if advertisement is not None and hasattr(advertisement, "rssi"):
        return advertisement.rssi
    return getattr(device, "rssi", None)


async def _discover(scanner, timeout: float):
    try:
        return await scanner.discover(timeout=timeout, return_adv=True)
    except TypeError:
        return await scanner.discover(timeout=timeout)


def _device_name(device, advertisement) -> str | None:
    if advertisement is not None and getattr(advertisement, "local_name", None):
        return advertisement.local_name
    return getattr(device, "name", None)


def _service_uuids(advertisement) -> tuple[str, ...]:
    if advertisement is None:
        return ()
    return tuple(getattr(advertisement, "service_uuids", ()) or ())
