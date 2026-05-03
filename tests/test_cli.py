from pydar.cli import build_parser


def test_cli_accepts_monitor_json_command():
    args = build_parser().parse_args(["--address", "BB", "monitor", "--json"])

    assert args.address == "BB"
    assert args.model == "ld2450"
    assert args.command == "monitor"
    assert args.json


def test_cli_accepts_ld2410_model():
    args = build_parser().parse_args(["--address", "A0", "--model", "ld2410", "--password", "Secret", "monitor", "--json"])

    assert args.address == "A0"
    assert args.model == "ld2410"
    assert args.password == "Secret"
    assert args.command == "monitor"
    assert args.json


def test_cli_accepts_scan_diagnostics_options():
    args = build_parser().parse_args(["scan", "--all", "--timeout", "8"])

    assert args.command == "scan"
    assert args.all
    assert args.timeout == 8


def test_cli_accepts_ld2410_config_read():
    args = build_parser().parse_args(["--address", "A0", "--model", "ld2410", "config", "read", "--json"])

    assert args.command == "config"
    assert args.config_command == "read"
    assert args.json


def test_cli_accepts_safe_ld2410_config_setters():
    parser = build_parser()

    resolution = parser.parse_args(["--address", "A0", "--model", "ld2410", "config", "set-resolution", "0.2"])
    hold = parser.parse_args(["--address", "A0", "--model", "ld2410", "config", "set-hold", "--max-gate", "8", "--seconds", "5"])
    sensitivity = parser.parse_args(["--address", "A0", "--model", "ld2410", "config", "set-sensitivity", "--gate", "3", "--motion", "45", "--static", "11"])

    assert resolution.resolution == "0.2"
    assert hold.max_gate == 8
    assert hold.seconds == 5
    assert sensitivity.gate == 3
    assert sensitivity.motion == 45
    assert sensitivity.static == 11


def test_cli_accepts_ld2410_password_change():
    args = build_parser().parse_args(["--address", "A0", "--model", "ld2410", "config", "set-password", "Secret"])

    assert args.command == "config"
    assert args.config_command == "set-password"
    assert args.password == "Secret"
