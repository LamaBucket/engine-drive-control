# Source after attaching to a halted, previously loaded target with matching ELF.
# GDB must support Python. No reset, load, or flash command.
python
import csv, gdb
def symbol(name):
    return int(gdb.parse_and_eval(name))
hz = symbol("trace_hz")
n = symbol("trace_count")
assert hz in (100, 500, 1000, 5000) and 0 <= n <= 768
with open("board_trace.csv","w",newline="") as stream:
    writer = csv.writer(stream)
    writer.writerow(["method","f_hz","mode","tick","t_s","r","y","u"])
    records = gdb.parse_and_eval("trace")
    for k in range(n):
        s = records[k]
        tick = int(s["tick"])
        writer.writerow(["RK2",hz,symbol("trace_mode"),tick,tick/hz,*[float(s[key]) for key in ("r","y","u")]])
for metric in ("trace_overflow","missed_periods","isr_max_cycles"):
    print(metric,gdb.parse_and_eval(metric))
if symbol("trace_mode"):
    print("quality", gdb.parse_and_eval("quality"))
end
