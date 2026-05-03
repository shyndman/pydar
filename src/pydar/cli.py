from __future__ import annotations

import argparse
import asyncio
import json

from pydar.discovery import scan_radars
from pydar.ld2410 import DistanceGateResolution, LD2410, report_to_json as ld2410_report_to_json
from pydar.ld2450 import LD2450, report_to_json as ld2450_report_to_json

RADARS = {
    "ld2410": (LD2410, ld2410_report_to_json),
    "ld2450": (LD2450, ld2450_report_to_json),
}


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(prog="pydar")
    parser.add_argument("--address")
    parser.add_argument("--model", choices=RADARS.keys(), default="ld2450")
    parser.add_argument("--password", default="HiLink")
    subcommands = parser.add_subparsers(dest="command", required=True)

    scan = subcommands.add_parser("scan")
    scan.add_argument("--all", action="store_true")
    scan.add_argument("--timeout", type=float, default=5.0)

    monitor = subcommands.add_parser("monitor")
    monitor.add_argument("--json", action="store_true")

    subcommands.add_parser("info")
    subcommands.add_parser("reboot")
    subcommands.add_parser("factory-reset")

    config = subcommands.add_parser("config")
    config_subcommands = config.add_subparsers(dest="config_command", required=True)

    read = config_subcommands.add_parser("read")
    read.add_argument("--json", action="store_true")

    resolution = config_subcommands.add_parser("set-resolution")
    resolution.add_argument("resolution", choices=["0.2", "0.75"])

    hold = config_subcommands.add_parser("set-hold")
    hold.add_argument("--max-gate", type=int, required=True)
    hold.add_argument("--seconds", type=int, required=True)

    sensitivity = config_subcommands.add_parser("set-sensitivity")
    sensitivity.add_argument("--gate", type=int, required=True)
    sensitivity.add_argument("--motion", type=int, required=True)
    sensitivity.add_argument("--static", type=int, required=True)

    delay = config_subcommands.add_parser("set-delay")
    delay.add_argument("seconds", type=float)

    password = config_subcommands.add_parser("set-password")
    password.add_argument("password")

    config_subcommands.add_parser("ground-noise")
    return parser


def main(argv: list[str] | None = None) -> int:
    args = build_parser().parse_args(argv)
    asyncio.run(_main(args))
    return 0


async def _main(args) -> None:
    if args.command == "scan":
        for device in await scan_radars(timeout=args.timeout, include_all=args.all):
            rssi = "" if device.rssi is None else f" {device.rssi}dBm"
            service_uuids = "" if not device.service_uuids else f" services={','.join(device.service_uuids)}"
            model = "" if device.model == "unknown" else f" {device.model}"
            print(f"{device.address} {device.name}{model}{rssi}{service_uuids}", flush=True)
        return

    if not args.address:
        raise SystemExit("--address is required")

    radar_type, serialize_report = RADARS[args.model]
    connect_args = {"password": args.password} if args.model == "ld2410" else {}
    radar = await radar_type.connect(args.address, **connect_args)
    async with radar:
        if args.command == "monitor":
            if args.model == "ld2410":
                await radar.start_reporting()
            async for report in radar.reports():
                print(serialize_report(report) if args.json else report, flush=True)
        elif args.command == "info":
            print(await radar.read_version(), flush=True)
        elif args.command == "reboot":
            await radar.reboot()
        elif args.command == "factory-reset":
            await radar.factory_reset()
        elif args.command == "config":
            if args.model != "ld2410":
                raise SystemExit("config is currently implemented for --model ld2410")
            await _run_ld2410_config_command(radar, args)


async def _run_ld2410_config_command(radar: LD2410, args) -> None:
    if args.config_command == "read":
        config = await radar.read_config()
        resolution = await radar.read_gate_resolution()
        config_data = _config_to_dict(config) | {
            "gate_resolution_m": float(resolution.value),
        }
        print(json.dumps(config_data) if args.json else config_data, flush=True)
    elif args.config_command == "set-resolution":
        await radar.set_gate_resolution(DistanceGateResolution(args.resolution))
    elif args.config_command == "set-hold":
        await radar.set_max_gate_and_hold_time(args.max_gate, args.seconds)
    elif args.config_command == "set-sensitivity":
        await radar.set_gate_sensitivity(args.gate, motion=args.motion, static=args.static)
    elif args.config_command == "set-delay":
        await radar.set_delay_time(args.seconds)
    elif args.config_command == "set-password":
        await radar.set_password(args.password)
    elif args.config_command == "ground-noise":
        await radar.start_ground_noise_calibration()


def _config_to_dict(config) -> dict:
    return {
        "max_gate": config.max_gate,
        "motion_max_gate": config.motion_max_gate,
        "static_max_gate": config.static_max_gate,
        "motion_sensitivity": list(config.motion_sensitivity),
        "static_sensitivity": list(config.static_sensitivity),
        "hold_time_seconds": config.hold_time_seconds,
    }


if __name__ == "__main__":
    raise SystemExit(main())
