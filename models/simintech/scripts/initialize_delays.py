"""Prepare native working copies of the supplied unit-step experiments.

Set the first *pending sample* of each SimInTech delay. Each output at t=0
still starts at zero. The initial pending sample is calculated from exactly the
same equations as the following samples, using r[0]=1 and zero feedback.
"""
import argparse
import codecs
from fractions import Fraction
from pathlib import Path
import xml.etree.ElementTree as ET


def pending_samples(frequency):
    h = Fraction(1, frequency)
    tf = Fraction('0.52') / 1000
    integral = Fraction('51.40') * h / 2
    derivative = 2 * Fraction('3.37') / (2 * tf + h)
    u = Fraction('66.20') + integral + derivative
    return {'em': Fraction(1), 'im': integral, 'dm': derivative,
            'x1': (100 * h - 5000 * h**2) * u,
            'x2': 1250 * h**2 * u, 'y': Fraction(0)}


def configure(tree, frequency):
    expected = pending_samples(frequency)
    found = set()
    for block in tree.findall('project/page/object'):
        if block.findtext('class_name') != '`Запаздывание на период квантования`':
            continue
        name = block.findtext('name').strip('`')
        props = {p.findtext('name').strip('`'): p for p in block.findall('custom_props/data')}
        assert props['y0'].findtext('value') == '`[0]`' and props['init_by_inputs'].findtext('value') == '`0`'
        first = f'`[{float(expected[name])!r}]`'
        for key in ('value', 'textvalue'):
            props['u0'].find(key).text = first
        found.add(name)
    if found != set(expected):
        raise ValueError(f'Unexpected set of delay blocks: {found}')
    return tree


def display_format(tree):
    for plot in tree.findall('.//enginedata/plot'):
        for fmt in plot.iter('format'):
            fmt.text = '`0.##`'


def write(tree, path):
    with path.open('xb') as f:
        f.write(codecs.BOM_UTF8)
        tree.write(f, encoding='utf-8', xml_declaration=True, short_empty_elements=False)


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('source', type=Path)
    parser.add_argument('new_directory', type=Path)
    args = parser.parse_args()
    args.new_directory.mkdir(exist_ok=True, parents=True)
    for project in sorted(args.source.glob('*_RK2_*Hz.xprt')):
        frequency = int(project.stem.split('_')[-1][:-2])
        tree = configure(ET.parse(project), frequency)
        display_format(tree)
        write(tree, args.new_directory / project.name)
