"""Read the coursework XPRT and check the equations at sample times, offline.

This independent check uses numerical properties and wire endpoints in the saved
files. Final acceptance of solver settings and event scheduling requires SimInTech.
"""
import csv
from graphlib import TopologicalSorter
import json
from pathlib import Path
import xml.etree.ElementTree as ET

ROOT = Path(__file__).resolve().parents[1]
PROJECTS = ROOT.parent / 'models' / 'simintech' / 'native' / 'sdk_inputs'


def field(element, key):
    return element.findtext(key, '').strip('`')


def read_project(path):
    blocks, links = {}, {}
    for element in ET.parse(path).findall('./project/page/object'):
        name = field(element, 'name')
        if field(element, 'obj_type') == '101':
            target = field(element, 'end_bl_name')
            port = int(field(element, 'end_port_index'))
            sockets = links.setdefault(target, {})
            assert port not in sockets
            sockets[port] = field(element, 'start_bl_name')
        else:
            assert name not in blocks
            props = {field(d, 'name'): field(d, 'value') for d in element.findall('custom_props/data')}
            blocks[name] = (field(element, 'class_name'), props)
    inputs = {name: [ports[i] for i in sorted(ports)] for name, ports in links.items()}
    return blocks, inputs


def prop(blocks, name, key):
    return json.loads(blocks[name][1][key])


def check_continuous():
    for path in [PROJECTS / '01_Baseline.xprt', PROJECTS / '02_Continuous_PID.xprt']:
        blocks, inputs = read_project(path)
        assert inputs['e'] == ['r', 'y'] and prop(blocks, 'e', 'a') == [1, -1]
        assert inputs['y'] == ['u']
        assert prop(blocks, 'y', 'b') == [[.65]]
        assert prop(blocks, 'y', 'a') == [[0, 1, .05, 4 / 10000]]
        assert prop(blocks, 'y', 'y0') == [[0]]
        if 'D' in blocks:
            assert inputs['u'] == ['P', 'I', 'D'] and prop(blocks, 'u', 'a') == [1, 1, 1]
            assert all(inputs[branch] == ['e'] for branch in inputs['u'])
            assert prop(blocks, 'P', 'a') == 66.20 and prop(blocks, 'I', 'k') == [51.40]
            assert prop(blocks, 'D', 'b') == [[0, 3.37]]
            assert prop(blocks, 'D', 'a') == [[1, 13 / 25000]]
        else:
            assert inputs['u'] == ['e'] and prop(blocks, 'u', 'a') == 1
        print(f'{path.name}: plant and regulator parameters verified')


def check_rk2(frequency):
    path, = PROJECTS.glob(f'*_RK2_{frequency}Hz.xprt')
    blocks, inputs = read_project(path)
    delays = [name for name, (kind, _) in blocks.items() if kind == 'Запаздывание на период квантования']
    sums = [name for name, (kind, _) in blocks.items() if kind == 'Сумматор']
    assert len(delays) == 6 and prop(blocks, 'r', 't') == [0] and prop(blocks, 'r', 'y0') == [0]
    assert all(prop(blocks, name, 'tau') == [1 / frequency] for name in delays)
    assert all(prop(blocks, name, 'init_by_inputs') == 0 for name in delays)
    assert all(len(inputs[name]) == 1 for name in delays)
    assert inputs['output'] == ['r', 'y'] and inputs['command'] == ['u'] and inputs['error'] == ['e']
    weights = {name: prop(blocks, name, 'a') for name in sums}
    assert all(len(weights[name]) == len(inputs[name]) for name in sums)
    order = [name for name in TopologicalSorter({s: inputs[s] for s in sums}).static_order() if name in sums]
    values = {name: prop(blocks, name, 'y0')[0] for name in delays}
    values['r'], = prop(blocks, 'r', 'yk')
    assert all(values[name] == 0 for name in delays) and values['r'] == 1
    max_y, max_u = 0., 0.
    with (ROOT / 'reference' / 'results' / f'rk2_{frequency}Hz.csv').open() as stream:
        for tick, row in enumerate(csv.DictReader(stream)):
            assert abs(float(row['t_s']) - tick / frequency) <= 1e-10
            for name in order:
                values[name] = sum(w * values[src] for w, src in zip(weights[name], inputs[name]))
            assert abs(values['e'] - (1 - values['y'])) < 1e-12
            max_y = max(max_y, abs(values['y'] - float(row['y'])))
            max_u = max(max_u, abs(values['u'] - float(row['u'])))
            values.update({name: values[inputs[name][0]] for name in delays})
    assert tick == 12 * frequency and max_y <= 1e-6 and max_u <= 1e-6
    print(f'{path.name}: {tick + 1} samples, max |dy| {max_y:.2e}, max |du| {max_u:.2e}')


if __name__ == '__main__':
    check_continuous()
    for hz in (100, 500, 1000, 5000):
        check_rk2(hz)
