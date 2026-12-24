"""Run shared firmware math and compare every sample against the supplied reference."""

import csv
import subprocess
from pathlib import Path
import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np
from matplotlib.ticker import FormatStrFormatter


def main():
    root = Path(__file__).resolve().parents[1] / "firmware"
    out = root.parents[1] / "build" / "host"
    out.mkdir(parents=True, exist_ok=True)
    fig, axes = plt.subplots(2, 1, figsize=(8, 7), constrained_layout=True)
    nom, nominal = plt.subplots(
        2, 1, figsize=(8, 7), constrained_layout=True, sharex=True
    )
    with (out / "metrics_display.csv").open("w", newline="") as report:
        writer = csv.writer(report)
        writer.writerow(
            [
                "f_Hz",
                "overshoot_pct",
                "settling_ms",
                "end_error_pct",
                "max_y_diff_micro_units",
                "peak_ms",
            ]
        )
        for hz in (100, 500, 1000, 5000):
            path = out / f"host_{hz}Hz.csv"
            with path.open("w") as stream:
                log = subprocess.run(
                    [root / "build/host", str(hz)],
                    stdout=stream,
                    stderr=subprocess.PIPE,
                    check=True,
                    text=True,
                )
            peak, settling_tick, end_error = map(float, log.stderr.split())
            data = np.genfromtxt(path, delimiter=",", names=True)
            ref = np.genfromtxt(
                root.parents[1] / "build/reference" / f"rk2_{hz}Hz.csv",
                delimiter=",",
                names=True,
            )
            assert np.array_equal(data["tick"], np.arange(12 * hz + 1))
            assert np.allclose(data["t_s"], ref["t_s"], atol=1e-10, rtol=0)
            assert np.all(data["r"] == 1) and data["y"][0] == 0
            assert abs(data["u"][0] - ref["u"][0]) < 0.001
            assert np.allclose(data["u"], ref["u"], rtol=1e-5, atol=0.01)
            diff = np.max(np.abs(data["y"] - ref["y"]))
            assert diff <= 1 / 10000
            assert settling_tick == np.flatnonzero(abs(data["y"] - 1) > 0.02)[-1] + 1
            assert settling_tick == np.flatnonzero(abs(ref["y"] - 1) > 0.02)[-1] + 1
            assert (
                abs(peak - data["y"].max()) < 1e-7
                and abs(end_error - abs(data["y"][-1] - 1)) < 1e-7
            )
            t = 1000 * data["t_s"]
            writer.writerow(
                [
                    hz,
                    *[
                        f"{x:.2f}"
                        for x in (
                            100 * (peak - 1),
                            1000 * settling_tick / hz,
                            100 * end_error,
                            1e6 * diff,
                            t[np.argmax(data["y"])],
                        )
                    ],
                ]
            )
            for ax, limit in zip(axes, (150, 1000)):
                sel = t <= limit
                ax.plot(
                    t[sel],
                    data["y"][sel],
                    marker="." if hz == 100 else None,
                    label=f"{hz} Hz",
                )
            if hz == 1000:
                sel = t <= 150
                nominal[0].plot(t[sel], data["y"][sel], label="y")
                nominal[0].plot(t[sel], data["r"][sel], "--", label="r")
                nominal[1].step(t[sel], data["u"][sel], where="post", label="u")
    for ax in [*axes, nominal[0]]:
        ax.axhspan(0.98, 1.02, alpha=0.12, color="green")
        ax.set_ylabel("Output")
    axes[1].set_ylim(0.97, 1.09)
    nominal[1].set_ylabel("Control")
    for ax in [*axes, *nominal]:
        ax.grid(alpha=0.25)
        ax.legend()
        ax.set_xlabel("Time, ms")
        ax.yaxis.set_major_formatter(FormatStrFormatter("%.2f"))
    fig.suptitle("Host C / PID + midpoint RK2")
    nom.suptitle("Host C / 1000 Hz / unit step")
    fig.savefig(out / "frequency.png", dpi=180)
    nom.savefig(out / "nominal.png", dpi=180)


if __name__ == "__main__":
    main()
