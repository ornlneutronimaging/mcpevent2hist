import json
import struct
import sys

import h5py
import pytest

from tdcsophiread.cli.main import main


@pytest.fixture
def run_cli(tmp_path, monkeypatch):
    source = tmp_path / "late.tpx3"
    output = tmp_path / "hits.h5"
    trigger = 1000
    timestamp = trigger + 900_000  # 22.5 ms in 25 ns ticks
    header = 0x33585054 | (3 << 32) | (16 << 48)
    tdc = (0x6F << 56) | (trigger << 12)
    hit = (0xB << 60) | ((timestamp & 0x3FFF) << 30) | (20 << 20) | (timestamp >> 14)
    source.write_bytes(struct.pack("<QQQ", header, tdc, hit))

    def run(config_hz=None, option_hz=None, streaming=False):
        args = ["tdcsophiread", "-i", str(source), "-o", str(output), "--no-parallel"]
        if config_hz is not None:
            config = tmp_path / "config.json"
            config.write_text(json.dumps({"detector": {"timing": {"tdc_frequency_hz": config_hz}}}))
            args.extend(["-c", str(config)])
        if option_hz is not None:
            args.append(f"--tdc-frequency={option_hz}")
        if streaming:
            args.append("--streaming")
        monkeypatch.setattr(sys, "argv", args)
        main()
        return output

    return run


@pytest.mark.parametrize("streaming", [False, True])
@pytest.mark.parametrize(
    "config_hz, option_hz, expected_hz, expected_ticks",
    [
        (None, None, 60, 233_333),
        (None, 30, 30, 900_000),
        (30, None, 30, 900_000),
        (45, 30, 30, 900_000),
        (30, 60, 60, 233_333),
        (None, 80_000_000, 80_000_000, 899_999),
        (40_000_000 / (2**32 - 1), None, 40_000_000 / (2**32 - 1), 900_000),
    ],
)
def test_frequency(run_cli, streaming, config_hz, option_hz, expected_hz, expected_ticks):
    with h5py.File(run_cli(config_hz, option_hz, streaming)) as output:
        assert output["tof" if streaming else "hits/tof"][:].tolist() == [expected_ticks]
        assert output.attrs["tdc_frequency_hz"] == expected_hz


@pytest.mark.parametrize("source", ["config_hz", "option_hz"])
@pytest.mark.parametrize(
    "invalid", [0, -1, float("inf"), float("-inf"), float("nan"), 0.001, 1e9]
)
def test_invalid_frequency(run_cli, source, invalid, capsys):
    with pytest.raises(SystemExit) as error:
        run_cli(**{source: invalid})
    assert error.value.code != 0
    assert "frequency" in capsys.readouterr().err
