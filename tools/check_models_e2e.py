"""End-to-end check of the 3D model editor (/modelos) through its HTTP API, on scratch copies. Rerunnable.

    python tools/check_models_e2e.py [--scratch D:\\Claude\\scratch_models\\e2e] [--port 8791] [--game mh1]

- Copies «The Limits of Peace» from the game into <scratch>/scenarios (the game folder is only read) and starts its own
  editor_server on that copy (own token, own test project folder). Only that server is killed at the end (by its PID).
- Checks: list and preview of game models and of mod models (Deadlock, Modern World Reloaded, 1836, read-only), import
  preview of every format the page offers, save + link to a Sprite, reopen with textures, texture edit, unit link, and a
  structural check of every .nif written (parse back, byte-identical re-serialisation, refs, geometry, textures next to it
  by bare name as NifSkope-edited mod models). NifSkope has no command-line checker: if installed it is only reported.
Exits with an AssertionError on the first failure.
"""
import argparse
import base64
import glob
import io
import json
import os
import secrets
import shutil
import socket
import struct
import subprocess
import sys
import time
import urllib.error
import urllib.parse
import urllib.request
import zipfile

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)

import numpy as np          # noqa: E402
from PIL import Image       # noqa: E402

import gamepaths            # noqa: E402
import nif as N             # noqa: E402
import nif_mesh as M        # noqa: E402

SCEN = 'The Limits of Peace'
SIGS = {bytes.fromhex(h) for h in ('8108822000081018', '6008820000081000', '6008820000410000', '8108822000410c00')}
B = TOKEN = None


# ---------------------------------------------------------------- HTTP
def get(u, raw=False):
    r = urllib.request.urlopen(B + u, timeout=300)
    d = r.read()
    if raw:
        assert 'json' not in (r.headers.get('Content-Type') or ''), d[:300]
        return d
    j = json.loads(d)
    assert not (isinstance(j, dict) and j.get('error')), j
    return j


def post(u, body):
    req = urllib.request.Request(B + u, json.dumps(body).encode(), {'Content-Type': 'application/json', 'X-MH-Token': TOKEN})
    try:
        j = json.loads(urllib.request.urlopen(req, timeout=600).read())
    except urllib.error.HTTPError as e:
        j = json.loads(e.read())
    assert not j.get('error'), '%s -> %s' % (u, j.get('error'))
    return j


def q(s):
    return urllib.parse.quote(s)


def durl(b, mime='application/octet-stream'):
    return 'data:%s;base64,' % mime + base64.b64encode(b).decode()


# ---------------------------------------------------------------- test data
def checker(c1=(220, 30, 30), c2=(30, 30, 220), n=64):
    a = np.zeros((n, n, 3), np.uint8)
    yy, xx = np.mgrid[:n, :n]
    a[((xx // 8 + yy // 8) % 2) == 1] = c1
    a[((xx // 8 + yy // 8) % 2) == 0] = c2
    return Image.fromarray(a, 'RGB')


def enc(img, fmt):
    b = io.BytesIO()
    img.save(b, fmt)
    return b.getvalue()


def has_colours(img, cols, tol=40):
    """True if every colour in cols appears (approximately) in img."""
    a = np.asarray(img.convert('RGB'), int).reshape(-1, 3)
    return all((np.abs(a - np.array(c)).max(1) < tol).any() for c in cols)


RED, BLUE, GREEN, YELLOW = (220, 30, 30), (30, 30, 220), (30, 200, 30), (230, 220, 20)
CUBE_V = np.array([[-1, 0, -1], [1, 0, -1], [1, 2, -1], [-1, 2, -1], [-1, 0, 1], [1, 0, 1], [1, 2, 1], [-1, 2, 1]], float)
CUBE_F = [(0, 1, 2, 3), (4, 7, 6, 5), (0, 4, 5, 1), (3, 2, 6, 7), (1, 5, 6, 2), (0, 3, 7, 4)]
QUV = [(0, 0), (1, 0), (1, 1), (0, 1)]
OBJ = ('mtllib cube.mtl\no Body\n' + ''.join('v %g %g %g\n' % tuple(v) for v in CUBE_V) + ''.join('vt %g %g\n' % t for t in QUV)
       + 'usemtl skin\n' + ''.join('f %s\n' % ' '.join('%d/%d' % (v + 1, k + 1) for k, v in enumerate(f)) for f in CUBE_F)).encode()
MTL = b'newmtl skin\nKd 1 1 1\nmap_Kd textures\\cube.png\n'


def gltf(material=None, colours=None, images=None, textures=None, glb=True, bin_name='cube.bin'):
    """Cube (per-face corners) as .glb or (.gltf, .bin). images: list of (bytes, mime) put in the buffer."""
    pos, uv, col, idx = [], [], [], []
    for f in CUBE_F:
        b = len(pos)
        for k, v in enumerate(f):
            pos.append(CUBE_V[v])
            uv.append(QUV[k])
            col.append(colours[len(col) // 4 % len(colours)] if colours else (1, 1, 1))
        idx += [b, b + 1, b + 2, b, b + 2, b + 3]
    parts, views, accs = [], [], []

    def add(arr, comp, typ, target=None):
        off = sum(len(p) for p in parts)
        d = np.ascontiguousarray(arr).tobytes()
        d += b'\0' * (-len(d) % 4)
        parts.append(d)
        views.append({'buffer': 0, 'byteOffset': off, 'byteLength': len(d), **({'target': target} if target else {})})
        return len(views) - 1
    P = np.array(pos, np.float32)
    accs.append({'bufferView': add(P, 5126, 'VEC3', 34962), 'componentType': 5126, 'count': len(P), 'type': 'VEC3',
                 'min': P.min(0).tolist(), 'max': P.max(0).tolist()})
    accs.append({'bufferView': add(np.array(uv, np.float32), 5126, 'VEC2', 34962), 'componentType': 5126, 'count': len(P), 'type': 'VEC2'})
    accs.append({'bufferView': add(np.array(idx, np.uint16), 5123, 'SCALAR', 34963), 'componentType': 5123, 'count': len(idx), 'type': 'SCALAR'})
    attrs = {'POSITION': 0, 'TEXCOORD_0': 1}
    if colours:
        accs.append({'bufferView': add(np.array([list(c) + [1] for c in col], np.float32), 5126, 'VEC4', 34962), 'componentType': 5126,
                     'count': len(P), 'type': 'VEC4'})
        attrs['COLOR_0'] = 3
    doc = {'asset': {'version': '2.0'}, 'scene': 0, 'scenes': [{'nodes': [0]}], 'nodes': [{'name': 'Body', 'mesh': 0}],
           'meshes': [{'primitives': [{'attributes': attrs, 'indices': 2, **({'material': 0} if material else {})}]}],
           'accessors': accs, 'bufferViews': views}
    if material:
        doc['materials'] = [material]
    if images:
        doc['images'] = []
        for data, mime in images:
            if glb:
                doc['images'].append({'bufferView': add(np.frombuffer(data, np.uint8), 0, ''), 'mimeType': mime})
            else:
                doc['images'].append({'uri': 'tex%d.%s' % (len(doc['images']), mime.split('/')[1])})
        doc['textures'] = textures or [{'source': 0}]
    binb = b''.join(parts)
    doc['buffers'] = [{'byteLength': len(binb), **({} if glb else {'uri': bin_name})}]
    if not glb:
        return json.dumps(doc).encode(), binb
    js = json.dumps(doc).encode()
    js += b' ' * (-len(js) % 4)
    return struct.pack('<III', 0x46546C67, 2, 28 + len(js) + len(binb)) + struct.pack('<II', len(js), 0x4E4F534A) + js + \
        struct.pack('<II', len(binb), 0x004E4942) + binb


def fbx(tex_bytes=None, tex_name='checker.png'):
    """Minimal binary FBX 7.4: the cube with UVs, a material and a diffuse texture (embedded if tex_bytes)."""
    def prop(p):
        if isinstance(p, str):
            b = p.encode()
            return b'S' + struct.pack('<I', len(b)) + b
        if isinstance(p, bytes):
            return b'R' + struct.pack('<I', len(p)) + p
        if isinstance(p, float):
            return b'D' + struct.pack('<d', p)
        if isinstance(p, int):
            return b'L' + struct.pack('<q', p)
        a = np.asarray(p)
        d = a.astype('<f8' if a.dtype.kind == 'f' else '<i4').tobytes()
        return (b'd' if a.dtype.kind == 'f' else b'i') + struct.pack('<III', len(a), 0, len(d)) + d

    def node(name, props, kids, off):
        pb = b''.join(prop(p) for p in props)
        cur = off + 13 + len(name) + len(pb)
        body = b''
        for k in kids:
            kb = node(*k, cur)
            body, cur = body + kb, cur + len(kb)
        if kids:
            body += b'\0' * 13
        return struct.pack('<III', off + 13 + len(name) + len(pb) + len(body), len(props), len(pb)) + bytes([len(name)]) + name.encode() + pb + body

    def P(*a):
        return ('P', list(a), [])
    pvi = [(~v if k == 3 else v) for f in CUBE_F for k, v in enumerate(f)]
    geo = ('Geometry', [100, 'Body\x00\x01Geometry', 'Mesh'], [
        ('Vertices', [CUBE_V.reshape(-1).astype(float)], []), ('PolygonVertexIndex', [np.array(pvi, np.int32)], []),
        ('LayerElementUV', [0], [('MappingInformationType', ['ByPolygonVertex'], []), ('ReferenceInformationType', ['IndexToDirect'], []),
                                 ('UV', [np.array(QUV, float).reshape(-1)], []), ('UVIndex', [np.array([0, 1, 2, 3] * 6, np.int32)], [])]),
        ('LayerElementMaterial', [0], [('MappingInformationType', ['AllSame'], []), ('Materials', [np.array([0], np.int32)], [])])])
    model = ('Model', [200, 'Body\x00\x01Model', 'Mesh'], [('Properties70', [], [P('Lcl Translation', 'Lcl Translation', '', 'A', 0.0, 0.0, 0.0)])])
    mat = ('Material', [300, 'skin\x00\x01Material', ''], [('Properties70', [], [P('DiffuseColor', 'Color', '', 'A', 1.0, 1.0, 1.0)])])
    tex = ('Texture', [400, 'tex\x00\x01Texture', ''], [('RelativeFilename', [tex_name], [])])
    vid = ('Video', [500, 'vid\x00\x01Video', 'Clip'], [('RelativeFilename', [tex_name], [])] + ([('Content', [tex_bytes], [])] if tex_bytes else []))
    top = [('GlobalSettings', [], [('Properties70', [], [('P', ['UpAxis', 'int', 'Integer', '', 1], [])])]),
           ('Objects', [], [geo, model, mat, tex, vid]),
           ('Connections', [], [('C', ['OO', 100, 200], []), ('C', ['OO', 200, 0], []), ('C', ['OO', 300, 200], []),
                                ('C', ['OP', 400, 300, 'DiffuseColor'], []), ('C', ['OO', 500, 400], [])])]
    out = b'Kaydara FBX Binary  \x00\x1a\x00' + struct.pack('<I', 7400)
    for t in top:
        out += node(*t, len(out))
    return out + b'\0' * 13


# ---------------------------------------------------------------- checks
def glb_images(d):
    ln, = struct.unpack_from('<I', d, 12)
    doc = json.loads(d[20:20 + ln])
    binb = d[28 + ln:]
    out = []
    for im in doc.get('images', []):
        v = doc['bufferViews'][im['bufferView']]
        out.append(Image.open(io.BytesIO(binb[v.get('byteOffset', 0):v.get('byteOffset', 0) + v['byteLength']])).convert('RGBA'))
    return out


def preview_has(r, cols, what):
    imgs = glb_images(base64.b64decode(r['glb']))
    assert any(has_colours(i, cols) for i in imgs), '%s: preview without the imported texture (%d images)' % (what, len(imgs))


def check_nif(path, template):
    """Structural check of a written .nif against its template and the game's/mods' conventions."""
    data = open(path, 'rb').read()
    tdata = open(template, 'rb').read()
    assert data.split(b'\n', 1)[0] == tdata.split(b'\n', 1)[0], 'header line differs from the template: %r' % data[:40]
    n = N.Nif.parse(data)
    t = N.Nif.parse(tdata)
    assert n.ver == t.ver and n.ver in (0x0A010000, 0x0A020000), hex(n.ver)
    assert n.header.get('User Version', 0) == t.header.get('User Version', 0)
    assert n.to_bytes() == data, 're-serialisation is not byte-identical'
    assert n.footer['Roots'] == [0] and n.blocks[0]['_type'] == 'NiNode', n.footer
    allowed = set(t.types) | {'NiTriShape', 'NiTriShapeData', 'NiSourceTexture', 'NiPixelData', 'NiTexturingProperty',
                                'NiSkinInstance', 'NiSkinData', 'NiSkinPartition'}
    assert set(n.types) <= allowed, 'block types the template does not use: %s' % (set(n.types) - allowed)
    names = [x['Value'].decode('latin-1') for x in n.header['Block Types']]
    assert sorted(set(names)) == sorted(set(n.types)) and len(n.header['Block Type Index']) == len(n.blocks)
    refs = []
    n.visit_refs(lambda i, c, k: refs.append(c[k]))
    assert all(-1 <= r < len(n.blocks) for r in refs), 'reference out of range'
    d = os.path.dirname(path)
    for i, b in enumerate(n.blocks):
        if b['_type'] in ('NiTriShape', 'NiTriStrips'):
            g = n.blocks[b['Data']]
            nv = len(g['Vertices'])
            assert g['Num Vertices'] == nv and nv > 0, M.name(b)
            pos, nor, uv, col, tris = M.geometry(n, g)
            assert tris.size == 0 or tris.max() < nv, 'triangle index out of range in %s' % M.name(b)
            assert nor is None or len(nor) == nv
            assert uv is None or len(uv) == nv
            if b.get('Skin Instance', -1) >= 0:
                si = n.blocks[b['Skin Instance']]
                part = si.get('Skin Partition', n.blocks[si['Data']].get('Skin Partition', -1))
                assert part >= 0 and n.blocks[part]['Num Skin Partition Blocks'] > 0, 'skin without partition'
        if b['_type'] == 'NiSourceTexture':
            fn = N.string(b.get('File Name', ''))
            if b.get('Use External') == 1:
                assert '/' not in fn and '\\' not in fn, 'texture with a path (pink in game): %s' % fn
                f = M.texture_path(fn, d)
                if 'decal' in fn.lower():
                    continue
                assert f, 'external texture %s missing next to %s' % (fn, path)
                assert os.path.splitext(f)[1].lower() in ('.tga', '.dds', '.bmp'), f
                im = Image.open(f)
                w, h = im.size
                assert w & (w - 1) == 0 and h & (h - 1) == 0, 'texture side not a power of two: %s %s' % (f, im.size)
            else:
                pd = n.blocks[b['Pixel Data']]
                assert pd['_type'] == 'NiPixelData' and pd['Old Fast Compare'] in SIGS, 'unknown texture signature'
    sc = M.scene(n, d)
    M.export_glb(n, d)
    return {'blocks': len(n.blocks), 'shapes': len(sc['shapes']), 'textures': [(x['file'], x['embedded']) for x in sc['textures']]}


def nifskope():
    for p in [shutil.which('NifSkope'), shutil.which('nifskope')] + glob.glob(r'C:\Program Files*\NifTools\NifSkope*\NifSkope.exe') + \
            glob.glob(r'C:\Program Files*\NifSkope*\NifSkope.exe') + glob.glob(r'D:\**\NifSkope.exe', recursive=False):
        if p and os.path.isfile(p):
            return p
    return None


# ---------------------------------------------------------------- run
def start_server(args, scen_root):
    global B, TOKEN
    TOKEN = secrets.token_urlsafe(16)
    B = 'http://127.0.0.1:%d' % args.port
    with socket.socket() as s:
        assert s.connect_ex(('127.0.0.1', args.port)) != 0, 'port %d already in use' % args.port
    env = dict(os.environ, MH_API_TOKEN=TOKEN, PYTHONIOENCODING='utf-8')
    log = open(os.path.join(args.scratch, 'server.log'), 'w', encoding='utf-8')
    p = subprocess.Popen([sys.executable, os.path.join(HERE, 'editor_server.py'), '--puerto', str(args.port), '--no-abrir',
                          '--escenarios', scen_root, '--juego', args.game, '--proyecto', os.path.join(args.scratch, 'proyecto')],
                         stdout=log, stderr=subprocess.STDOUT, env=env, creationflags=getattr(subprocess, 'CREATE_NO_WINDOW', 0))
    for _ in range(240):
        time.sleep(0.5)
        assert p.poll() is None, 'server exited: see %s' % log.name
        with socket.socket() as s:
            if s.connect_ex(('127.0.0.1', args.port)) == 0:
                return p
    raise AssertionError('server did not start')


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--scratch', default=r'D:\Claude\scratch_models\e2e')
    ap.add_argument('--port', type=int, default=8791)
    ap.add_argument('--game', default='mh1')
    args = ap.parse_args()
    game = os.path.abspath(gamepaths.path(args.game))
    args.scratch = os.path.abspath(args.scratch)
    assert not os.path.normcase(args.scratch).startswith(os.path.normcase(game)), 'the scratch folder cannot be inside the game'
    scen_root = os.path.join(args.scratch, 'scenarios')
    if os.path.isdir(scen_root):
        shutil.rmtree(scen_root)      # only the scratch copy made by a previous run
    os.makedirs(scen_root)
    shutil.copytree(os.path.join(gamepaths.scen_root(args.game), SCEN), os.path.join(scen_root, SCEN))
    sdir = os.path.join(scen_root, SCEN)
    proc = start_server(args, scen_root)
    written = []
    try:
        run(sdir, game, written)
    finally:
        proc.terminate()      # only the server this script started
        proc.wait(20)
    ns = nifskope()
    print('NifSkope: %s' % (ns or 'not installed (structural check done with nif.py/nif.xml only)'))
    print('OK: %d .nif written and checked' % len(written))


def run(sdir, game, written):
    rows = get('/api/model/list?name=' + q(SCEN))['models']
    assert len(rows) > 300, len(rows)
    print('list: %d models' % len(rows))
    tank = next(x for x in rows if x['name'] == 'French Advanced Tanks')
    inf = next(x for x in rows if 'Infantry' in x['nif'] and x['model'] == 'game' and x['nif'].endswith('.nif'))
    ship = next(x for x in rows if x['kind'] == 'unidades navales' and x['model'] == 'game')
    air = next(x for x in rows if x['kind'] == 'unidades aéreas' and x['model'] == 'game')
    # 1. game models preview with their (embedded) textures
    seen = set()
    for x in rows:
        if x['model'] == 'missing' or x['kind'] in seen and x not in (tank, inf, ship, air):
            continue
        seen.add(x['kind'])
        i = get('/api/model/info?path=' + q(x['nif']))
        assert i['textures'] and all(t['size'] for t in i['textures']), (x['name'], i['textures'])
        imgs = glb_images(get('/api/model/glb?path=' + q(x['nif']), raw=True))
        assert imgs, x['name']
        png = get('/api/model/tex?path=%s&block=%d' % (q(x['nif']), i['textures'][0]['block']), raw=True)
        assert png[:4] == b'\x89PNG'
    print('game models preview with textures: ok (%d)' % len(seen))
    # 2. mod models (read-only, in the game's scenarios folder): external textures next to the .nif are shown
    mods = 0
    sroot = os.path.join(game, 'Modern Europe', 'system', 'scenarios')
    for mod in ('Deadlock RELOADED', 'The Modern World Reloaded 1022 (WorldMoreRegions)', 'Scenario 1836 ACU New Units Land Artillery'):
        for p in sorted(glob.glob(os.path.join(sroot, mod, 'ui', 'art', '3D', '**', '*.nif'), recursive=True))[:400]:
            try:
                n = N.Nif.load(p)
            except Exception:
                continue        # 20.0.0.4 (Civilization IV) files the game cannot load either
            ext = [b for b in n.blocks if b['_type'] == 'NiSourceTexture' and b.get('Use External') == 1
                   and M.texture_path(N.string(b.get('File Name', '')), os.path.dirname(p))]
            if not ext:
                continue
            i = get('/api/model/info?path=' + q(p))
            bad = [t['file'] for t in i['textures'] if not t['embedded'] and not t['size'] and M.texture_path(t['file'], os.path.dirname(p))]
            assert not bad, (p, bad)
            mods += 1
            if mods % 15 == 1:
                assert glb_images(get('/api/model/glb?path=' + q(p), raw=True)), p
    assert mods >= 20, mods
    print('mod models with external textures previewed: %d' % mods)

    base = {'name': SCEN, 'keep': ['NationLogo', 'Frame', 'Wake', 'Shadow'], 'fit': True, 'parent': '', 'axes': 'mh'}
    PNG, TEXC = enc(checker(), 'PNG'), [RED, BLUE]

    def imp(template, file, ext, extra=None, **kw):
        return post('/api/scen/model_import', {**base, 'template': template['nif'], 'file': durl(file), 'ext': ext,
                                               'extra': {k: durl(v) for k, v in (extra or {}).items()}, **kw})
    # 3. import preview of every format
    T = tank
    preview_has(imp(T, OBJ, 'obj', {'cube.mtl': MTL, 'cube.png': PNG}), TEXC, 'obj+mtl+png')
    preview_has(imp(T, OBJ, 'obj', {'cube.png': PNG}), TEXC, 'obj+png without .mtl')
    zb = io.BytesIO()
    with zipfile.ZipFile(zb, 'w') as z:
        z.writestr('m/cube.obj', OBJ)
        z.writestr('m/cube.mtl', MTL)
        z.writestr('m/textures/cube.png', PNG)
    preview_has(imp(T, zb.getvalue(), 'zip'), TEXC, 'zip')
    mat = {'pbrMetallicRoughness': {'baseColorTexture': {'index': 0}}}
    preview_has(imp(T, gltf(mat, images=[(PNG, 'image/png')]), 'glb'), TEXC, 'glb')
    js, binb = gltf(mat, images=[(PNG, 'image/png')], glb=False)
    preview_has(imp(T, js, 'gltf', {'cube.bin': binb, 'tex0.png': PNG}), TEXC, 'gltf+bin+png')
    r = imp(T, js, 'gltf', {'cube.bin': binb})
    assert any('tex0.png' in x for x in r['result']['placed']), 'missing .gltf texture not reported'
    preview_has(imp(T, gltf(mat, images=[(enc(checker(), 'JPEG'), 'image/jpeg')]), 'glb'), TEXC, 'glb jpeg')
    sg = {'extensions': {'KHR_materials_pbrSpecularGlossiness': {'diffuseTexture': {'index': 0}}}}
    preview_has(imp(T, gltf(sg, images=[(PNG, 'image/png')]), 'glb'), TEXC, 'glb spec-gloss')
    preview_has(imp(T, gltf(mat, images=[(enc(checker(), 'WEBP'), 'image/webp')], textures=[{'extensions': {'EXT_texture_webp': {'source': 0}}}]),
                    'glb'), TEXC, 'glb webp')
    preview_has(imp(T, gltf(colours=[(1, 0, 0), (0, 1, 0)]), 'glb'), [(255, 0, 0), (0, 255, 0)], 'glb vertex colours')
    rt = get('/api/model/glb?path=' + q(ship['nif']), raw=True)       # round trip of an exported game model
    preview_has(imp(T, rt, 'glb'), [], 'glb round trip')
    preview_has(imp(T, fbx(PNG), 'fbx'), TEXC, 'fbx with embedded texture')
    preview_has(imp(T, fbx(None), 'fbx', {'checker.png': PNG}), TEXC, 'fbx + texture file')
    r = imp(T, fbx(None), 'fbx')
    assert any('checker.png' in x for x in r['result']['placed']), 'missing .fbx texture not reported'
    # .nif whose texture is external with a mod author's full path (as in The Modern World)
    src = N.Nif.load(T['nif'])
    ssc = M.scene(src)      # the body's texture (not the hidden muzzle flashes nor the insignia)
    bi = next(ssc['textures'][s['tex']]['block'] for s in ssc['shapes'] if not s['hidden'] and s['tex'] >= 0 and s['name'] != 'NationLogo')
    M.set_texture(src, bi, None, embed=False, file_name=r'c:\users\someone\desktop\tanks\ext_checker.tga')
    src.compact()
    ext_nif = src.to_bytes()
    TGA = enc(checker(GREEN, YELLOW), 'TGA')
    preview_has(imp(T, ext_nif, 'nif', {'ext_checker.tga': TGA}), [GREEN, YELLOW], 'nif + external texture (braxt)')
    r = imp(T, ext_nif, 'nif')
    assert any('ext_checker.tga' in x for x in r['result']['placed']), 'missing .nif texture not reported'
    print('import previews: ok')

    # 4. save + link + reopen
    def saved(row, r, cols):
        assert r.get('notes'), r
        rows2 = get('/api/model/list?name=' + q(SCEN))['models']
        new = next(x for x in rows2 if x['name'] == row['name'] and x['where'] == 'scenario')
        assert new['model'] == 'scenario' and os.path.normcase(os.path.dirname(new['nif'])).endswith(os.path.normcase(os.path.join('3D', 'Custom'))), new
        p = new['nif']
        rep = check_nif(p, row['nif'])
        written.append(p)
        i = get('/api/model/info?path=' + q(p))
        assert all(t['size'] for t in i['textures'] if not t['decal']), i['textures']
        assert any(not t['embedded'] for t in i['textures']), 'the new texture was not written next to the .nif'
        imgs = glb_images(get('/api/model/glb?path=' + q(p), raw=True))
        assert any(has_colours(im, cols) for im in imgs), 'reopened model without its texture'
        # link: the Sprite of the scenario's own SpriteLib points to the Custom .nif; units reach it through the sprite maps
        rel = '/../Modern Europe/system/ui/art/3D/Custom/%s' % os.path.basename(p)
        dl = os.path.join(sdir, 'DisplayLibraries')
        libs = ''.join(open(f, encoding='utf-8', errors='replace').read() for f in glob.glob(os.path.join(dl, 'SpriteLib*.xml')))
        assert rel in libs, 'SpriteLib not linked to %s' % rel
        maps = ''.join(open(f, encoding='utf-8', errors='replace').read() for f in glob.glob(os.path.join(dl, 'MKDTable*.xml')) + [os.path.join(dl, 'SpriteMaps.xml')])
        assert 'value="%s"' % row['name'] in maps, 'no unit template/country uses Sprite %s' % row['name']
        sx = open(os.path.join(sdir, 'scenario.xml'), encoding='utf-8', errors='replace').read()
        assert 'name="strSpriteLibName" value=""' in sx or 'strSpriteLibName' not in sx
        print('saved %s: %s' % (os.path.basename(p), rep))
        return new, i

    new, i = saved(tank, imp(tank, OBJ, 'obj', {'cube.mtl': MTL, 'cube.png': PNG}, sprite_id=tank['id']), TEXC)
    # texture edit of the saved model: preview, then save
    blk = next(t['block'] for t in i['textures'] if not t['embedded'])
    GPNG = enc(checker(GREEN, YELLOW), 'PNG')
    preview_has(post('/api/scen/model_texture', {'name': SCEN, 'path': new['nif'], 'block': blk, 'png': durl(GPNG)}), [GREEN, YELLOW], 'texture edit')
    saved(tank, post('/api/scen/model_texture', {'name': SCEN, 'path': new['nif'], 'block': blk, 'png': durl(GPNG), 'sprite_id': new['id']}),
          [GREEN, YELLOW])
    saved(ship, imp(ship, ext_nif, 'nif', {'ext_checker.tga': TGA}, sprite_id=ship['id']), [GREEN, YELLOW])
    saved(inf, imp(inf, gltf(colours=[(1, 0, 0), (0, 1, 0)]), 'glb', sprite_id=inf['id']), [(255, 0, 0), (0, 255, 0)])
    saved(air, imp(air, fbx(PNG), 'fbx', sprite_id=air['id']), TEXC)
    # a texture edit on a game model (embedded texture) is also written as a file next to the new .nif
    gi = get('/api/model/info?path=' + q(ship['nif']))
    other = next(x for x in rows if x['kind'] == 'unidades de tierra' and x['model'] == 'game' and x['name'] != tank['name']
                 and 'Infantry' not in x['nif'])
    oi = get('/api/model/info?path=' + q(other['nif']))
    osc = M.scene(N.Nif.load(other['nif']))     # the body's texture (not a muzzle flash)
    body = next(osc['textures'][s['tex']]['block'] for s in osc['shapes'] if not s['hidden'] and s['tex'] >= 0 and s['name'] != 'NationLogo')
    t0 = next(t for t in oi['textures'] if t['block'] == body)
    big = checker(GREEN, YELLOW, n=t0['size'][0]).resize(tuple(t0['size']))
    saved(other, post('/api/scen/model_texture', {'name': SCEN, 'path': other['nif'], 'block': t0['block'], 'png': durl(enc(big, 'PNG')),
                                                  'sprite_id': other['id']}), [GREEN, YELLOW])
    assert gi['textures']
    # no texture with a directory, nothing written outside the scratch scenario
    for p in glob.glob(os.path.join(sdir, 'ui', 'art', '3D', 'Custom', '*.nif')):
        check_nif(p, p)


if __name__ == '__main__':
    main()
