"""Exercise the actual Cortex-M3 display code and capture the SSD1306 page packets.

The HAL I2C transmit endpoint is replaced in emulator RAM by a capture stub.
No board access. Run make verify before this test to generate the host CSVs.
"""

import argparse
import csv
from pathlib import Path
import struct
from elftools.elf.elffile import ELFFile
from unicorn import Uc, UC_ARCH_ARM, UC_MODE_MCLASS, UC_MODE_THUMB, UC_HOOK_CODE
from unicorn.arm_const import (
    UC_ARM_REG_R0,
    UC_ARM_REG_R1,
    UC_ARM_REG_R2,
    UC_ARM_REG_R3,
    UC_ARM_REG_LR,
    UC_ARM_REG_PC,
    UC_ARM_REG_SP,
    UC_ARM_REG_XPSR,
)

ROOT = Path(__file__).resolve().parents[1] / "firmware"
REGS = [UC_ARM_REG_R0, UC_ARM_REG_R1, UC_ARM_REG_R2, UC_ARM_REG_R3]
STACK = 0x20005000
VIEW = 0x20004700
RETURN = 0x0800FFF0
GPIOA_IDR = 0x40010808
TIM2_CR1 = 0x40000000
ADC1_DR = 0x4001244C


class Target:
    def __init__(self, path):
        cpu = self.cpu = Uc(UC_ARCH_ARM, UC_MODE_THUMB | UC_MODE_MCLASS)
        for base, size in [
            (0x08000000, 65536),
            (0x20000000, 20480),
            (TIM2_CR1, 4096),
            (0x40010000, 0x1000),
            (0x40012000, 0x2000),
            (0xE0001000, 4096),
        ]:
            cpu.mem_map(base, size)
        with path.open("rb") as f:
            elf = ELFFile(f)
            self.sym = {
                s.name: s["st_value"]
                for s in elf.get_section_by_name(".symtab").iter_symbols()
            }
            for seg in elf.iter_segments():
                if seg["p_type"] == "PT_LOAD" and seg["p_filesz"]:
                    cpu.mem_write(seg["p_vaddr"], seg.data())
        cpu.reg_write(UC_ARM_REG_SP, STACK)
        cpu.reg_write(UC_ARM_REG_XPSR, 1 << 24)
        self.packets = []
        endpoint = self.sym["HAL_I2C_Master_Transmit"] & ~1
        cpu.mem_write(endpoint, b"\x00\x20\x70\x47")  # movs r0,#HAL_OK; bx lr
        cpu.hook_add(UC_HOOK_CODE, self.capture_i2c, begin=endpoint, end=endpoint)

    def capture_i2c(self, cpu, address, size, user_data):
        assert cpu.reg_read(REGS[1]) == 0x78
        self.packets.append(
            bytes(cpu.mem_read(cpu.reg_read(REGS[2]), cpu.reg_read(REGS[3])))
        )

    def call(self, name, *args):
        for reg, arg in zip(REGS, args):
            self.cpu.reg_write(reg, arg)
        self.cpu.reg_write(UC_ARM_REG_LR, RETURN | 1)
        self.cpu.emu_start(self.sym[name] | 1, RETURN, count=1000000)
        assert (
            self.cpu.reg_read(UC_ARM_REG_PC) == RETURN
            and self.cpu.reg_read(UC_ARM_REG_SP) == STACK
        )
        return self.cpu.reg_read(REGS[0])

    def display(self, name, *args):
        self.packets.clear()
        self.call(name, *args)
        assert len(self.packets) == 32
        frame = bytearray()
        for page in range(8):
            commands = self.packets[4 * page : 4 * page + 4]
            assert commands[:3] == [bytes([0, 0xB0 + page]), b"\x00\x00", b"\x00\x10"]
            assert len(commands[3]) == 129 and commands[3][0] == 0x40
            frame.extend(commands[3][1:])
        assert frame == self.cpu.mem_read(self.sym["SSD1306_Buffer"], 1024)
        return frame

    def check_text(self, frame, x, y, text):
        width, height, addr = struct.unpack(
            "<BB2xI", self.cpu.mem_read(self.sym["Font_7x10"], 8)
        )
        for ch in text:
            glyph = struct.unpack(
                "<10H", self.cpu.mem_read(addr + 20 * (ord(ch) - 32), 20)
            )
            for j in range(height):
                for i in range(width):
                    assert pixel(frame, x + i, y + j) == (glyph[j] >> (15 - i) & 1), (
                        x,
                        y,
                        ch,
                        i,
                        j,
                    )
            x += width

    def write_word(self, address, value):
        self.cpu.mem_write(address, struct.pack("<I", value))


def pixel(frame, x, y):
    return frame[(y // 8) * 128 + x] >> (y % 8) & 1


def graph_test(hz, preview):
    t = Target(ROOT / "build" / f"pmsu_{hz}_m1.elf")
    with (ROOT.parents[1] / "build" / "host" / f"host_{hz}Hz.csv").open() as f:
        rows = list(csv.DictReader(f))
    points = []
    for row in rows:
        k = int(row["tick"])
        if k > hz * 150 // 1000:
            break
        if k % max(hz // 1000, 1) == 0:
            points.append((k, float(row["r"]), float(row["y"]), float(row["u"])))
    trace = t.sym["trace"]
    # Poison the first point beyond the chart so an incorrect time filter is observable.
    history = b"".join(struct.pack("<Ifff", *p) for p in points + [(hz, 1, 0, 5000)])
    t.cpu.mem_write(trace, history)
    peak = max(float(row["y"]) for row in rows)
    last_out = max(i for i, row in enumerate(rows) if abs(float(row["y"]) - 1) > 0.02)
    ts = last_out + 1
    os = 100 * (peak - 1)

    def draw(tick, count, settling=ts):
        t.cpu.mem_write(VIEW, struct.pack("<IffffI", tick, 1, 1, 0, os, 1))
        return t.display("display_graph", VIEW, trace, count, settling)

    empty = draw(0, 0)
    t.check_text(empty, 0, 53, "OS --  Ts --")
    assert all(not pixel(empty, x, 5) for x in range(31, 127))
    early = draw(points[1][0], 2)
    assert pixel(early, 120, 5) and not pixel(early, 121, 5)
    before = draw(12 * hz - 1, len(points) + 1)
    t.check_text(before, 0, 53, "OS --  Ts --")
    after = draw(12 * hz, len(points) + 1)
    text = f"OS{os:.2f}% Ts{1000*ts/hz:.2f}ms"
    t.check_text(after, 0, 53, text)
    t.check_text(after, 0, 0, "1.10")
    t.check_text(after, 84, 42, "150 ms")
    expected = {(x, 40) for x in range(30, 127)} | {(30, y) for y in range(1, 41)}
    expected.update((x, 5) for x in range(30, 127, 3))
    px, py = 30, 40
    for tick, r, y, u in points:
        x = 30 + (tick * 96 + (hz * 150 // 1000) // 2) // (hz * 150 // 1000)
        yy = 40 - int(max(0, min(1.10, y)) * 39 / 1.10 + 0.5)
        expected.update((col, py) for col in range(px, x + 1))
        expected.update((x, row) for row in range(min(py, yy), max(py, yy) + 1))
        px, py = x, yy
    actual = {
        (x, y) for x in range(30, 127) for y in range(1, 41) if pixel(after, x, y)
    }
    assert actual == expected, (hz, actual ^ expected)
    assert t.cpu.mem_read(trace, len(history)) == history
    last = draw(12 * hz, len(points), 12 * hz)
    t.check_text(last, 0, 53, f"OS{os:.2f}% Ts12.00s")
    unknown = draw(12 * hz, len(points), 12 * hz + 1)
    t.check_text(unknown, 0, 53, f"OS{os:.2f}% Ts>12s")
    if preview and hz == 1000:
        # PGM replicates the transmitted monochrome pixels without adding labels.
        preview.write_bytes(
            b"P5\n128 64\n255\n"
            + bytes(255 * pixel(after, x, y) for y in range(64) for x in range(128))
        )
    print(f'{hz} Hz: {len(points)} plotted samples, 8 SSD1306 pages verified, "{text}"')


def button_test():
    t = Target(ROOT / "build/pmsu_1000_m1.elf")

    def key(ms, pressed):
        t.write_word(GPIOA_IDR, 0 if pressed else 1 << 9)
        return t.call("graph_selected", ms)

    for ms, pressed, graph in [
        (0, False, 1),
        (3, True, 1),
        (8, False, 1),
        (10, True, 1),
        (39, True, 1),
        (40, True, 0),
        (800, True, 0),
        (810, False, 0),
        (840, False, 0),
        (0xFFFFFFF0, True, 0),
        (14, True, 1),
    ]:
        assert key(ms, pressed) == graph
    t = Target(ROOT / "build/pmsu_1000_m1_auto.elf")
    assert [t.call("graph_selected", ms) for ms in [0, 2999, 3000, 5999, 6000]] == [
        1,
        1,
        0,
        0,
        1,
    ]


def numeric_modes():
    for mode in (0, 1, 2):
        t = Target(ROOT / "build" / f"pmsu_1000_m{mode}.elf")
        t.cpu.mem_write(
            VIEW, struct.pack("<IffffI", 0, 1, 0.75, 123, 1.53, int(mode != 0))
        )
        frame = t.display("display", VIEW)
        for y, text in [
            (0, "1000 Hz"),
            (15, "R 1.00"),
            (30, "Y 0.75"),
            (45, "OS % 1.53" if mode else "OS % --"),
        ]:
            t.check_text(frame, 0, y, text)
        if mode == 1:
            continue
        assert "display_graph" not in t.sym and "graph_selected" not in t.sym
        t.call("loop_reset", t.sym["loop"], 1000)
        if mode == 2:
            t.cpu.mem_write(t.sym["fixed_reference"], struct.pack("<f", 0.75))
        t.write_word(t.sym["budget"], 72000)
        t.write_word(TIM2_CR1, 1)
        for i, adc in enumerate((0, 4095, 1024)):
            t.write_word(ADC1_DR, adc)
            t.write_word(0xE0001004, (i + 1) * 72000)
            t.call("TIM2_IRQHandler")
            tick, r, y, u = struct.unpack("<Ifff", t.cpu.mem_read(t.sym["latest"], 16))
            assert tick == i and abs(r - (0.75 if mode == 2 else adc / 4095)) < 1e-7
        t.write_word(t.sym["tick"], 12000)
        t.call("TIM2_IRQHandler")
        assert int.from_bytes(t.cpu.mem_read(TIM2_CR1, 4), "little") == int(mode == 0)
    print(
        "Numeric screens, live/latched VR1, SW1 debounce and automatic switching verified."
    )


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--preview",
        type=Path,
        help="Optional 128x64 PGM of the final 1 kHz framebuffer",
    )
    args = parser.parse_args()
    for freq in (100, 500, 1000, 5000):
        graph_test(freq, args.preview)
    button_test()
    numeric_modes()
