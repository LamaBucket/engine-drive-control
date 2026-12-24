#!/usr/bin/env python3
"""Reproducible reference for the first-row EMU coursework.

Python 3.10+; dependencies: numpy, scipy, matplotlib.
Controller: parallel PID with a filtered derivative, all dynamic branches
transformed by Tustin. The model update uses midpoint RK2 and a held command.
A separate exact-ZOH model is computed for comparison with a continuous plant.
CSV columns are sampled at the beginning of each interval: u[k] acts on
[k*Ts,(k+1)*Ts). No saturation, ADC quantization, noise or extra delay is used.
"""

from __future__ import annotations

import csv
import json
from fractions import Fraction as F
from pathlib import Path

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np
from scipy.linalg import expm
from scipy.optimize import brentq
from scipy.signal import bilinear

ROOT = Path(__file__).resolve().parent
OUT = ROOT.parents[1] / "build" / "reference"
KP, KI, KD, TF = F("66.2"), F("51.4"), F("3.37"), F("0.52") / 1000
FREQUENCIES = (100, 500, 1000, 5000)
# Scaled physical states: x1=u_armature/500, x2=omega/650, x3=angle.
A = np.array([[-100.0, 0.0, 0.0], [25.0, -25.0, 0.0], [0.0, 0.65, 0.0]])
B = np.array([100.0, 0.0, 0.0])
C = np.array([0.0, 0.0, 1.0])


def coefficients(fs: int) -> dict:
    h = F(1, fs)
    a = (2 * TF - h) / (2 * TF + h)
    bd = 2 * KD / (2 * TF + h)
    bi = KI * h / 2
    b0 = KP + bi + bd
    b1 = -KP * (1 + a) + bi * (1 - a) - 2 * bd
    b2 = KP * a - bi * a + bd
    values = {
        "kp": KP,
        "bi": bi,
        "ad": a,
        "bd": bd,
        "b0": b0,
        "b1": b1,
        "b2": b2,
        "u1": 1 + a,
        "u2": -a,
    }
    return {
        key: {"fraction": str(value), "value": float(value)}
        for key, value in values.items()
    }


def plant_matrices(fs: int, method: str) -> tuple[np.ndarray, np.ndarray]:
    h = 1.0 / fs
    if method == "rk2":
        return np.eye(3) + h * A + h * h / 2 * (A @ A), h * B + h * h / 2 * (A @ B)
    if method == "zoh":
        aug = np.zeros((4, 4))
        aug[:3, :3], aug[:3, 3] = A, B
        E = expm(h * aug)
        return E[:3, :3], E[:3, 3]
    raise ValueError(method)


def transition_matrix(fs: int, method: str) -> np.ndarray:
    """Closed-loop state [plant(3), previous I, previous D, previous error]."""
    co = coefficients(fs)
    kp, bi, ad, bd = (co[key]["value"] for key in ("kp", "bi", "ad", "bd"))
    Ap, Bp = plant_matrices(fs, method)
    b0 = kp + bi + bd
    urow = np.array([0.0, 0.0, -b0, 1.0, ad, bi - bd])
    M = np.zeros((6, 6))
    M[:3, :3] = Ap
    M[:3, :] += Bp[:, None] * urow
    M[3, :] = [0.0, 0.0, -bi, 1.0, 0.0, bi]
    M[4, :] = [0.0, 0.0, -bd, 0.0, ad, -bd]
    M[5, 2] = -1.0
    return M


def rk2(x: np.ndarray, u, h, dtype):
    """Explicit scalar midpoint update, including float32 intermediates."""
    c100, c25, c065 = dtype(100), dtype(25), dtype(0.65)
    f1 = c100 * (u - x[0])
    f2 = c25 * (x[0] - x[1])
    f3 = c065 * x[1]
    half = h / dtype(2)
    m1 = x[0] + half * f1
    m2 = x[1] + half * f2
    m3 = x[2] + half * f3
    # m3 does not enter the right-hand side; retained above for explicit RK2.
    _ = m3
    return np.array(
        [x[0] + h * c100 * (u - m1), x[1] + h * c25 * (m1 - m2), x[2] + h * c065 * m2],
        dtype=dtype,
    )


def simulate(fs: int, method="rk2", dtype=np.float64, duration=12.0):
    co = coefficients(fs)
    kp, bi, ad, bd = (dtype(co[key]["value"]) for key in ("kp", "bi", "ad", "bd"))
    h = dtype(1) / dtype(fs)
    n = round(duration * fs)
    x = np.zeros(3, dtype=dtype)
    iprev = dprev = eprev = dtype(0)
    t = np.arange(n + 1, dtype=np.float64) / fs
    y, u, err = (np.empty(n + 1, dtype=np.float64) for _ in range(3))
    if method == "zoh":
        Ap, Bp = plant_matrices(fs, method)
        Ap, Bp = Ap.astype(dtype), Bp.astype(dtype)
    for k in range(n + 1):
        e = dtype(1) - x[2]
        integral = iprev + bi * (e + eprev)
        derivative = ad * dprev + bd * (e - eprev)
        command = kp * e + integral + derivative
        y[k], u[k], err[k] = float(x[2]), float(command), float(e)
        if k != n:
            x = rk2(x, command, h, dtype) if method == "rk2" else Ap @ x + Bp * command
        iprev, dprev, eprev = integral, derivative, e
    return t, y, u, err


def sampled_metrics(t, y, u, err):
    outside = np.flatnonzero(np.abs(y - 1.0) > 0.02)
    settled = len(outside) == 0 or outside[-1] < len(y) - 1
    ts = (
        float(t[outside[-1] + 1])
        if len(outside) and settled
        else 0.0 if not len(outside) else None
    )
    peak_index = int(np.argmax(y))
    return {
        "overshoot_pct": float(max(0.0, y[peak_index] - 1.0) * 100),
        "settling_2pct_s_sample_grid": ts,
        "peak_value": float(y[peak_index]),
        "peak_time_s_sample_grid": float(t[peak_index]),
        "last_value": float(y[-1]),
        "last_error_pct": float(abs(err[-1]) * 100),
        "steady_error_limit": 0.0,
        "max_abs_control": float(np.max(np.abs(u))),
    }


def save_csv(path, signals):
    with path.open("w", newline="", encoding="utf-8") as f:
        writer = csv.writer(f)
        writer.writerow(["t_s", "y", "u", "error"])
        for row in zip(*signals):
            writer.writerow([format(float(value), ".13g") for value in row])


def baseline():
    acl = A - B[:, None] * C
    xinf = -np.linalg.solve(acl, B)

    def response(t):
        return float(C @ ((np.eye(3) - expm(acl * t)) @ xinf))

    t2 = brentq(lambda t: response(t) - 0.98, 0.0, 20.0, xtol=1e-13)
    t5 = brentq(lambda t: response(t) - 0.95, 0.0, 20.0, xtol=1e-13)
    return {
        "closed_loop_poles": [float(v) for v in np.linalg.eigvals(acl)],
        "overshoot_pct": 0.0,
        "settling_2pct_s": t2,
        "settling_5pct_s": t5,
        "steady_error_limit": 0.0,
    }, response


def main():
    OUT.mkdir(parents=True, exist_ok=True)
    base, response = baseline()
    result = {
        "parameters": {
            "kp": float(KP),
            "ki": float(KI),
            "kd": float(KD),
            "tf_s": float(TF),
        },
        "definitions": {
            "reference": "unit step at t=0; all histories and plant states zero",
            "duration_s": 12.0,
            "settling": "first sample after the last sample outside [0.98,1.02]; no interpolation",
            "models": "rk2 = numerical object on board; zoh = exact continuous object at sample times",
            "steady_error": "zero analytic limit of a stable loop; final sampled error is reported separately",
            "limits": "linear model; no saturation, quantization, noise, extra delay or MCU runtime measurement",
            "display": "round display values to at most 2 decimal places; keep exact fractions in computations",
        },
        "coefficients": {str(fs): coefficients(fs) for fs in FREQUENCIES},
        "baseline": base,
        "cases": [],
    }
    traces = {}
    for method in ("rk2", "zoh"):
        for fs in FREQUENCIES:
            data = simulate(fs, method)
            traces[method, fs] = data
            metric = sampled_metrics(*data)
            metric.update(
                method=method,
                frequency_hz=fs,
                precision="float64",
                spectral_radius=float(
                    max(abs(np.linalg.eigvals(transition_matrix(fs, method))))
                ),
            )
            result["cases"].append(metric)
            save_csv(OUT / f"{method}_{fs}Hz.csv", data)
    result["float32_cases"] = []
    for fs in FREQUENCIES:
        f32 = simulate(fs, "rk2", np.float32)
        f64 = traces["rk2", fs]
        metric = sampled_metrics(*f32)
        metric.pop("steady_error_limit")
        metric.update(
            {
                "method": "rk2",
                "frequency_hz": fs,
                "precision": "float32",
                "max_abs_output_difference_from_float64": float(
                    np.max(abs(f32[1] - f64[1]))
                ),
                "max_abs_control_difference_from_float64": float(
                    np.max(abs(f32[2] - f64[2]))
                ),
            }
        )
        result["float32_cases"].append(metric)
        if fs == 1000:
            result["float32_1000Hz"] = metric
            save_csv(OUT / "rk2_1000Hz_float32.csv", f32)
    f64 = traces["rk2", 1000]
    result["rk2_vs_zoh_1000Hz"] = {
        "max_abs_output_difference_sample_grid": float(
            np.max(abs(f64[1] - traces["zoh", 1000][1]))
        ),
    }
    # The full controller transfer function is checked algebraically with exact fractions.
    c = coefficients(1000)
    assert F(c["ad"]["fraction"]) == F(1, 51)
    assert F(c["bd"]["fraction"]) == F(168500, 51)
    assert F(c["bi"]["fraction"]) == F(257, 10000)
    assert F(c["u1"]["fraction"]) == F(52, 51)
    assert F(c["u2"]["fraction"]) == -F(1, 51)
    bn, an = bilinear(
        [float(KP * TF + KD), float(KP + KI * TF), float(KI)],
        [float(TF), 1.0, 0.0],
        fs=1000,
    )
    assert np.allclose(
        bn, [c[k]["value"] for k in ("b0", "b1", "b2")], rtol=0.0, atol=1e-10
    )
    assert np.allclose(
        an, [1.0, -c["u1"]["value"], -c["u2"]["value"]], rtol=0.0, atol=1e-13
    )
    for case in result["cases"]:
        assert case["spectral_radius"] < 1.0, case
        assert case["last_error_pct"] < 2.0, case
    nominal = next(
        c for c in result["cases"] if c["frequency_hz"] == 1000 and c["method"] == "rk2"
    )
    assert nominal["overshoot_pct"] < 15.0
    assert nominal["settling_2pct_s_sample_grid"] <= 0.05
    assert result["float32_1000Hz"]["overshoot_pct"] < 15.0
    assert result["float32_1000Hz"]["settling_2pct_s_sample_grid"] <= 0.05
    (OUT / "reference_results.json").write_text(
        json.dumps(result, ensure_ascii=False, indent=2), encoding="utf-8"
    )
    with (OUT / "metrics_display.csv").open("w", newline="", encoding="utf-8-sig") as f:
        writer = csv.writer(f)
        writer.writerow(
            [
                "model",
                "frequency_Hz",
                "overshoot_percent",
                "settling_2pct_ms",
                "final_error_percent",
            ]
        )
        for c in result["cases"]:
            writer.writerow(
                [
                    c["method"],
                    c["frequency_hz"],
                    f"{c['overshoot_pct']:.2f}",
                    f"{1000*c['settling_2pct_s_sample_grid']:.2f}",
                    f"{c['last_error_pct']:.2f}",
                ]
            )
    plt.rcParams.update({"font.size": 11, "figure.dpi": 150})
    fig, ax = plt.subplots(figsize=(7.8, 4.6))
    tb = np.linspace(0, 7, 1401)
    ax.plot(tb, [response(t) for t in tb], label="Original closed loop")
    ax.axhline(1, color="black", ls="--", lw=0.8)
    ax.axhspan(0.98, 1.02, color="green", alpha=0.1)
    ax.set(
        xlabel="Time, s",
        ylabel="Output y",
        title="Python reference: original closed loop",
    )
    ax.grid(alpha=0.25)
    fig.tight_layout()
    fig.savefig(OUT / "01_baseline.png")
    fig.savefig(OUT / "01_baseline.pdf")
    plt.close(fig)
    fig, axes = plt.subplots(2, 1, figsize=(8, 7.2))
    for fs in FREQUENCIES:
        t, y, _, _ = traces["rk2", fs]
        mask = t <= 0.15
        axes[0].plot(
            1000 * t[mask],
            y[mask],
            marker="o" if fs == 100 else None,
            ms=3,
            label=f"{fs} Hz",
        )
        mask = (t >= 0.03) & (t <= 0.8)
        axes[1].plot(1000 * t[mask], y[mask], label=f"{fs} Hz")
    for ax in axes:
        ax.axhline(1, color="black", ls="--", lw=0.8)
        ax.axhspan(0.98, 1.02, color="green", alpha=0.1)
        ax.set(xlabel="Time, ms", ylabel="Output y")
        ax.grid(alpha=0.25)
        ax.legend()
    axes[0].set_title("Python reference: PID + RK2 object")
    axes[1].set(
        ylim=(0.98, 1.085), title="Longer view: the 5 kHz maximum occurs at 322 ms"
    )
    fig.tight_layout()
    fig.savefig(OUT / "02_frequency_study.png")
    fig.savefig(OUT / "02_frequency_study.pdf")
    plt.close(fig)
    fig, ax = plt.subplots(figsize=(8, 4.8))
    for method in ("rk2", "zoh"):
        t, y, _, _ = traces[method, 1000]
        mask = t <= 0.15
        ax.plot(1000 * t[mask], y[mask], label=method.upper())
    ax.axhline(1, color="black", ls="--", lw=0.8)
    ax.axhspan(0.98, 1.02, color="green", alpha=0.1)
    ax.set(
        xlabel="Time, ms",
        ylabel="Output y",
        title="Python reference: object integration at 1 kHz",
    )
    ax.grid(alpha=0.25)
    ax.legend()
    fig.tight_layout()
    fig.savefig(OUT / "03_rk2_vs_exact_zoh.png")
    fig.savefig(OUT / "03_rk2_vs_exact_zoh.pdf")
    plt.close(fig)
    print(
        json.dumps(
            {
                "baseline": result["baseline"],
                "cases": result["cases"],
                "float32_1000Hz": result["float32_1000Hz"],
                "rk2_vs_zoh_1000Hz": result["rk2_vs_zoh_1000Hz"],
            },
            indent=2,
        )
    )


if __name__ == "__main__":
    main()
