"""Verify what SimInTech saved on the first run and after reopening that file."""
import ast
import json
import math
from pathlib import Path
import struct
import xml.etree.ElementTree as ET

ROOT = Path(__file__).resolve().parents[1]


def field(node, name):
    return node.findtext(name, '').strip('`')


def value(text):
    try:
        return ast.literal_eval(text)
    except (ValueError, SyntaxError):
        return text


def same(a, b):
    if isinstance(a, (tuple, list)):
        return isinstance(b, (tuple, list)) and len(a) == len(b) and all(same(x, y) for x, y in zip(a, b))
    if isinstance(a, (int, float)):
        return isinstance(b, (int, float)) and math.isclose(a, b, rel_tol=2e-14, abs_tol=1e-17)
    return a == b


def layout(path):
    tree = ET.parse(path)
    blocks, wires, outputs = {}, [], {}
    for obj in tree.findall('project/page/object'):
        name = field(obj, 'name')
        if obj.find('end_bl_name') is not None:
            wires.append(tuple(field(obj, key) for key in
                               ('start_bl_name', 'start_port_index', 'end_bl_name', 'end_port_index')))
            continue
        props = {field(d, 'name'): value(field(d, 'value')) for d in obj.findall('custom_props/data')}
        ports = tuple((field(port, 'mode'), field(port, 'side')) for port in obj.findall('ports/port'))
        legends = tuple(field(series, 'title') for series in obj.findall('enginedata/plot/series/series'))
        blocks[name] = (field(obj, 'class_name'), props, ports, legends)
        for d in obj.findall('custom_params/data'):
            if field(d, 'name') == 'allU':
                outputs[name] = value(field(d, 'value'))
    settings = {field(d, 'name'): field(d, 'value') for d in tree.findall('project/layers/layer/parameters/data')}
    return blocks, sorted(wires), outputs, settings


def check(source, saved, restart):
    before, wires, _, expected_settings = layout(source)
    after, actual_wires, final_graph, settings = layout(saved)
    assert before.keys() == after.keys(), f'{saved.name}: block names'
    assert wires == actual_wires, f'{saved.name}: wire endpoints'
    for name in before:
        kind, props, ports, legends = before[name]
        new_kind, new_props, new_ports, new_legends = after[name]
        assert kind == new_kind and ports == new_ports, f'{saved.name}: {name} class or ports'
        assert legends == new_legends, f'{saved.name}: {name} series labels'
        for key in props:
            assert key in new_props and same(props[key], new_props[key]), f'{saved.name}: {name}.{key}'
    for key in ('intmet', 'hmin', 'hmax', 'starttime', 'endtime'):
        assert same(value(expected_settings[key]), value(settings[key])), f'{saved.name}: solver {key}'
    page = ET.parse(saved).find('project/page')
    assert not field(page, 'script'), f'{saved.name}: expected standalone model'
    for plot in page.findall('object/enginedata/plot'):
        for axis in ('leftaxis', 'bottomaxis'):
            assert field(plot.find(axis), 'format') == '0.##', f'{saved.name}: {axis} label precision'
    data = restart.read_bytes()
    length, t = struct.unpack_from('<Id', data)
    assert length == len(data) and math.isclose(t, 12, rel_tol=0, abs_tol=1e-12), f'{restart}: incomplete simulation'
    return {'blocks': len(after), 'wires': len(wires), 'time_s': t, 'final_graph_values': final_graph,
            'axis_format': '0.##', 'plot_legends': {name: list(after[name][3]) for name in ('output', 'error', 'command')}}


def main():
    report = {}
    for original in sorted((ROOT / 'native' / 'inputs').glob('*.xprt')):
        name = original.stem
        saved = ROOT / 'projects' / original.name
        proof = ROOT / 'native' / 'evidence' / name
        first = check(original, saved, proof / 'first.rst')
        second = check(saved, proof / 'resaved.xprt', proof / 'reopened.rst')
        assert first['final_graph_values'] == second['final_graph_values'], name
        report[name] = {'first': first, 'reopened': second}
    target = ROOT / 'native' / 'roundtrip.json'
    target.write_text(json.dumps(report, ensure_ascii=False, indent=2) + '\n', encoding='utf-8')
    for name, result in report.items():
        row = result['reopened']
        print(name, row['blocks'], 'blocks,', row['wires'], 'wires,', row['time_s'], 's')


if __name__ == '__main__':
    main()
