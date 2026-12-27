"""Writes the 3D view's shaders (gui/shaders) as WebGL 2 for the Recompia launcher: launcher/web/shaders.js.

    python tools/build_web_shaders.py            writes the file (commit it)
    python tools/build_web_shaders.py --check    says whether it is up to date

Both versions come from the same source: '#version 300 es' takes it as it is but for the binding numbers, the locations
of what goes from the vertex to the fragment shader, and the names of the vertex and instance numbers.
"""
import glob
import json
import os
import re
import sys

HERE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SRC = os.path.join(HERE, 'gui', 'shaders')
OUT = os.path.join(HERE, 'launcher', 'web', 'shaders.js')
HEAD = '''#version 300 es
precision highp float;
precision highp int;
precision highp sampler2D;
precision highp sampler2DArray;
precision highp sampler2DShadow;
#define gl_VertexIndex gl_VertexID
#define gl_InstanceIndex gl_InstanceID
'''


def read(name):
    with open(os.path.join(SRC, name), encoding='utf-8') as f:
        return f.read()


def convert(name):
    body = re.sub(r'(?m)^#include "(.*?)".*$', lambda m: read(m[1]), read(name))
    s = read('common.glsl') + body
    s = s.replace('layout(std140, binding = 0)', 'layout(std140)')
    s = re.sub(r'layout\(binding = \d+\)\s*', '', s)
    between = 'out' if name.endswith('.vert') else 'in'
    s = re.sub(r'layout\(location = \d+\)\s*(flat\s+)?%s\b' % between, lambda m: (m[1] or '') + between, s)
    s = re.sub(r'(?m)//.*$', '', s)
    s = '\n'.join(line.rstrip() for line in s.splitlines() if line.strip())
    return HEAD + s + '\n'


def text():
    names = sorted(os.path.basename(p) for p in glob.glob(os.path.join(SRC, '*.vert')) + glob.glob(os.path.join(SRC, '*.frag')))
    return ('// Made by tools/build_web_shaders.py from gui/shaders. Do not edit.\nexport const SHADERS = '
            + json.dumps({n: convert(n) for n in names}, indent=1) + ';\n')


def main():
    new = text()
    if '--check' in sys.argv:
        with open(OUT, encoding='utf-8') as f:
            same = f.read() == new
        print('up to date' if same else 'out of date: run tools/build_web_shaders.py')
        return 0 if same else 1
    with open(OUT, 'w', encoding='utf-8', newline='\n') as f:
        f.write(new)
    print(f'{OUT}: {len(new):,} bytes')
    return 0


if __name__ == '__main__':
    sys.exit(main())
