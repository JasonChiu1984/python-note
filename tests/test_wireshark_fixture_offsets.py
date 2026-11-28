from pathlib import Path
import runpy
import struct

EXAMPLE = Path(__file__).resolve().parents[1] / "extensions/python_wireshark_research_tutorial/example.py"


def test_synthetic_tcp_timestamp_options_shift_mbap(capsys):
    lesson = runpy.run_path(str(EXAMPLE))
    capture = lesson["build_pcap"]()
    frame_start = 24 + 16
    ip_start = frame_start + 14
    tcp_start = ip_start + 20
    mbap_start = tcp_start + 20
    options = bytes.fromhex("01 01 08 0a 00 00 00 05 00 00 00 06")
    assert len(capture) == 106
    adjusted = bytearray(capture[:mbap_start] + options + capture[mbap_start:])
    frame_len = len(adjusted) - frame_start
    struct.pack_into("<II", adjusted, 24 + 8, frame_len, frame_len)
    struct.pack_into(">H", adjusted, ip_start + 2, frame_len - 14)
    adjusted[tcp_start + 12] = 8 << 4
    assert len(adjusted) == 118
    assert adjusted[106:] == capture[94:]
    lesson["parse"](bytes(adjusted))
    output = capsys.readouterr().out
    assert "標頭 32 bytes" in output
    assert "交易 42，協定 0，長度 6，Unit 1，FC03 起始 0 數量 10" in output
