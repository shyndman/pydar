import pytest

from pydar.frames import FrameError, build_config_frame, iter_hlk_frames


def test_builds_config_frame_with_little_endian_length_and_command():
    assert build_config_frame(0xA000).hex().upper() == "FDFCFBFA0200A00004030201"


def test_builds_config_frame_with_payload():
    assert build_config_frame(0xA100, bytes.fromhex("0500")).hex().upper() == "FDFCFBFA0400A100050004030201"


def test_reassembles_split_config_frame():
    chunks = [bytes.fromhex("FDFC"), bytes.fromhex("FBFA0200A00004030201")]
    assert [frame.hex().upper() for frame in iter_hlk_frames(chunks)] == ["FDFCFBFA0200A00004030201"]


def test_reassembles_split_report_frame():
    chunks = [bytes.fromhex("F4F3F2F1"), bytes.fromhex("02000000F8F7F6F5")]
    assert [frame.hex().upper() for frame in iter_hlk_frames(chunks)] == ["F4F3F2F102000000F8F7F6F5"]


def test_skips_noise_before_frame():
    chunks = [bytes.fromhex("0000FDFCFBFA0200A00004030201")]
    assert [frame.hex().upper() for frame in iter_hlk_frames(chunks)] == ["FDFCFBFA0200A00004030201"]


def test_rejects_bad_footer():
    with pytest.raises(FrameError):
        list(iter_hlk_frames([bytes.fromhex("FDFCFBFA0200A00000000000")], flush=True))
