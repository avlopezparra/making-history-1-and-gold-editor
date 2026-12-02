"""Ports the unit models of MH: The Great War / The Second World War (.nst) to Making History 1 / Gold (.nif + .kf).

- Rigid units (ships, planes, tanks, guns, trains, balloons): convert(). The TGW meshes and textures replace the geometry
  of the MH1 model of the same class, which keeps its nodes, insignia, muzzle flashes and .kf (MH1 bobbing, propellers...).
  Size follows the MH1 model (fit). Both games put the bow at -Z, Y up.
- Skinned units (infantry, cavalry riders...): convert_skinned(). TGW and MH1 infantry come from the same Maya rig
  (same joints, same units: pelvis / NewRig at 40.6 high), so the TGW skeleton is rebuilt in the MH1 template the way MH1
  stores it (node «J» = translate + jointOrient, «J_Base» = rotateZ·rotateY·rotateX, «J_RotateAxis» = the rest) and
  the TGW clips (Move, Idle2, Attack... from InfantrySkeletonN.nst) become an old-style .kf (NiKeyframeController,
  XYZ Euler keys on J_Base, translation keys on J), like MH1's Infantry.kf.
"""
import copy
import os
import re

import numpy as np

import nif as N
import nif_mesh as M
import nst_model

TGW_MODULES = r'D:/SteamLibrary/steamapps/common/The Great War/content/Making History TGW/modules'
SWW_MODULES = r'D:/SteamLibrary/steamapps/common/Making History SWW/content/Making History SWW/modules'
MODELS = 'unit_models/shared'
MAPPINGS = 'unit_model_mappings/shared/mappings/UnitModelTableData.xml'
MH1_3D = r'C:/Program Files (x86)/Steam/steamapps/common/Making History The Calm and The Storm/Modern Europe/system/ui/art/3D'
# TGW parts that are effects or that the MH1 template already has (insignia, muzzle flashes, wake, smoke)
SKIP = ('Firing', 'Frame', 'Smoke', 'Wake', 'NationLogo', 'Shadow', 'Flag')
# subtrees TGW only shows in some modes (shown / hidden by the clips): road and rail transport of guns, bomb and torpedo loads
MODE_TREES = ('Truck', 'Horse', 'Train', 'Bomb', 'Torpedo', 'transit', 'Holders')
# MH1 sequence name -> TGW eGenericAnimation
SEQUENCES = {'Shoot': 'Shoot', 'Move': 'Move', 'Idle': 'Idle'}
EULER = ('rotateX', 'rotateY', 'rotateZ')


def meshes(nst_path, textures_dir=None):
    """TGW / SWW model -> (mesh dicts for nif_mesh.import_meshes without effects, scene)."""
    s = nst_model.scene(nst_path, textures_dir or os.path.join(os.path.dirname(nst_path), 'textures'))
    def mode_part(m):   # a node name with a word of MODE_TREES (Bomb_Set1, Bomb5, Truck_German), not LightBombers1
        return any(re.fullmatch(k + r'\d*', w, re.I) for p in [m['name']] + m['parent_names'] for w in re.split(r'[_|]', p)
                   for k in MODE_TREES)
    out = [m for m in s['meshes'] if not any(k.lower() in m['name'].lower() for k in SKIP) and not mode_part(m)]
    for m in out:
        # shape and texture names: «German_Infantry1|lambert205SG9» -> plain characters, named after the TGW texture
        # (import_meshes names the embedded texture <mesh name>.tga; the game may key textures by that name)
        m['name'] = re.sub(r'[^A-Za-z0-9_\-]', '_', '%s_%s' % (os.path.splitext(os.path.basename(nst_path))[0], m['texture'])
                           if m['skin'] and m['texture'] else m['name'])
        if m['image'] is None:
            from PIL import Image
            m['image'] = Image.new('RGBA', (8, 8), (130, 130, 130, 255))
    return out, s


def _bounds(points):
    P = np.vstack(points)
    return P.min(0), P.max(0)


def convert(nst_path, template_nif, out_nif, turn=False):
    """Rigid unit: writes out_nif = template_nif with the TGW geometry, centered on the MH1 model (x, z), standing on its
    lowest point and as large as it. turn: half turn about Y (TGW guns aim at -Z, MH1 ones at +Z).
    Returns the import_meshes report."""
    ms, _ = meshes(nst_path)
    if not ms:
        raise ValueError('%s: sin mallas utilizables' % os.path.basename(nst_path))
    for m in ms:    # crews of guns / tanks are skinned: frozen in their bind pose (their vertices already are in model space)
        if m['skin']:
            m['skin'], m['world'] = None, np.eye(4)
    if turn:
        for m in ms:
            m['world'] = np.diag([-1.0, 1, -1, 1]) @ m['world']
    n = N.Nif.load(template_nif)
    sc = M.scene(n)
    tp = [(np.c_[sh['pos'], np.ones(len(sh['pos']))] @ sh['world'].T)[:, :3] for sh in sc['shapes']
          if len(sh['pos']) and not sh['hidden'] and not sh['name'].startswith(M.KEEP_DEFAULT)]
    if tp:
        (a0, a1) = _bounds(tp)
        (b0, b1) = _bounds([(np.c_[m['pos'], np.ones(len(m['pos']))] @ m['world'].T)[:, :3] for m in ms])
        s = (a1 - a0).max() / max((b1 - b0).max(), 1e-9)     # the scale import_meshes(fit) will apply
        d = np.r_[(a0 + a1)[0] / 2 / s - (b0 + b1)[0] / 2, a0[1] / s - b0[1], (a0 + a1)[2] / 2 / s - (b0 + b1)[2] / 2]
        for m in ms:
            m['world'] = np.r_[np.c_[np.eye(3), d], [[0, 0, 0, 1]]] @ m['world']
    rep = M.import_meshes(n, ms, fit=True)
    rep['attachments'] = M.fit_attachments(n)
    rep['alpha'] = add_alpha(n)
    os.makedirs(os.path.dirname(out_nif) or '.', exist_ok=True)
    n.save(out_nif)
    return rep


def add_alpha(n):
    """Rigid shapes whose texture has an alpha channel (e.g. the spinning propeller disc) get the template's
    NiAlphaProperty (a new one if it has none); without it the game draws them opaque. Returns how many."""
    kind = lambda r: n.blocks[r]['_type'] if r >= 0 else None
    alpha = next((i for i, b in enumerate(n.blocks) if b['_type'] == 'NiAlphaProperty'), -1)
    done = 0
    for b in n.blocks:
        if b['_type'] != 'NiTriShape' or b.get('Skin Instance', -1) >= 0 or any(kind(p) == 'NiAlphaProperty' for p in b['Properties']):
            continue
        tp = next((n.blocks[p] for p in b['Properties'] if kind(p) == 'NiTexturingProperty'), None)
        src = tp['Base Texture']['Source'] if tp and tp.get('Has Base Texture') else -1
        pix = n.blocks[src].get('Pixel Data', -1) if src >= 0 else -1
        if pix < 0 or n.blocks[pix].get('Bits Per Pixel') != 32:
            continue
        if alpha < 0:
            alpha = n.add({'_type': 'NiAlphaProperty', **M._empty_net(''), 'Flags': 237, 'Threshold': 0})
        b['Properties'] = b['Properties'] + [alpha]
        b['Num Properties'] = len(b['Properties'])
        done += 1
    return done


def animations(modules, model):
    """{eGenericAnimation: (animation .nst name, clip)} for a TGW / SWW model, from UnitModelTableData.xml."""
    t = open(os.path.join(modules, MAPPINGS), encoding='utf-8', errors='replace').read()
    out = {}
    for m in re.finditer(r'<UnitModelAnimation eGenericAnimation="(\w+)" model="%s" anim="([^"]+)" clip="([^"]+)"' % re.escape(model), t):
        out[m.group(1)] = (m.group(2), m.group(3))
    return out


def _segments(stack):
    """Joint stack -> (head, euler, tail): what goes on «J», «J_Base» and «J_RotateAxis»."""
    k = [i for i, (_, nm, _) in enumerate(stack) if nm in EULER]
    if not k:
        return stack, [], []
    return stack[:k[0]], stack[k[0]:k[-1] + 1], stack[k[-1] + 1:]


def _node(proto, name, mat):
    t, r, s = M.split(mat)
    b = copy.deepcopy(proto)
    b.update({'Name': N.set_string(name), 'Controller': -1, 'Children': [], 'Translation': M.set_vec(t),
              'Rotation': M.set_rot(r), 'Scale': float(s)})
    return b


def build_skeleton(n, sc, root_joint='NewRig'):
    """Replaces the MH1 skeleton and meshes under «<Unit> NonAccum» with the TGW joints. -> {joint: (J, J_Base, deepest) names}"""
    acc = next(i for i, b in enumerate(n.blocks) if b['_type'] == 'NiNode' and M.name(b).endswith('NonAccum'))
    # the MH1 skeleton leaves the tree and its nodes get another name (the skin binds bones by name); the MH1 shape stays
    # for now: import_meshes copies its properties (material, specular, vertex colors) and then removes it
    for b in n.blocks:
        if b['_type'] == 'NiNode' and b is not n.blocks[acc] and not M.name(b).startswith(('SceneNode', 'Infantry')):
            b['Name'] = N.set_string('__mh1_' + M.name(b))
    n.blocks[acc]['Children'] = [c for c in n.blocks[acc]['Children'] if c >= 0 and n.blocks[c]['_type'] != 'NiNode']
    proto = n.blocks[acc]
    kids = {}
    for j, p in sc['parents'].items():
        kids.setdefault(p, []).append(j)
    out = {}

    def add(j, parent_idx):
        head, eul, tail = _segments(sc['stacks'].get(j, []))
        names = [j, j + '_Base'] + ([j + '_RotateAxis'] if tail else [])
        idx = parent_idx
        for nm, seg in zip(names, (head, eul, tail)):
            i = n.add(_node(proto, nm, nst_model.matrix(seg)))
            n.blocks[idx]['Children'].append(i)
            idx = i
        out[j] = (names[0], names[1], names[-1])
        for c in kids.get(j, []):
            add(c, idx)
    add(root_joint, acc)
    return out


def _euler_ok(stack):
    order = [nm for _, nm, _ in _segments(stack)[1]]
    return order == [x for x in ('rotateZ', 'rotateY', 'rotateX') if x in order]


def convert_skinned(nst_path, template_nif, out_nif, modules=TGW_MODULES, template_kf=None, out_kf=None):
    """Skinned unit (TGW infantry): NIF with the TGW skeleton and meshes + .kf with the TGW clips. Returns a report."""
    ms, sc = meshes(nst_path)
    ms = [m for m in ms if m['skin']]
    if not ms:
        raise ValueError('%s: sin mallas con piel' % os.path.basename(nst_path))
    n = N.Nif.load(template_nif)
    joints = build_skeleton(n, sc)
    bad = [j for j in joints if not _euler_ok(sc['stacks'].get(j, []))]
    for m in ms:    # the skin binds to the deepest node of each joint (its full Maya matrix)
        m['skin']['joints'] = [joints[j][2] for j in m['skin']['joints']]
    # one shape and one texture, like MH1's infantry: its skin partitions then always have 4 bones (partitions with fewer
    # bones than weights per vertex crashed MH1 in D3D9)
    one = merge_skinned(ms, os.path.splitext(os.path.basename(nst_path))[0])
    _four_bones(one['skin'], one['tris'])
    # pixel format signature of the template's own textures: the one import_meshes writes (from other .nif) makes the
    # infantry render as a red-yellow gradient in game
    sig = {b['Bits Per Pixel']: b['Old Fast Compare'] for b in n.blocks if b['_type'] == 'NiPixelData'}
    rep = M.import_meshes(n, [one], keep=('__none__',))
    for b in n.blocks:
        if b['_type'] == 'NiTriShapeData':
            b['Consistency Flags'] = 32768     # as MH1's skinned infantry
        if b['_type'] == 'NiPixelData' and b['Bits Per Pixel'] in sig:
            b['Old Fast Compare'] = sig[b['Bits Per Pixel']]
    os.makedirs(os.path.dirname(out_nif) or '.', exist_ok=True)
    n.save(out_nif)
    rep['joints'] = len(joints)
    rep['euler_order_warnings'] = bad
    if out_kf:
        model = os.path.splitext(os.path.basename(nst_path))[0]
        rep['kf'] = build_kf(sc, joints, animations(modules, model), os.path.dirname(nst_path),
                             template_kf or os.path.join(MH1_3D, 'Infantry', 'Infantry.kf'), out_kf)
    return rep


def merge_skinned(ms, name, max_size=1024):
    """Skinned meshes -> one mesh with one texture atlas. Each piece's texture is tiled as many times as its UVs span
    (TGW repeats textures: UVs from -1 to 3), the tiles are packed in shelves and the UVs remapped."""
    from PIL import Image
    pieces = []
    for m in ms:
        uv = m['uv'] if m['uv'] is not None else np.zeros((len(m['pos']), 2))
        u0, v0 = np.floor(uv.min(0) + 1e-4)
        nu, nv = [max(1, int(np.ceil(x - 1e-4)) - int(y)) for x, y in zip(uv.max(0), (u0, v0))]
        nu, nv = min(nu, 4), min(nv, 4)
        img = m['image'].convert('RGBA')
        w, h = img.size
        tiled = Image.new('RGBA', (w * nu, h * nv))
        for a in range(nu):
            for b in range(nv):
                tiled.paste(img, (a * w, b * h))
        pieces.append((m, uv, u0, v0, nu, nv, tiled))
    # shelf packing, tallest first; shrink everything until it fits max_size
    scale = 1.0
    while True:
        order = sorted(range(len(pieces)), key=lambda i: -pieces[i][6].size[1])
        x = y = shelf = 0
        place, W = {}, max_size
        for i in order:
            tw, th = [max(1, int(s * scale)) for s in pieces[i][6].size]
            if x + tw > W:
                x, y, shelf = 0, y + shelf + 2, 0
            place[i] = (x, y, tw, th)
            x, shelf = x + tw + 2, max(shelf, th)
        if y + shelf <= max_size and all(tw <= W for _, _, tw, _ in place.values()):
            break
        scale *= 0.8
    H = 1 << max(2, int(np.ceil(np.log2(max(y + shelf, 4)))))
    atlas = Image.new('RGBA', (max_size, H), (128, 128, 128, 255))
    pos, nor, uvs, tris, Js, Ws, joints, ibm, jw = [], [], [], [], [], [], [], [], []
    off = 0
    for i, (m, uv, u0, v0, nu, nv, tiled) in enumerate(pieces):
        px, py, tw, th = place[i]
        atlas.paste(tiled.resize((tw, th), Image.LANCZOS), (px, py))
        uvs.append(np.c_[(px + (uv[:, 0] - u0) / nu * tw) / max_size, (py + (uv[:, 1] - v0) / nv * th) / H])
        pos.append(m['pos'])
        nor.append(m['nor'] if m['nor'] is not None else np.zeros_like(m['pos']))
        tris.append(m['tris'] + off)
        off += len(m['pos'])
        sk = m['skin']
        gi = []
        for k, j in enumerate(sk['joints']):
            if j not in joints:
                joints.append(j)
                ibm.append(sk['ibm'][k])
                jw.append(sk['joint_world'][k])
            gi.append(joints.index(j))
        Js.append(np.array(gi)[sk['J']])
        Ws.append(sk['W'])
    k = max(a.shape[1] for a in Ws)
    pad = lambda a: np.pad(a, ((0, 0), (0, k - a.shape[1])))
    return {'name': re.sub(r'[^A-Za-z0-9_\-]', '_', name), 'parent_names': [], 'world': np.eye(4), 'pos': np.vstack(pos),
            'nor': np.vstack(nor), 'uv': np.vstack(uvs), 'tris': np.vstack(tris).astype(np.uint32), 'image': atlas,
            'skin': {'joints': joints, 'ibm': ibm, 'joint_world': jw, 'J': np.vstack([pad(a) for a in Js]),
                     'W': np.vstack([pad(a) for a in Ws])}}


def _four_bones(sk, tris):
    """Gamebryo skin partitions hold 4 bones: each vertex keeps its 4 strongest influences, a triangle touching more than
    4 bones keeps its 4 strongest (weights renormalized), and bones left without vertices are dropped (they crash MH1)."""
    o = np.argsort(-sk['W'], axis=1)[:, :4]
    J, W = np.take_along_axis(sk['J'], o, 1).copy(), np.take_along_axis(sk['W'], o, 1).copy()
    W /= np.maximum(W.sum(1, keepdims=True), 1e-9)
    _four_bones_tris(J, W, tris)
    used = sorted({int(j) for j, w in zip(J.ravel(), W.ravel()) if w > 0})
    remap = {b: i for i, b in enumerate(used)}
    sk['J'] = np.vectorize(lambda b: remap.get(int(b), 0))(J)
    sk['W'] = W
    for k in ('joints', 'ibm', 'joint_world'):
        sk[k] = [sk[k][b] for b in used]


def _four_bones_tris(J, W, tris):
    for t in tris:
        tot = {}
        for v in t:
            for k in range(J.shape[1]):
                if W[v, k] > 0:
                    tot[J[v, k]] = tot.get(J[v, k], 0) + W[v, k]
        if len(tot) <= 4:
            continue
        top = sorted(tot, key=tot.get, reverse=True)[:4]
        for v in t:
            keep = np.isin(J[v], top) & (W[v] > 0)
            if not keep.any():      # none of its bones survive: the triangle's strongest takes it
                J[v, 0], W[v] = top[0], [1, 0, 0, 0]
                continue
            W[v] = np.where(keep, W[v], 0)
            W[v] /= W[v].sum()


def _clip_tracks(clip):
    """TGW clip -> ({(joint, element[, axis]): [(t, values...)]}, start, end). All clips of a file share one timeline;
    a clip is the range [start, end] of it (start == end: a still pose, as the Idle ones)."""
    t0, t1 = clip['start'], clip['end']
    tr = {}
    for c in clip['channels']:
        if c['element'] is None:
            continue
        # key = time, value(s), and for Bezier samplers the in / out tangents (dropped: linear between keys)
        v = c['values'].reshape(c['nkeys'], -1)[:, :1 + c['dim']].astype(float)
        ts = np.unique(np.r_[t0, v[(v[:, 0] > t0) & (v[:, 0] < t1), 0], t1])
        v = np.column_stack([ts] + [np.interp(ts, v[:, 0], v[:, 1 + d]) for d in range(c['dim'])])
        if c['element'] == 'translate' and c['component'] in (2, 3, 4):
            tr[(c['node'], 'translate', c['component'] - 2)] = v
        else:
            tr[(c['node'], c['element'])] = v
    return tr, float(t0), float(t1)


def build_kf(sc, joints, anims, models_dir, template_kf, out_kf):
    """Old-style .kf (v10.1, like MH1's Infantry.kf) with one sequence per MH1 name (Shoot, Move, Idle)."""
    k = N.Nif.load(template_kf)
    seqs = {N.string(b['Name']): i for i, b in enumerate(k.blocks) if b['_type'] == 'NiControllerSequence'}
    clips_cache = {}
    notes = []
    for seq_name, gen in SEQUENCES.items():
        if seq_name not in seqs or gen not in anims:
            notes.append('%s: sin clip' % seq_name)
            continue
        afile, cname = anims[gen]
        if afile not in clips_cache:
            clips_cache[afile] = {c['name']: c for c in nst_model.Nst(os.path.join(models_dir, afile + '.nst')).clips()}
        clip = clips_cache[afile].get(cname)
        if clip is None:
            notes.append('%s: falta el clip %s en %s' % (seq_name, cname, afile))
            continue
        tr, t0, t1 = _clip_tracks(clip)
        dur = max(t1 - t0, 1e-3)
        sb = k.blocks[seqs[seq_name]]
        proto_c = k.blocks[sb['Controlled Blocks'][0]['Controller']]
        blocks = [cb for cb in sb['Controlled Blocks'] if N.string(cb['Target Name']).startswith(('Infantry', ))]   # accum root: keep
        for j, (jn, jb, _) in joints.items():
            stack = sc['stacks'].get(j, [])
            # J: translation keys (TGW 'translate' channel, else the rest value)
            head = _segments(stack)[0]
            rest_t = M.split(nst_model.matrix(head))[0]
            tv = tr.get((j, 'translate'))
            axes = {a: tr[(j, 'translate', a)] for a in range(3) if (j, 'translate', a) in tr}
            if tv is None and axes:     # separate X / Y / Z curves: merged on the union of their key times
                ts = np.unique(np.concatenate([v[:, 0] for v in axes.values()]))
                tv = np.column_stack([ts] + [np.interp(ts, axes[a][:, 0], axes[a][:, 1]) if a in axes else np.full(len(ts), rest_t[a])
                                             for a in range(3)])
            keys = [(float(r[0]) - t0, r[1:4]) for r in tv] if tv is not None else [(0.0, rest_t), (dur, rest_t)]
            data = {'_type': 'NiKeyframeData', 'Num Rotation Keys': 0, 'Quaternion Keys': [],
                    'Translations': {'Num Keys': len(keys), 'Interpolation': 1,
                                     'Keys': [{'Time': t, 'Value': M.set_vec(v)} for t, v in keys]},
                    'Scales': {'Num Keys': 0, 'Keys': []}}
            blocks.append(_controlled(k, proto_c, jn, data, dur))
            # J_Base: XYZ Euler keys (radians) from rotateX / rotateY / rotateZ
            rest = {nm: v[3] for _, nm, v in _segments(stack)[1]}
            xyz = []
            for ax in EULER:
                v = tr.get((j, ax))
                ks = [(float(r[0]) - t0, float(np.radians(r[1]))) for r in v] if v is not None \
                    else [(0.0, float(np.radians(rest.get(ax, 0.0)))), (dur, float(np.radians(rest.get(ax, 0.0))))]
                xyz.append({'Num Keys': len(ks), 'Interpolation': 1, 'Keys': [{'Time': t, 'Value': a} for t, a in ks]})
            data = {'_type': 'NiKeyframeData', 'Num Rotation Keys': 1, 'Rotation Type': 4, 'Order': 0.0, 'XYZ Rotations': xyz,
                    'Translations': {'Num Keys': 0, 'Keys': []}, 'Scales': {'Num Keys': 0, 'Keys': []}}
            blocks.append(_controlled(k, proto_c, jb, data, dur))
        sb['Controlled Blocks'] = blocks
        sb['Num Controlled Blocks'] = len(blocks)
        if sb.get('Text Keys', -1) >= 0:
            tk = k.blocks[sb['Text Keys']]
            for key in tk['Text Keys']:
                if N.string(key['Value']) == 'end':
                    key['Time'] = dur
        notes.append('%s <- %s/%s (%.2f s, %d canales)' % (seq_name, afile, cname, dur, len(tr)))
    k.compact()
    os.makedirs(os.path.dirname(out_kf) or '.', exist_ok=True)
    k.save(out_kf)
    N.Nif.load(out_kf)     # reads back
    return notes


def _controlled(k, proto_c, target, data, dur):
    c = dict(proto_c)
    c.update({'Next Controller': -1, 'Start Time': 0.0, 'Stop Time': dur, 'Target': -1, 'Data': k.add(data)})
    return {'Target Name': N.set_string(target), 'Controller': k.add(c)}


# ------------------------------------------------------------------ install in a converted scenario
GAME_SYS = os.path.dirname(os.path.dirname(os.path.dirname(MH1_3D)))      # .../Modern Europe/system
# prefix of the MH1 sprite name -> TGW / SWW country set (eCountrySet of UnitModelTableData.xml)
COUNTRY_SETS = {'German': 'German', 'UK': 'British', 'French': 'French', 'USA': 'American', 'US': 'American', 'USSR': 'Russian',
                'Italian': 'Italian', 'Italy': 'Italian', 'Japanese': 'Japanese', 'Japan': 'Japanese', 'Turkey': 'Turkish',
                'Polish': 'Polish', 'Romanian': 'Romanian', 'Romania': 'Romanian', 'Finnish': 'Finnish', 'Anzac': 'Anzac',
                'India': 'Indian', 'South Asian': 'Indian', 'African': 'Senegalese', 'North African': 'Moroccan', 'Com China': 'Chinese',
                'Nat China': 'Chinese', 'Nat Spain': 'Spanish', 'Rep Spain': 'Spanish', 'Czech': 'Czech', 'Dutch': 'Dutch',
                'Generic1': 'Serbian', 'Generic2': 'Belgian', 'Generic3': 'Greek', 'Generic4': 'Bulgarian', 'Generic': 'British'}
# kind at the end of the MH1 sprite name -> TGW / SWW unit templates (sd.X; the first one the game has); infantry is skinned
# (own .kf), the rest rigid
SPRITE_KINDS = [('Idle Infantry', ('Infantry1',)), ('Marching Infantry', ('Infantry1',)), ('Infantry', ('Infantry1',)),
                ('Early Tanks', ('Tanks1', 'EarlyTanks')), ('Light Tanks', ('Tanks1', 'LightTanks1')),
                ('Heavy Tanks', ('Tanks2', 'HeavyTanks1')), ('Advanced Tanks', ('Tanks3', 'MediumTanks2')),
                ('Light Artillery', ('FieldArtillery', 'LightHowitzers1')), ('Field Artillery', ('FieldArtillery', 'FieldArtillery1')),
                ('Heavy Artillery', ('HeavySiegeGuns', 'HeavyArtillery1')),
                ('Basic Fighters', ('Fighters1',)), ('Improved Fighters', ('Fighters3',)), ('Advanced Fighters', ('Fighters5',)),
                ('Light Bombers', ('LightBombers1',)), ('Medium Bombers', ('Bombers1', 'MediumBombers1')),
                ('Heavy Bombers', ('HeavyBombers1',)), ('Strategic Bombers', ('StrategicBombers1', 'HeavyBombers1')),
                ('Basic Battleship', ('PreDreadnoughtBattleship',)), ('Fast Battleship', ('FastBattleship', 'Dreadnought')),
                ('Advanced Battleship', ('StandardBattleship',)), ('Battle Cruiser', ('Battlecruiser', 'Battlecruiser2')),
                ('Large Cruiser', ('LargeCruiser', 'HeavyCruiser')), ('Heavy Cruiser', ('ArmoredCruiser', 'HeavyCruiser1')),
                ('Escort Destroyer', ('TorpedoBoatDestroyer', 'EarlyDestroyer')), ('Corvette Destroyer', ('EscortDestroyer', 'Corvette')),
                ('Destroyer', ('Destroyer', 'Destroyer1')), ('Early Carrier', ('EarlyCarrier',)),
                ('Basic Submarine Submerged', ('CoastalSubmarine', 'EarlySubmarine')), ('Transport', ('Troopship',)),
                ('Escort Group', ('TorpedoBoatDestroyer', 'EarlyDestroyer'))]
SKINNED = ('Infantry1',)
INFANTRY_TEMPLATE = os.path.join(MH1_3D, 'Infantry', 'German-Infantry.nif')
SPRITE_FILES = ('SpriteLibLandUnits.xml', 'SpriteLibAirUnits.xml', 'SpriteLibSeaUnits.xml')
_SPRITE = r'<object type="Sprite" name="objSprites">\s*<property name="strName" value="%s"/>\s*<property name="fileName" value="([^"]+)"/>'


_MAPPINGS = {}


def _mappings(modules):
    if modules not in _MAPPINGS:
        _MAPPINGS[modules] = open(os.path.join(modules, MAPPINGS), encoding='utf-8', errors='replace').read()
    return _MAPPINGS[modules]


def model_for(modules, tmpl, cset):
    """TGW / SWW model for unit template sd.<tmpl> of a country set (the Generic one if the set has none), or None."""
    t = _mappings(modules)
    for s in (cset, 'Generic'):
        m = re.search(r'tmplUnit="sd\.%s" eCountrySet="%s" base="([^"]+)"' % (re.escape(tmpl), re.escape(s)), t)
        if m and os.path.isfile(os.path.join(modules, MODELS, m.group(1) + '.nst')):
            return m.group(1)
    return None


def plan(modules=TGW_MODULES, sprite_dir=None):
    """[(MH1 sprite, its .nif path relative to system/, TGW model, skinned)] for every MH1 unit sprite with a TGW model."""
    sprite_dir = sprite_dir or os.path.join(GAME_SYS, 'DisplayLibraries', 'SpriteLibraries')
    out = []
    for f in SPRITE_FILES:
        t = open(os.path.join(sprite_dir, f), encoding='utf-8', errors='replace').read()
        for m in re.finditer(_SPRITE % '([^"]+)', t):
            name, fn = m.group(1), m.group(2)
            kind = None if name.endswith('Wake') else next(((k, tm) for k, tm in SPRITE_KINDS if name.endswith(' ' + k)), None)
            prefix = kind and name[:-len(kind[0]) - 1]
            if not kind or prefix not in COUNTRY_SETS or '/system/' not in fn:     # e.g. «German Mounted Infantry»: not this kind
                continue
            model = next((m for m in (model_for(modules, tm, COUNTRY_SETS[prefix]) for tm in kind[1]) if m), None)
            if model:
                out.append((name, fn.replace('\\', '/').split('/system/', 1)[1], model, kind[1][0] in SKINNED))
    return out


def install(scen_dir, modules=TGW_MODULES, progress=None):
    """Gives a converted scenario the TGW / SWW unit models: writes ui/art/3D/TGW/<model>.nif (+ .kf for infantry) inside
    the scenario and its own DisplayLibraries (copy of the game's if it has none) with the matched sprites pointing there.
    Only touches scen_dir. Returns notes."""
    import shutil
    tick = progress or (lambda pct, msg: None)
    dl = os.path.join(scen_dir, 'DisplayLibraries')
    notes = []
    notes += own_display_libraries(scen_dir)
    out3d = os.path.join(scen_dir, 'ui', 'art', '3D', 'TGW')
    rows = plan(modules)    # MH1 templates from the game's own libraries (the scenario's may already point to TGW)
    done = {}
    for k, (sprite, rel, model, skinned) in enumerate(rows):
        tick(5 + 90 * k // max(len(rows), 1), 'Modelo %s' % model)
        if model not in done:
            nst = os.path.join(modules, MODELS, model + '.nst')
            nif_out = os.path.join(out3d, model + '.nif')
            try:
                if skinned:     # the Idle / Marching infantry .nif of MH1 are static or partial: always the full one
                    convert_skinned(nst, INFANTRY_TEMPLATE, nif_out, modules, out_kf=os.path.join(out3d, model + '.kf'))
                else:
                    convert(nst, os.path.join(GAME_SYS, rel), nif_out, turn='Artillery' in sprite)
                done[model] = True
            except Exception as e:     # one bad model must not stop the rest
                done[model] = False
                notes.append('%s: no convertido (%r)' % (model, e))
        if done[model]:
            _point_sprite(dl, sprite, model, skinned)
    notes.append('%d sprites con modelo TGW (%d modelos)' % (sum(done[m] for _, _, m, _ in rows), sum(done.values())))
    return notes


def own_display_libraries(scen_dir, game_sys=None):
    """The scenario uses its own sprite library and sprite map, laid out like the scenarios that ship models (Deadlock,
    TMW Reloaded): DisplayLibraries/SpriteLibraries.xml (= game SpriteLibraries/World.xml), SpriteMaps.xml
    (= SpriteMaps/World.xml) and the files both include, and scenario.xml with empty strSpriteLibName / strSpriteMapName.
    The game's two World.xml must not land on the same name (it then keeps the game's library).
    game_sys: «Modern Europe/system» of the game to copy from (default MH1; the model editor passes the current game's)."""
    import shutil
    dl = os.path.join(scen_dir, 'DisplayLibraries')
    src = os.path.join(game_sys or GAME_SYS, 'DisplayLibraries')
    notes = []
    os.makedirs(dl, exist_ok=True)
    for sub, index in (('SpriteLibraries', 'SpriteLibraries.xml'), ('SpriteMaps', 'SpriteMaps.xml')):
        if os.path.isfile(os.path.join(dl, index)):
            continue
        for f in os.listdir(os.path.join(src, sub)):
            dst = os.path.join(dl, index if f == 'World.xml' else f)
            if f.lower().endswith('.xml') and not os.path.isfile(dst):
                shutil.copy2(os.path.join(src, sub, f), dst)
        notes.append('%s del juego copiada al escenario' % index)
    sp = os.path.join(scen_dir, 'scenario.xml')
    if os.path.isfile(sp):
        # bytes (no re-encoding) and temp file + replace: a failed write (full disk) must not truncate scenario.xml
        t = open(sp, 'rb').read()
        t2 = re.sub(rb'(<property name="str(?:SpriteLib|SpriteMap)Name" value=")[^"]*(")', rb'\1\2', t)
        if t2 != t:
            with open(sp + '.tmp', 'wb') as f:
                f.write(t2)
            os.replace(sp + '.tmp', sp)
            notes.append('scenario.xml: usa su propia biblioteca de sprites')
    return notes


def _point_sprite(dl, sprite, model, skinned):
    """Sprite «sprite» of the scenario's SpriteLib*.xml -> ui/art/3D/TGW/<model>.nif (and its .kf for infantry)."""
    base = '/../Modern Europe/system/ui/art/3D/TGW/' + model
    for f in SPRITE_FILES:
        p = os.path.join(dl, f)
        t = open(p, encoding='utf-8', errors='replace').read()
        m = re.search(_SPRITE % re.escape(sprite), t)
        if not m:
            continue
        end = t.find('\n\t</object>', m.end())
        body = t[m.end():end]
        if skinned:     # the sprite's animations (none for Idle, «March» for Marching) -> the three sequences of the TGW .kf
            body = re.sub(r'\s*<object type="AnimationData".*?</object>', '', body, flags=re.S) + ''.join(
                '\n\t\t<object type="AnimationData" name="objAnimations">\n\t\t\t<property name="strName" value="%s"/>\n'
                '\t\t\t<property name="fileName" value="%s.kf"/>\n\t\t\t<property name="strSequenceName" value="%s"/>\n\t\t</object>'
                % (a, base, s) for a, s in (('Attack', 'Shoot'), ('Move', 'Move'), ('Idle', 'Idle')))
        t = t[:m.start(1)] + base + '.nif' + t[m.end(1):m.end()] + body + t[end:]
        open(p, 'w', encoding='utf-8').write(t)
        return
