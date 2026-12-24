"""Replay the four unit-step ELF images with synthetic timer ticks (Unicorn 2.x).

Run with Python, unicorn and pyelftools. This tests compiled Thumb instructions,
the ISR's ordering, the sampled output and the RAM trace. Clock generation,
peripheral timing, display and pin voltages require a physical board.
"""

import argparse
import hashlib
import csv
import math
from pathlib import Path
import struct

from elftools.elf.elffile import ELFFile
from unicorn import Uc, UC_ARCH_ARM, UC_MODE_MCLASS, UC_MODE_THUMB, UC_HOOK_CODE
from unicorn.arm_const import (
    UC_ARM_REG_LR,
    UC_ARM_REG_PC,
    UC_ARM_REG_R0,
    UC_ARM_REG_R1,
    UC_ARM_REG_SP,
    UC_ARM_REG_XPSR,
)

ROOT = Path(__file__).resolve().parents[1] / "firmware"
FLASH = 0x08000000
RAM = 0x20000000
TIM2_CR1 = 0x40000000
TIM1_CCR1 = 0x40012C34
DWT_CYCCNT = 0xE0001004
RETURN = FLASH + 65536 - 16
STACK = RAM + 20480


def check(frequency, firmware, reference):
    path = firmware / "build" / f"pmsu_{frequency}_m1.elf"
    cpu = Uc(UC_ARCH_ARM, UC_MODE_THUMB | UC_MODE_MCLASS)
    # Peripheral registers are passive memory, so elapsed cycle counts
    # are supplied by the test. They do not measure interrupt duration.
    for address, size in [
        (FLASH, 65536),
        (RAM, 20480),
        (TIM2_CR1, 4096),
        (0x40012000, 4096),
        (0xE0001000, 4096),
    ]:
        cpu.mem_map(address, size)

    with path.open("rb") as stream:
        elf = ELFFile(stream)
        symbols = {
            symbol.name: symbol["st_value"]
            for symbol in elf.get_section_by_name(".symtab").iter_symbols()
        }
        for segment in elf.iter_segments():
            if segment["p_type"] == "PT_LOAD" and segment["p_filesz"]:
                cpu.mem_write(segment["p_vaddr"], segment.data())
        table = elf.get_section_by_name(".isr_vector")
        assert table["sh_addr"] == FLASH
        vectors = struct.unpack_from("<45I", table.data())
        assert vectors[0] == STACK and vectors[1] == symbols["Reset_Handler"]
        assert (
            vectors[15] == symbols["SysTick_Handler"]
            and vectors[44] == symbols["TIM2_IRQHandler"]
        )
        assert path.with_suffix(".bin").read_bytes().startswith(table.data())

    def word(address):
        return struct.unpack("<I", cpu.mem_read(address, 4))[0]

    def set_word(address, value):
        cpu.mem_write(address, struct.pack("<I", value))

    def call(name):
        cpu.reg_write(UC_ARM_REG_LR, RETURN | 1)
        cpu.emu_start(symbols[name] | 1, RETURN, count=100000)
        assert cpu.reg_read(UC_ARM_REG_PC) == RETURN
        assert cpu.reg_read(UC_ARM_REG_SP) == STACK

    cpu.reg_write(UC_ARM_REG_SP, STACK)
    cpu.reg_write(UC_ARM_REG_XPSR, 1 << 24)
    cpu.reg_write(UC_ARM_REG_R0, symbols["loop"])
    cpu.reg_write(UC_ARM_REG_R1, frequency)
    call("loop_reset")
    cpu.mem_write(symbols["fixed_reference"], struct.pack("<f", 1))
    period_cycles = 72000000 // frequency
    set_word(symbols["budget"], period_cycles)
    set_word(TIM2_CR1, 1)
    peak, last_outside, max_error = 0, -1, 0
    expected_trace = bytearray()

    digest = hashlib.sha256()
    instruction_counts = {}
    probe_ticks = (
        {0, 1, 5, 749, 750, 751, 1000, 30000, 59999, 60000}
        if frequency == 5000
        else set()
    )
    with (reference / f"rk2_{frequency}Hz.csv").open() as stream:
        for tick, row in enumerate(csv.DictReader(stream)):
            assert abs(float(row["t_s"]) - tick / frequency) <= 1e-10
            assert word(TIM2_CR1) == 1
            set_word(DWT_CYCCNT, (tick + 1) * period_cycles)
            if tick in probe_ticks:
                # The hook counts Thumb instructions, including software float helpers.
                # It does not approximate physical cycles or exception latency.
                instructions = [0]

                def count_instruction(cpu, address, size, data):
                    instructions[0] += 1

                cpu.ctl_flush_tb()
                hook = cpu.hook_add(UC_HOOK_CODE, count_instruction)
                call("TIM2_IRQHandler")
                cpu.hook_del(hook)
                cpu.ctl_flush_tb()
                instruction_counts[tick] = instructions[0]
                assert instructions[0] > 0
            else:
                call("TIM2_IRQHandler")
            raw = cpu.mem_read(symbols["latest"], 16)
            digest.update(raw)
            index, r, y, u = struct.unpack("<Ifff", raw)
            assert index == tick and r == 1 and math.isfinite(y) and math.isfinite(u)
            if tick == 0:
                assert y == 0 and abs(u - float(row["u"])) < 0.001
            assert math.isclose(u, float(row["u"]), rel_tol=1e-5, abs_tol=0.01)
            assert abs(word(TIM1_CCR1) - 1000 * min(1, max(0, y))) <= 1
            max_error = max(max_error, abs(y - float(row["y"])))
            peak = max(peak, y)
            if abs(y - 1) > 0.02:
                last_outside = tick
            stride = (
                max(frequency // 1000, 1)
                if tick * 100 <= frequency * 15
                else frequency // 50
            )
            if tick % stride == 0:
                expected_trace.extend(raw)

    assert tick == 12 * frequency and word(TIM2_CR1) == 0
    assert max_error <= 1 / 10000 and last_outside < tick
    measured_peak, end_error, settling_tick = struct.unpack(
        "<ffI", cpu.mem_read(symbols["quality"], 12)
    )
    assert measured_peak == peak and settling_tick == last_outside + 1
    assert abs(end_error - abs(1 - y)) < 1e-7
    assert word(symbols["trace_overflow"]) == 0
    assert word(symbols["trace_count"]) * 16 == len(expected_trace)
    assert cpu.mem_read(symbols["trace"], len(expected_trace)) == expected_trace
    print(
        f"{frequency} Hz: {tick + 1} samples, {len(expected_trace) // 16} logged, "
        f"overshoot {100 * (peak - 1):.2f}%, settling {1000 * settling_tick / frequency:.2f} ms, "
        f"max output error {max_error:.2e}"
    )

    assert word(symbols["missed_periods"]) == 0
    return (
        digest.hexdigest(),
        bytes(cpu.mem_read(symbols["quality"], 12)),
        hashlib.sha256(expected_trace).hexdigest(),
        instruction_counts,
    )


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--reference", type=Path, default=ROOT.parents[1] / "build" / "reference"
    )
    parser.add_argument(
        "--baseline", type=Path, help="Previous firmware directory with build/*.elf"
    )
    args = parser.parse_args()
    for hz in (100, 500, 1000, 5000):
        result = check(hz, ROOT, args.reference)
        if args.baseline:
            previous = check(hz, args.baseline, args.reference)
            assert result == previous, f"{hz} Hz: mismatch between firmware versions"
            print("v1/v2 bit-identical samples, final quality and SWD trace")
        if result[-1]:
            print("5000 Hz, sampled tick -> Thumb instructions:", result[-1])
