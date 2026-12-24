"""Decode a saved STM32 SRAM dump using the matching ELF symbol table."""

import argparse
import csv
import json
import struct
from pathlib import Path

from elftools.elf.elffile import ELFFile

RAM_BASE = 0x20000000
SAMPLE = struct.Struct("<Ifff")


def load_symbols(elf_path: Path) -> dict:
    with elf_path.open("rb") as stream:
        elf = ELFFile(stream)
        symbols = {
            symbol.name: symbol["st_value"]
            for symbol in elf.get_section_by_name(".symtab").iter_symbols()
        }

    return symbols


def read_capture(elf_path: Path, dump_path: Path) -> dict:
    """Return recorded samples and the final controller state."""
    symbols = load_symbols(elf_path)

    memory = dump_path.read_bytes()

    def unpack(name, layout):
        offset = symbols[name] - RAM_BASE
        size = struct.calcsize(layout)
        if offset < 0 or offset + size > len(memory):
            raise ValueError(f"{name} is outside the supplied SRAM dump")
        return struct.unpack_from(layout, memory, offset)

    (frequency,) = unpack("trace_hz", "<I")
    (mode,) = unpack("trace_mode", "<I")
    (count,) = unpack("trace_count", "<I")
    if frequency not in (100, 500, 1000, 5000) or mode not in (0, 1, 2):
        raise ValueError("Unexpected firmware profile in the SRAM dump")
    if count > 768:
        raise ValueError("Trace count exceeds the firmware buffer capacity")

    # Each record contains tick, reference, output and controller command.
    trace_offset = symbols["trace"] - RAM_BASE
    if trace_offset < 0 or trace_offset + count * SAMPLE.size > len(memory):
        raise ValueError("The trace is incomplete")
    samples = [
        SAMPLE.unpack_from(memory, trace_offset + index * SAMPLE.size)
        for index in range(count)
    ]
    tick, reference, output, control = unpack("latest", SAMPLE.format)
    metrics = {
        "frequency_hz": frequency,
        "mode": mode,
        "latest_tick": tick,
        "reference": reference,
        "output": output,
        "control": control,
        "trace_count": count,
        "trace_overflow": unpack("trace_overflow", "<I")[0],
        "missed_periods": unpack("missed_periods", "<I")[0],
        "isr_max_cycles": unpack("isr_max_cycles", "<I")[0],
    }
    # Fixed-step metrics become final only after the full 12-second run.
    if mode != 0 and tick == 12 * frequency and reference > 0:
        peak, end_error, settling_tick = unpack("quality", "<ffI")
        metrics["overshoot_pct"] = max(0.0, 100 * (peak - reference) / reference)
        metrics["end_error"] = end_error
        metrics["settling_ms"] = (
            1000 * settling_tick / frequency if settling_tick <= tick else None
        )
    return {"metrics": metrics, "samples": samples}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "elf", type=Path, help="ELF of the firmware used for the capture"
    )
    parser.add_argument("dump", type=Path, help="SRAM dump starting at 0x20000000")
    parser.add_argument("output", type=Path, help="Destination for CSV and JSON")
    args = parser.parse_args()

    capture = read_capture(args.elf, args.dump)
    save_capture(capture, args.output)


def save_capture(capture: dict, output_directory: Path):
    output_directory.mkdir(parents=True, exist_ok=True)
    frequency = capture["metrics"]["frequency_hz"]
    with (output_directory / "trace.csv").open("w", newline="") as stream:
        writer = csv.writer(stream)
        writer.writerow(["tick", "t_ms", "r", "y", "u"])
        for tick, reference, output, control in capture["samples"]:
            writer.writerow([tick, 1000 * tick / frequency, reference, output, control])
    (output_directory / "metrics.json").write_text(
        json.dumps(capture["metrics"], indent=2) + "\n", encoding="utf-8"
    )


if __name__ == "__main__":
    main()
