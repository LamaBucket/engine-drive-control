"""Build coursework tables and figures exclusively from SimInTech's text exports."""
import csv
import gzip
import json
from pathlib import Path
import matplotlib
matplotlib.use('Agg')
import matplotlib.pyplot as plt
from matplotlib.ticker import FuncFormatter
import numpy as np

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / 'data'
PLOTS = ROOT / 'plots'
REF = ROOT.parents[1] / 'src' / 'reference' / 'results'


def read_native(case):
    path = OUT / 'native' / (case + '-raw.txt.gz')
    with gzip.open(path, 'rt', encoding='cp1251') as f:
        rows = (s.replace(',', '.') for s in f if s.strip() and not s.lstrip().startswith('//'))
        data = np.loadtxt(rows, delimiter=';')
    if data.shape[1] != 4 or not np.isfinite(data).all():
        raise ValueError(f'{path}: expected finite time, y, e and u')
    t = data[:, 0]
    if np.any(np.diff(t) < -1e-12):
        raise ValueError(f'{path}: nonmonotone native time')
    return data


def metrics(data):
    t, y = data[:, 0], data[:, 1]
    outside = np.flatnonzero((y < .98) | (y > 1.02))
    k = 0 if outside.size == 0 else int(outside[-1] + 1)
    peak = int(np.argmax(y))
    return dict(overshoot_pct=100 * max(0., float(y[peak]) - 1), peak_ms=1000 * float(t[peak]),
                settling_ms=1000 * float(t[k]) if k < len(t) else None,
                end_error_pct=100 * abs(1 - float(y[-1])))


def sample_grid(data, hz):
    # Direct matching on recorded Windows timestamps; no interpolation.
    # A time with several event evaluations uses its last saved value.
    t = data[:, 0]
    expected = np.arange(12 * hz + 1) / hz
    idx = np.searchsorted(t, expected + 1e-10, side='right') - 1
    if np.any(idx < 0) or not np.all(np.abs(t[idx] - expected) <= 1e-10):
        raise ValueError(f'{hz} Hz: missing sample times')
    return data[idx]


def polish(ax, xlabel='Время, мс'):
    fmt = FuncFormatter(lambda x, _: f'{x:.2f}'.rstrip('0').rstrip('.') if abs(x) >= .005 else '0')
    ax.xaxis.set_major_formatter(fmt)
    ax.yaxis.set_major_formatter(fmt)
    ax.set_xlabel(xlabel)
    ax.grid(alpha=.22)


def bands(ax):
    ax.axhspan(.98, 1.02, color='#b6dbc2', alpha=.50, zorder=0)
    ax.axhline(1, color='#435a4e', lw=.8, ls='--')
    ax.axvline(50, color='#8c4937', lw=1, ls=':')
    ax.annotate('50 мс', (50, .04), xycoords=('data', 'axes fraction'),
                xytext=(3, 0), textcoords='offset points', color='#753c23', fontsize=8)
    ax.annotate('Полоса ±2 %', (.99, .98), xycoords=('axes fraction', 'data'),
                xytext=(-1, -3), textcoords='offset points', ha='right', va='top',
                color='#31593a', fontsize=8)


def panel(ax, data, limit, label, discrete=False, **kwargs):
    mask = data[:, 0] <= limit + 1e-12
    x, y = data[mask, 0] * 1000, data[mask, 1]
    ax.plot(x, y, label=label, drawstyle='steps-post' if discrete else 'default', **kwargs)
    ax.set_xlim(0, limit * 1000)
    ax.set_ylabel('Угол y, усл. ед.')
    polish(ax)


def main():
    PLOTS.mkdir(exist_ok=True)
    colors = ['#a04f28', '#6753a3', '#075983', '#257156']
    report = {}
    frequency_rows = []
    fig, both = plt.subplots(1, 2, figsize=(11, 4), layout='constrained')
    continuous = {}
    roundtrip = json.loads((ROOT / 'native' / 'roundtrip.json').read_text(encoding='utf-8'))
    for proj in sorted((ROOT / 'projects').glob('*.xprt')):
        case = proj.stem
        data = read_native(case)
        summary = {'native_rows': len(data), 'native_start_s': float(data[0, 0]), 'native_end_s': float(data[-1, 0])}
        # The recorder copy and the clean, reopened project must end with the same signals.
        graphs = roundtrip[case]['reopened']['final_graph_values']
        endpoint = [graphs['output'][1], graphs['error'][0], graphs['command'][0]]
        summary['recorder_vs_reopened_end_abs'] = np.abs(data[-1, 1:] - endpoint).tolist()
        if not np.allclose(data[-1, 1:], endpoint, rtol=2e-10, atol=1e-9):
            raise ValueError(f'{case}: recorder and reopened project disagree at t=12 s')
        if abs(data[0, 0]) > 1e-10 or abs(data[-1, 0] - 12) > 1e-9:
            raise ValueError(f'{case}: expected native horizon 0..12 s, got {data[[0,-1],0]}')
        if '_RK2_' in case:
            hz = int(case.split('_')[-1][:-2])
            grid = sample_grid(data, hz)
            m = metrics(grid)
            ref = np.loadtxt(REF / f'rk2_{hz}Hz.csv', delimiter=',', skiprows=1)
            if len(ref) != len(grid) or not np.allclose(grid[:, 0], ref[:, 0], rtol=0, atol=1e-10):
                raise ValueError(f'{hz} Hz: native and reference sample times differ')
            if not np.allclose(grid[:, 2], 1 - grid[:, 1], rtol=0, atol=2e-14):
                raise ValueError(f'{hz} Hz: recorded e differs from 1 - y')
            dy = float(np.max(np.abs(grid[:, 1] - ref[:, 1])))
            du = float(np.max(np.abs(grid[:, 3] - ref[:, 2])))
            ref_m = metrics(ref)
            summary.update(m, matched_samples=len(grid), max_abs_y_error=dy, max_abs_u_error=du,
                           reference_settling_ms=ref_m['settling_ms'], first_samples=grid[:4].tolist(),
                           pass_y_tolerance=dy <= 1e-6,
                           pass_settling_tolerance=m['settling_ms'] is not None and
                           abs(m['settling_ms'] - ref_m['settling_ms']) <= 1000 / hz + 1e-8)
            if not (summary['pass_y_tolerance'] and summary['pass_settling_tolerance']):
                raise ValueError(f'{hz} Hz: native output exceeds coursework verification tolerance')
            host_csv = ROOT.parents[1] / 'results' / 'host' / f'host_{hz}Hz.csv'
            if host_csv.is_file():
                host = np.loadtxt(host_csv, delimiter=',', skiprows=1)
                if len(host) != len(grid) or not np.allclose(host[:, 1], grid[:, 0], rtol=0, atol=1e-10):
                    raise ValueError(f'{hz} Hz: firmware and native sample times differ')
                summary['max_abs_y_vs_firmware_host'] = float(np.max(np.abs(grid[:, 1] - host[:, 3])))
                if summary['max_abs_y_vs_firmware_host'] > 1e-4:
                    raise ValueError(f'{hz} Hz: native and firmware outputs differ')
            csvpath = OUT / (case + '.csv')
            with csvpath.open('w', newline='', encoding='utf-8') as stream:
                writer = csv.writer(stream)
                writer.writerow(['t_s','r','y','e','u'])
                writer.writerows((t, 1, y, e, u) for t,y,e,u in grid)
            frequency_rows.append([hz, m['overshoot_pct'], m['settling_ms'], m['end_error_pct'], m['peak_ms']])
            color = colors[(100, 500, 1000, 5000).index(hz)]
            single, axes = plt.subplots(1, 2, figsize=(10, 4), layout='constrained')
            for i, limit in enumerate((.15, 1.)):
                for ax in (axes[i], both[i]):
                    panel(ax, grid, limit, f'{hz} Гц', discrete=True, color=color, lw=1.5)
            axes[1].set_ylim(.97, 1.09)
            for ax in axes:
                bands(ax)
            single.suptitle(f'SimInTech · ПИД + RK2 · {hz} Гц')
            single.savefig(PLOTS / (case + '.png'), dpi=160)
            plt.close(single)
        else:
            summary.update(metrics(data))
            continuous[case] = data
            # Keep full precision in the archival CSV. The raw text is kept as well.
            with gzip.open(OUT / (case + '.csv.gz'), 'wt', newline='', encoding='utf-8', compresslevel=4) as stream:
                stream.write('t_s,y,e,u\n')
                np.savetxt(stream, data, fmt='%.17g', delimiter=',')
        report[case] = summary
    both[1].set_ylim(.97, 1.09)
    for ax in both:
        bands(ax)
        handles, labels = ax.get_legend_handles_labels()
        order = sorted(range(len(labels)), key=lambda i: int(labels[i].split()[0]))
        ax.legend([handles[i] for i in order], [labels[i] for i in order], fontsize=8)
    fig.suptitle('SimInTech · влияние частоты расчёта ПИД и объекта RK2')
    fig.savefig(PLOTS / '04_frequency_comparison.png', dpi=180)
    plt.close(fig)
    fig, axes = plt.subplots(1, 2, figsize=(11, 4), layout='constrained')
    for ax, limit in zip(axes, (.15, 7.)):
        for name, label in [('01_Baseline', 'Исходная система'), ('02_Continuous_PID', 'Непрерывный ПИД')]:
            data = continuous[name]
            sel = data[data[:, 0] <= limit]
            ax.plot(sel[:, 0], sel[:, 1], label=label)
        ax.axhspan(.98, 1.02, color='#b6dbc2', alpha=.50)
        ax.set_ylabel('Угол y, усл. ед.')
        ax.set_xlim(0, limit)
        ax.legend()
        polish(ax, 'Время, с')
    fig.suptitle('SimInTech · единичный скачок в непрерывном замкнутом контуре')
    fig.savefig(PLOTS / '02_continuous_comparison.png', dpi=160)
    plt.close(fig)
    (OUT / 'native_metrics.json').write_text(json.dumps(report, ensure_ascii=False, indent=2) + '\n', encoding='utf-8')
    for path in (ROOT / 'metrics_display.csv', OUT / 'metrics_display.csv'):
        with path.open('w', newline='', encoding='utf-8-sig') as f:
            writer = csv.writer(f)
            writer.writerow(['source', 'frequency_Hz', 'overshoot_pct', 'settling_ms', 'end_error_pct', 'peak_ms'])
            for hz, *numbers in sorted(frequency_rows):
                writer.writerow(['SimInTech / RK2', hz, *['' if x is None else f'{x:.2f}' for x in numbers]])


if __name__ == '__main__':
    main()
