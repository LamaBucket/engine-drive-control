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


def plant_matrices(frequency: int, method: str) -> tuple[np.ndarray, np.ndarray]:
    step = 1.0 / frequency
    if method == "rk2":
        return np.eye(3) + step * A + step * step / 2 * (
            A @ A
        ), step * B + step * step / 2 * (A @ B)
    if method == "zoh":
        augmented = np.zeros((4, 4))
        augmented[:3, :3], augmented[:3, 3] = A, B
        discrete = expm(step * augmented)
        return discrete[:3, :3], discrete[:3, 3]
    raise ValueError(method)


def transition_matrix(frequency: int, method: str) -> np.ndarray:
    """Closed-loop state [plant(3), previous I, previous D, previous error]."""
    pid = coefficients(frequency)
    kp, bi, ad, bd = (pid[key]["value"] for key in ("kp", "bi", "ad", "bd"))
    plant_transition, plant_input = plant_matrices(frequency, method)
    b0 = kp + bi + bd
    control_row = np.array([0.0, 0.0, -b0, 1.0, ad, bi - bd])
    closed_loop = np.zeros((6, 6))
    closed_loop[:3, :3] = plant_transition
    closed_loop[:3, :] += plant_input[:, None] * control_row
    closed_loop[3, :] = [0.0, 0.0, -bi, 1.0, 0.0, bi]
    closed_loop[4, :] = [0.0, 0.0, -bd, 0.0, ad, -bd]
    closed_loop[5, 2] = -1.0
    return closed_loop


def rk2(state: np.ndarray, control, step, dtype):
    """Explicit scalar midpoint update, including float32 intermediates."""
    c100, c25, c065 = dtype(100), dtype(25), dtype(0.65)
    emu_derivative = c100 * (control - state[0])
    speed_derivative = c25 * (state[0] - state[1])
    half = step / dtype(2)
    midpoint_emu = state[0] + half * emu_derivative
    midpoint_speed = state[1] + half * speed_derivative
    return np.array(
        [
            state[0] + step * c100 * (control - midpoint_emu),
            state[1] + step * c25 * (midpoint_emu - midpoint_speed),
            state[2] + step * c065 * midpoint_speed,
        ],
        dtype=dtype,
    )


def simulate(frequency: int, method="rk2", dtype=np.float64, duration=12.0):
    pid = coefficients(frequency)
    kp, bi, ad, bd = (dtype(pid[key]["value"]) for key in ("kp", "bi", "ad", "bd"))
    step = dtype(1) / dtype(frequency)
    last_tick = round(duration * frequency)
    state = np.zeros(3, dtype=dtype)
    previous_integral = previous_derivative = previous_error = dtype(0)
    time = np.arange(last_tick + 1, dtype=np.float64) / frequency
    output, control, error = (
        np.empty(last_tick + 1, dtype=np.float64) for _ in range(3)
    )
    if method == "zoh":
        plant_transition, plant_input = plant_matrices(frequency, method)
        plant_transition, plant_input = plant_transition.astype(
            dtype
        ), plant_input.astype(dtype)
    for tick in range(last_tick + 1):
        current_error = dtype(1) - state[2]
        integral = previous_integral + bi * (current_error + previous_error)
        derivative = ad * previous_derivative + bd * (current_error - previous_error)
        command = kp * current_error + integral + derivative
        output[tick], control[tick], error[tick] = (
            float(state[2]),
            float(command),
            float(current_error),
        )
        if tick != last_tick:
            state = (
                rk2(state, command, step, dtype)
                if method == "rk2"
                else plant_transition @ state + plant_input * command
            )
        previous_integral, previous_derivative, previous_error = (
            integral,
            derivative,
            current_error,
        )
    return time, output, control, error


def sampled_metrics(t, y, u, err):
    outside = np.flatnonzero(np.abs(y - 1.0) > 0.02)
    settled = len(outside) == 0 or outside[-1] < len(y) - 1
    if not len(outside):
        settling_time = 0.0
    elif settled:
        settling_time = float(t[outside[-1] + 1])
    else:
        settling_time = None
    peak_index = int(np.argmax(y))
    return {
        "overshoot_pct": float(max(0.0, y[peak_index] - 1.0) * 100),
        "settling_2pct_s_sample_grid": settling_time,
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


def calculate_reference():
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
    return result, traces, response


def save_results(result):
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


def plot_baseline(response):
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


def plot_frequency_study(traces):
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


def plot_integration_comparison(traces):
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


def main():
    OUT.mkdir(parents=True, exist_ok=True)
    result, traces, response = calculate_reference()
    save_results(result)
    plot_baseline(response)
    plot_frequency_study(traces)
    plot_integration_comparison(traces)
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
