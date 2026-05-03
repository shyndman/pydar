from __future__ import annotations

import asyncio
import json
import re
from dataclasses import asdict, dataclass
from enum import Enum

from pydar.frames import REPORT_HEADER, FrameError, build_config_frame, iter_hlk_frames
from pydar.ld2450 import BleProfile, ParseError, Response, parse_response


LD2410_NAME_PATTERN = re.compile(r"(?<![A-Z0-9])LD2410(?!AA|D-B)", re.IGNORECASE)


@dataclass(frozen=True)
class LD2410Profile(BleProfile):
    advertised_service_uuid: str


@dataclass(frozen=True)
class LD2410Report:
    mode: int
    target_state: int
    moving_distance_cm: int
    moving_energy: int
    static_distance_cm: int
    static_energy: int
    detection_distance_cm: int
    raw: bytes


class DistanceGateResolution(Enum):
    METERS_0_2 = "0.2"
    METERS_0_75 = "0.75"


@dataclass(frozen=True)
class LD2410Config:
    max_gate: int
    motion_max_gate: int
    static_max_gate: int
    motion_sensitivity: tuple[int, ...]
    static_sensitivity: tuple[int, ...]
    hold_time_seconds: int


LD2410_PROFILE = LD2410Profile(
    service_uuid="0000fff0-0000-1000-8000-00805f9b34fb",
    notify_uuid="0000fff1-0000-1000-8000-00805f9b34fb",
    write_uuid="0000fff2-0000-1000-8000-00805f9b34fb",
    advertised_service_uuid="0000af30-0000-1000-8000-00805f9b34fb",
)


class _Commands:
    def check_key(self, password: str = "HiLink") -> bytes:
        return build_config_frame(0xA800, _password_bytes(password))

    def set_key(self, password: str) -> bytes:
        return build_config_frame(0xA900, _password_bytes(password))

    def read_info(self) -> bytes:
        return build_config_frame(0x6100)

    def read_version(self) -> bytes:
        return build_config_frame(0xA000)

    def reboot(self) -> bytes:
        return build_config_frame(0xA300)

    def factory_reset(self) -> bytes:
        return build_config_frame(0xA200)

    def enable_engineering_mode(self) -> bytes:
        return build_config_frame(0xFF00, bytes.fromhex("0100"))

    def disable_engineering_mode(self) -> bytes:
        return build_config_frame(0xFE00)

    def read_gate_resolution(self) -> bytes:
        return build_config_frame(0xAB00)

    def set_gate_resolution(self, resolution: DistanceGateResolution) -> bytes:
        if resolution is DistanceGateResolution.METERS_0_2:
            return build_config_frame(0xAA00, bytes.fromhex("0100"))
        if resolution is DistanceGateResolution.METERS_0_75:
            return build_config_frame(0xAA00, bytes.fromhex("0000"))
        raise ValueError(f"unsupported gate resolution: {resolution!r}")

    def set_max_gate_and_hold_time(self, max_gate: int, hold_time_seconds: int) -> bytes:
        _check_u8_gate(max_gate)
        _check_u32(hold_time_seconds, "hold_time_seconds")
        return build_config_frame(
            0x6000,
            b"\x00\x00"
            + max_gate.to_bytes(4, "little")
            + bytes.fromhex("0100")
            + max_gate.to_bytes(4, "little")
            + bytes.fromhex("0200")
            + hold_time_seconds.to_bytes(4, "little"),
        )

    def set_gate_sensitivity(self, gate: int, *, motion: int, static: int) -> bytes:
        _check_u8_gate(gate)
        _check_percent(motion, "motion")
        _check_percent(static, "static")
        return build_config_frame(
            0x6400,
            b"\x00\x00"
            + gate.to_bytes(4, "little")
            + bytes.fromhex("0100")
            + motion.to_bytes(4, "little")
            + bytes.fromhex("0200")
            + static.to_bytes(4, "little"),
        )

    def read_delay_time(self) -> bytes:
        return build_config_frame(0xD300)

    def set_delay_time(self, seconds: float) -> bytes:
        if seconds < 0 or seconds > 5:
            raise ValueError("seconds must be between 0 and 5")
        tenths = round(seconds * 10)
        return build_config_frame(0xB300, tenths.to_bytes(2, "little"))

    def start_ground_noise_calibration(self) -> bytes:
        return build_config_frame(0x0B00, bytes.fromhex("3C00"))


commands = _Commands()


def is_ld2410_name(name: str | None) -> bool:
    return bool(name and LD2410_NAME_PATTERN.search(name))


def parse_report(data: bytes) -> LD2410Report:
    try:
        frame = next(iter_hlk_frames([data], flush=True))
    except (FrameError, StopIteration) as error:
        raise ParseError("not an HLK report frame") from error

    if not frame.startswith(REPORT_HEADER):
        raise ParseError("not an LD2410 report")

    payload = frame[6:-4]
    if len(payload) < 13:
        raise ParseError("incomplete LD2410 report")

    fields = payload[2:-2]
    if len(fields) < 9:
        raise ParseError("incomplete LD2410 report")

    return LD2410Report(
        mode=payload[0],
        target_state=fields[0],
        moving_distance_cm=int.from_bytes(fields[1:3], "little"),
        moving_energy=fields[3],
        static_distance_cm=int.from_bytes(fields[4:6], "little"),
        static_energy=fields[6],
        detection_distance_cm=int.from_bytes(fields[7:9], "little"),
        raw=frame,
    )


def parse_config(data: bytes) -> LD2410Config:
    response = parse_response(data)
    if response.command != "6101" or not response.ok:
        raise ParseError("not an LD2410 config response")

    payload = response.raw[11:-4]
    if len(payload) < 6:
        raise ParseError("incomplete LD2410 config response")

    max_gate = payload[0]
    motion_max_gate = payload[1]
    static_max_gate = payload[2]
    sensitivity_count = max_gate + 1
    expected_length = 3 + (sensitivity_count * 2) + 2
    if len(payload) < expected_length:
        raise ParseError("incomplete LD2410 config response")

    motion_start = 3
    static_start = motion_start + sensitivity_count
    hold_time_start = static_start + sensitivity_count
    return LD2410Config(
        max_gate=max_gate,
        motion_max_gate=motion_max_gate,
        static_max_gate=static_max_gate,
        motion_sensitivity=tuple(payload[motion_start:static_start]),
        static_sensitivity=tuple(payload[static_start:hold_time_start]),
        hold_time_seconds=int.from_bytes(payload[hold_time_start:hold_time_start + 2], "little"),
    )


class LD2410:
    def __init__(self, address: str, *, password: str = "HiLink", client_factory=None):
        self.address = address
        self.password = password
        self.client_factory = client_factory
        self.client = None
        self._client_context = None
        self._reports = asyncio.Queue()
        self._responses = asyncio.Queue()

    @classmethod
    async def connect(cls, address: str, *, password: str = "HiLink", client_factory=None) -> LD2410:
        return cls(address, password=password, client_factory=client_factory)

    async def __aenter__(self) -> LD2410:
        if self.client_factory is None:
            client = await _default_client(self.address)
        else:
            client = self.client_factory(self.address)

        self.client = client
        if hasattr(client, "__aenter__"):
            self._client_context = client
            self.client = await client.__aenter__()
        elif hasattr(client, "connect"):
            await client.connect()
        await self.client.start_notify(LD2410_PROFILE.notify_uuid, self._on_notification)
        response = await self.check_key()
        if not response.ok:
            raise PermissionError("LD2410 password rejected")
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
        await self.client.write_gatt_char(LD2410_PROFILE.write_uuid, data, response=False)

    async def check_key(self, password: str | None = None, *, timeout: float = 8.0) -> Response:
        if password is None:
            password = self.password
        await self.write(commands.check_key(password))
        return await self._next_response("A801", timeout=timeout)

    async def set_password(self, password: str, *, timeout: float = 8.0) -> Response:
        response = await self._run_engineering_command(commands.set_key(password), "A901", timeout=timeout)
        if response.ok:
            self.password = password
        return response

    async def reboot(self) -> None:
        await self.write(commands.reboot())

    async def factory_reset(self) -> None:
        await self.write(commands.factory_reset())

    async def enable_engineering_mode(self) -> None:
        await self.write(commands.enable_engineering_mode())

    async def disable_engineering_mode(self) -> None:
        await self.write(commands.disable_engineering_mode())

    async def start_reporting(self, *, timeout: float = 8.0) -> None:
        await self.read_version(timeout=timeout)

    async def read_config(self, *, timeout: float = 8.0) -> LD2410Config:
        response = await self._run_engineering_command(commands.read_info(), "6101", timeout=timeout)
        return parse_config(response.raw)

    async def read_gate_resolution(self, *, timeout: float = 8.0) -> DistanceGateResolution:
        response = await self._run_engineering_command(commands.read_gate_resolution(), "AB01", timeout=timeout)
        value = response.raw[10:-4]
        if value == bytes.fromhex("0100"):
            return DistanceGateResolution.METERS_0_2
        return DistanceGateResolution.METERS_0_75

    async def set_gate_resolution(self, resolution: DistanceGateResolution, *, timeout: float = 8.0) -> Response:
        return await self._run_engineering_command(commands.set_gate_resolution(resolution), "AA01", timeout=timeout)

    async def set_max_gate_and_hold_time(self, max_gate: int, hold_time_seconds: int, *, timeout: float = 8.0) -> Response:
        return await self._run_engineering_command(
            commands.set_max_gate_and_hold_time(max_gate, hold_time_seconds),
            "6001",
            timeout=timeout,
        )

    async def set_gate_sensitivity(self, gate: int, *, motion: int, static: int, timeout: float = 8.0) -> Response:
        return await self._run_engineering_command(
            commands.set_gate_sensitivity(gate, motion=motion, static=static),
            "6401",
            timeout=timeout,
        )

    async def read_delay_time(self, *, timeout: float = 8.0) -> float:
        response = await self._run_engineering_command(commands.read_delay_time(), "D301", timeout=timeout)
        value = response.raw[10:-4]
        if len(value) < 2:
            raise ParseError("incomplete LD2410 delay response")
        return int.from_bytes(value[:2], "little") / 10

    async def set_delay_time(self, seconds: float, *, timeout: float = 8.0) -> Response:
        return await self._run_engineering_command(commands.set_delay_time(seconds), "B301", timeout=timeout)

    async def start_ground_noise_calibration(self, *, timeout: float = 8.0) -> Response:
        return await self._run_engineering_command(commands.start_ground_noise_calibration(), "0B01", timeout=timeout)

    async def read_version(self, *, timeout: float = 8.0) -> Response:
        await self._enable_engineering_mode(timeout=timeout)
        await self.write(commands.read_info())
        await self._next_response("6101", timeout=timeout)
        await self.write(commands.read_version())
        response = await self._next_response("A001", timeout=timeout)
        await self.write(commands.disable_engineering_mode())
        return response

    async def _run_engineering_command(self, command: bytes, reply_command: str, *, timeout: float) -> Response:
        await self._enable_engineering_mode(timeout=timeout)
        await self.write(command)
        response = await self._next_response(reply_command, timeout=timeout)
        await self.write(commands.disable_engineering_mode())
        return response

    async def _enable_engineering_mode(self, *, timeout: float) -> None:
        await self.write(commands.enable_engineering_mode())
        await self._next_response("FF01", timeout=timeout)

    async def _next_response(self, command: str, *, timeout: float) -> Response:
        while True:
            response = await asyncio.wait_for(self._responses.get(), timeout=timeout)
            if response.command == command:
                return response

    def _on_notification(self, _sender, data: bytearray | bytes) -> None:
        payload = bytes(data)
        try:
            if payload.startswith(REPORT_HEADER):
                self._reports.put_nowait(parse_report(payload))
            else:
                self._responses.put_nowait(parse_response(payload))
        except ParseError:
            return


def report_to_json(report: LD2410Report) -> str:
    data = asdict(report)
    data.pop("raw")
    return json.dumps(data)


async def _default_client(address: str):
    from bleak import BleakClient, BleakScanner

    device = None
    discovered = await BleakScanner.discover(timeout=15, return_adv=True)
    for candidate, _advertisement in discovered.values():
        if candidate.address.upper() == address.upper():
            device = candidate
            break
    return BleakClient(device or address, timeout=20)


def _check_u8_gate(gate: int) -> None:
    if gate < 0 or gate > 8:
        raise ValueError("gate must be between 0 and 8")


def _check_percent(value: int, name: str) -> None:
    if value < 0 or value > 100:
        raise ValueError(f"{name} must be between 0 and 100")


def _check_u32(value: int, name: str) -> None:
    if value < 0 or value > 0xFFFFFFFF:
        raise ValueError(f"{name} must be between 0 and 4294967295")


def _password_bytes(password: str) -> bytes:
    value = password.encode()
    if len(value) != 6:
        raise ValueError("LD2410 password must be exactly 6 UTF-8 bytes")
    return value
