# Attach with the ELF matching the firmware and halt the core before sourcing.
python
import csv
import gdb

def read_counter(name):
    return int(gdb.parse_and_eval(name))

frequency = read_counter("trace_hz")
mode = read_counter("trace_mode")
sample_count = read_counter("trace_count")
records = gdb.parse_and_eval("trace")

with open("board_trace.csv", "w", newline="") as stream:
    writer = csv.writer(stream)
    writer.writerow(["method", "f_hz", "mode", "tick", "t_s", "r", "y", "u"])
    for index in range(sample_count):
        sample = records[index]
        tick = int(sample["tick"])
        writer.writerow([
            "RK2", frequency, mode, tick, tick / frequency,
            float(sample["r"]), float(sample["y"]), float(sample["u"]),
        ])

for name in ("trace_overflow", "missed_periods", "isr_max_cycles"):
    print(name, read_counter(name))
if mode:
    print("quality", gdb.parse_and_eval("quality"))
end
