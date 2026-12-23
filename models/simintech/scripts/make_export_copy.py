"""Add the native screenshot or text recorder to a separate copy of a clean XPRT.

Usage on Windows:
    python make_export_copy.py model.xprt new-copy.xprt C:/PMSU/exports --mode signals
Use the installed SimInTech to initialize and run the new file to its end time.
"""
import argparse
import ast
import codecs
from copy import deepcopy
from pathlib import Path, PureWindowsPath
import re
import xml.etree.ElementTree as ET


def raw(node, key):
    return node.findtext(key, '').strip('`')


def set_field(node, key, value):
    element = node.find(key)
    if element is None:
        raise ValueError(f'Missing XPRT field {key}')
    element.text = f'`{value}`'


def set_points(node, key, coords):
    set_field(node, key, '[' + ','.join(f'({x:g} , {y:g})' for x, y in coords) + ']')


def add_recorder(page, prefix):
    template = Path(__file__).with_name('templates') / 'three_channel_recorder.xml'
    recorder = ET.parse(template).getroot()
    props = {raw(d, 'name'): d for d in recorder.findall('visual_props/data')}
    script = props['Script'].find('value')
    script.text = (script.text.replace('report1.txt', prefix + '-raw.txt')
                   .replace('Report time = 0..10 sec', 'Report time = 0..12 s')
                   .replace('// time u1 u2 u3', '// t_s y e u'))
    set_field(recorder, 'name', 'Recorder')
    set_field(props['Name'], 'value', 'Recorder')
    for key in ('uid', 'indexstr'):
        recorder.find(key).text = None
    positions = ast.literal_eval(raw(recorder, 'points/value'))
    dx, dy = 1584 - positions[0][0], 700 - positions[0][1]
    set_points(recorder, 'points/value', [(x + dx, y + dy) for x, y in positions])
    objects = page.findall('object')
    index = len(objects)
    page.insert(len(page)-1, recorder)
    for i, (name, port) in enumerate(zip(('y', 'e', 'u'), recorder.findall('ports/port'))):
        source = next(w for w in objects if raw(w, 'start_bl_name') == name and
                      raw(w, 'end_bl_name') in ('output', 'error', 'command'))
        wire = deepcopy(source)
        x, y = float(raw(port, 'x_glob')) + dx, float(raw(port, 'y_glob')) + dy
        set_field(port, 'x_glob', x)
        set_field(port, 'y_glob', y)
        for key, val in [('end_bl_name','Recorder'), ('end_bl_index',index), ('end_port_index',i),
                         ('end_x',x), ('end_y',y)]:
            set_field(wire, key, val)
        start = (float(raw(wire, 'start_x')), float(raw(wire, 'start_y')))
        bends = [(x-16, start[1]), (x-16, y)]
        set_points(wire, 'points/value', bends)
        set_field(wire, 'point_count', len(bends))
        set_points(wire, 'base_points/value', [start, *bends, (x, y)])
        page.insert(len(page)-1, wire)


def prepare(project, output, windows_directory, mode):
    path = PureWindowsPath(windows_directory)
    prefix = path.as_posix().rstrip('/') + '/' + project.stem
    if not path.is_absolute() or not re.fullmatch(r'[A-Za-z]:/[A-Za-z0-9_ ./-]+', prefix):
        raise ValueError('Use an absolute Windows output path and a simple Latin project filename.')
    tree = ET.parse(project)
    page = tree.find('project/page')
    script = page.find('script')
    if (script.text or '').strip('` \t\r\n'):
        raise ValueError('The source should be a clean project with an empty page script.')
    body = ['initialization', '  var gid: integer;', 'end;', 'finalization']
    if mode == 'scheme':
        body += [f'  savescreenshot("{prefix}-scheme.png",2);']
        views = {
            '02_Continuous_PID': [('controller', (200, 46, 850, 460))],
            '03_RK2_1000Hz': [('controller', (210, 20, 895, 610)), ('plant', (980, 48, 1380, 510))],
        }
        for label, region in views.get(project.stem, []):
            rectangle = ','.join(map(str, region))
            body += [f'  zoomrect({rectangle});', f'  savescreenshot("{prefix}-{label}-detail.png",2);']
    else:
        add_recorder(page, prefix)
        for graph in ('output', 'error', 'command'):
            body += [f'  gid = getgraphicidbyengine(getengineofblock(findobjectbyname("{graph}")));',
                     f'  savegraphicscreenshot(gid,2,"{prefix}-{graph}.png");']
    body += ['end;']
    script.text = '#13#10'.join(f'`{line}`' for line in body)
    with output.open('xb') as f:
        f.write(codecs.BOM_UTF8)
        tree.write(f, encoding='utf-8', xml_declaration=True, short_empty_elements=False)


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('project', type=Path)
    parser.add_argument('new_copy', type=Path)
    parser.add_argument('windows_directory')
    parser.add_argument('--mode', choices=['scheme','signals'], required=True)
    args = parser.parse_args()
    prepare(args.project, args.new_copy, args.windows_directory, args.mode)
