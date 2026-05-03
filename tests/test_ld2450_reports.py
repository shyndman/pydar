import pytest

from pydar.ld2450 import ParseError, parse_report, parse_response


def test_parses_empty_aa_report():
    report = parse_report(bytes.fromhex("AAFF0300000000000000000000000000000000000000000000000000"))

    assert report.targets == ()


def test_parses_single_target_aa_report():
    report = parse_report(
        bytes.fromhex(
            "AAFF0300"
            "E803" "D087" "6480" "0000"
            "0000000000000000"
            "0000000000000000"
        )
    )

    assert len(report.targets) == 1
    assert report.targets[0].x_mm == -1000
    assert report.targets[0].y_mm == 2000
    assert report.targets[0].speed_cm_s == 100
    assert report.targets[0].distance_mm == 2236
    assert round(report.targets[0].angle_degrees, 2) == -26.57


def test_parses_read_version_response():
    response = parse_response(bytes.fromhex("FDFCFBFA0A00A001000001000201052404030201"))

    assert response.command == "A001"
    assert response.ok
    assert response.value == "1.02.2405"


def test_rejects_unknown_report_header():
    with pytest.raises(ParseError):
        parse_report(bytes.fromhex("F4F3F2F102000000F8F7F6F5"))
