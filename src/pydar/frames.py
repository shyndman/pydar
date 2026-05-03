CONFIG_HEADER = bytes.fromhex("FDFCFBFA")
CONFIG_FOOTER = bytes.fromhex("04030201")
REPORT_HEADER = bytes.fromhex("F4F3F2F1")
REPORT_FOOTER = bytes.fromhex("F8F7F6F5")
_HEADERS = (CONFIG_HEADER, REPORT_HEADER)
_FOOTERS = {
    CONFIG_HEADER: CONFIG_FOOTER,
    REPORT_HEADER: REPORT_FOOTER,
}


class FrameError(ValueError):
    pass


def build_config_frame(command: int, payload: bytes = b"") -> bytes:
    frame_payload = command.to_bytes(2, "big") + payload
    return CONFIG_HEADER + len(frame_payload).to_bytes(2, "little") + frame_payload + CONFIG_FOOTER


def iter_hlk_frames(chunks, *, flush: bool = False):
    buffer = bytearray()

    for chunk in chunks:
        buffer.extend(chunk)
        yield from _drain_frames(buffer)

    if flush:
        _drop_leading_noise(buffer)
        if len(buffer) >= 10:
            header = bytes(buffer[:4])
            if header in _HEADERS:
                payload_length = int.from_bytes(buffer[4:6], "little")
                total_length = payload_length + 10
                if len(buffer) >= total_length:
                    footer = bytes(buffer[total_length - 4:total_length])
                    if footer != _FOOTERS[header]:
                        raise FrameError("HLK frame footer mismatch")
            raise FrameError("incomplete HLK frame")
        if buffer:
            raise FrameError("trailing bytes after HLK frames")


def _drain_frames(buffer: bytearray):
    while True:
        _drop_leading_noise(buffer)
        if len(buffer) < 10:
            return

        header = bytes(buffer[:4])
        if header not in _HEADERS:
            del buffer[0]
            continue

        payload_length = int.from_bytes(buffer[4:6], "little")
        total_length = payload_length + 10
        if len(buffer) < total_length:
            return

        frame = bytes(buffer[:total_length])
        footer = frame[-4:]
        if footer != _FOOTERS[header]:
            raise FrameError("HLK frame footer mismatch")

        del buffer[:total_length]
        yield frame


def _drop_leading_noise(buffer: bytearray) -> None:
    if not buffer:
        return

    starts = [index for header in _HEADERS if (index := buffer.find(header)) != -1]
    if not starts:
        if len(buffer) > 3:
            del buffer[:-3]
        return

    first_start = min(starts)
    if first_start:
        del buffer[:first_start]
