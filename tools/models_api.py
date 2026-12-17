"""API of the 3D model viewer/editor (/modelos page).

Writing to the scenario only on an explicit user action («Guardar en el escenario»): the new .nif goes to
scenarios/<Esc>/ui/art/3D/Custom/<Sprite>.nif (plus its .kf) and the Sprite in the scenario's SpriteLib is pointed to
«/../Modern Europe/system/ui/art/3D/Custom/<Sprite>.nif» (the game looks for that path first in the scenario); the same
button saves that SpriteLib. A scenario without its own SpriteLib*.xml first gets a copy of the game's DisplayLibraries
(_own_sprite_libraries). If the .nif already existed, it is backed up first.
"""
import base64
import io
import os
import re
import shutil
import time
import zipfile

import models3d
import nif as N
import nif_mesh as M
import scenario_core as sc
import sprite_scale
from scenario_core import prop

_CACHE = {}


def _allowed(path):
    p = os.path.normcase(os.path.abspath(path))
    # data folder: MH_ROOT (in MHEditor.exe, __file__/.. is the program folder, not the data one: .nif files were rejected)
    data = os.environ.get('MH_ROOT') or os.path.join(os.path.dirname(os.path.abspath(__file__)), '..')
    roots = [os.path.normcase(os.path.abspath(sc.GAME)), os.path.normcase(os.path.abspath(sc.SCEN_ROOT)),
             os.path.normcase(os.path.abspath(data))]
    if not any(p.startswith(r + os.sep) for r in roots) or not p.endswith('.nif'):
        raise ValueError('ruta no permitida: %s' % path)
    if not os.path.isfile(path):
        raise ValueError('no existe el .nif: %s' % os.path.normpath(path))
    return os.path.abspath(path)


def load(path):
    path = _allowed(path)
    st = os.stat(path)
    key = (path, st.st_mtime, st.st_size)
    if key not in _CACHE:
        if len(_CACHE) > 8:
            _CACHE.clear()
        _CACHE[key] = N.Nif.load(path)
    return _CACHE[key]


def models(scen):
    """Scenario unit sprites with their .nif and origin."""
    r = sprite_scale.sprites(scen)
    rows = [x for x in r['sprites'] if x['file'] != 'World.xml']
    own = {x['name'] for x in rows if x['where'] == 'scenario'}
    # a scenario Sprite whose own .nif was deleted: the game's model of the same Sprite as template to import again
    game = {x['name']: x['nif'] for x in rows if x['where'] == 'game' and x['model'] != 'missing'}
    rows = [x for x in rows if x['where'] == 'scenario' or x['name'] not in own]   # the scenario's SpriteLib takes precedence
    return {'models': [dict({k: x[k] for k in ('id', 'name', 'kind', 'where', 'model', 'model_label', 'own_tex', 'nif')},
                            fallback=game.get(x['name']) if x['model'] == 'missing' else None) for x in rows]}


def kf_for(path):
    """.kf next to the .nif; if the .nif is the scenario's and it does not ship one, the game's at the same path."""
    kf = os.path.splitext(path)[0] + '.kf'
    if os.path.exists(kf):
        return kf
    root = os.path.normcase(os.path.abspath(sc.SCEN_ROOT)) + os.sep
    if os.path.normcase(os.path.abspath(kf)).startswith(root):     # (relpath raised ValueError for a .nif on another drive)
        rel = os.path.abspath(kf)[len(root):]
        g = os.path.join(sc.GAME, 'Modern Europe', 'system', rel.split(os.sep, 1)[1])
        if os.path.exists(g):
            return g
    return None


def info(path):
    n = load(path)
    s = M.scene(n, os.path.dirname(path))
    kf = kf_for(path)
    return {'path': path, 'version': '%d.%d.%d.%d' % tuple(n.ver >> k & 255 for k in (24, 16, 8, 0)), 'blocks': len(n.blocks),
            'nodes': [{k: v for k, v in x.items() if k in ('id', 'name', 'parent', 'hidden')} for x in s['nodes']],
            'shapes': [{'id': x['id'], 'name': x['name'], 'parent': x['parent'], 'verts': len(x['pos']), 'tris': len(x['tris']), 'tex': x['tex'],
                        'hidden': x['hidden'], 'skinned': bool(x['skin'])} for x in s['shapes']],
            'textures': M.textures_list(n, os.path.dirname(path)), 'kf': bool(kf),
            'bones': sorted({n.blocks[b].get('Name') and M.name(n.blocks[b]) for x in s['shapes'] if x['skin'] for b in x['skin']['bones']})}


def glb(path):
    return M.export_glb(load(path), os.path.dirname(path))


def tex_png(path, block, fmt='png'):
    n = load(path)
    img, _ = M.texture_image(n, int(block), os.path.dirname(path))
    if img is None:
        raise ValueError('textura no disponible')
    b = io.BytesIO()
    img.save(b, 'TGA' if fmt == 'tga' else 'PNG')
    return b.getvalue()


def obj_zip(path):
    base = os.path.splitext(os.path.basename(path))[0]
    files = M.export_obj(load(path), os.path.dirname(path), base)
    b = io.BytesIO()
    with zipfile.ZipFile(b, 'w', zipfile.ZIP_DEFLATED) as z:
        for k, v in files.items():
            z.writestr(k, v)
    return b.getvalue()


def _img(b64):
    from PIL import Image
    return Image.open(io.BytesIO(base64.b64decode(b64.split(',', 1)[-1]))).convert('RGBA')


def _safe(name):
    """ASCII file stem (the ANSI game and the NIF's latin-1 strings), accents dropped, at most 64 characters (MAX_PATH)."""
    import unicodedata
    name = ''.join(c for c in unicodedata.normalize('NFKD', name) if not unicodedata.combining(c))
    return re.sub(r'[^\w\- ]+', '_', name, flags=re.A).strip()[:64].strip() or 'modelo'


def _custom_stem(s, el):
    """Free Custom/<stem>.nif for el: another Sprite's model (same name ignoring case, or the same texture prefix
    <stem with _ for spaces>_N.tga) is never overwritten; a numeric suffix is added instead."""
    key = lambda x: x.replace(' ', '_').lower()
    taken = set()
    for e in s.all('Sprite', lambda f: f.startswith('SpriteLib') and f != 'SpriteLibraries.xml'):
        f = (prop(e, 'fileName') or '').replace('\\', '/')
        if e is not el and '/ui/art/3d/custom/' in f.lower():
            taken.add(key(os.path.splitext(f.rsplit('/', 1)[-1])[0]))
    base = nm = _safe(prop(el, 'strName') or '')
    k = 1
    while key(nm) in taken:
        k += 1
        nm = '%s_%d' % (base, k)
    return nm


def _write_to_scenario(s, sprite_id, n, src_path):
    """Saves n as Custom/<Sprite>.nif in the scenario (with .kf) and points the Sprite there (in memory; _write_and_link saves it)."""
    st = sc.STORE
    el = st.get(int(sprite_id))
    if el.get('type') != 'Sprite':
        raise ValueError('no es un Sprite')
    notes = []
    if not _in_scenario(s, st.doc_of.get(el)):
        notes += _own_sprite_libraries(s)
        game_el = el
        el = next((e for e in s.all('Sprite', lambda f: f.startswith('SpriteLib') and f != 'SpriteLibraries.xml')
                   if prop(e, 'strName') == prop(el, 'strName')), None)
        if el is None:      # own SpriteLib without this Sprite (e.g. MH1-made DisplayLibraries in Gold): the game's is added to it
            el = _add_game_sprite(s, game_el)
            notes.append('Sprite «%s» del juego añadido a %s' % (prop(el, 'strName'), os.path.basename(st.doc_of[el])))
    nm = _custom_stem(s, el)
    rel = 'ui/art/3D/Custom/%s.nif' % nm
    dst = os.path.join(s.dir, *rel.split('/'))
    os.makedirs(os.path.dirname(dst), exist_ok=True)
    stamp = time.strftime('%Y%m%d-%H%M%S')
    prefix = nm.replace(' ', '_')
    import glob
    for p in [dst, os.path.splitext(dst)[0] + '.kf'] + glob.glob(os.path.join(glob.escape(os.path.dirname(dst)), glob.escape(prefix) + '_*.tga')):
        if os.path.exists(p):
            bk = os.path.join(sc.BACKUP_ROOT, 'modelos', stamp, os.path.relpath(p, sc.SCEN_ROOT))
            os.makedirs(os.path.dirname(bk), exist_ok=True)
            shutil.copy2(p, bk)
            notes.append('respaldo: %s' % bk)
    notes += _bring_textures(n, os.path.dirname(os.path.abspath(src_path)), os.path.dirname(dst), prefix)
    n.compact()     # drops the NiPixelData of the textures now written as files
    data = n.to_bytes()
    N.Nif.parse(data)       # check: read back
    with open(dst, 'wb') as f:
        f.write(data)
    notes.append('escrito %s' % os.path.relpath(dst, sc.SCEN_ROOT))
    # .kf (Attack/Move/Idle animations) copied alongside and AnimationData pointing to it
    src_kf = kf_for(src_path) or ''
    new_ref = '/../Modern Europe/system/' + rel
    if os.path.exists(src_kf) and os.path.normcase(src_kf) != os.path.normcase(os.path.splitext(dst)[0] + '.kf'):
        shutil.copy2(src_kf, os.path.splitext(dst)[0] + '.kf')
        notes.append('copiado %s.kf' % nm)
    st.set_prop(el, 'fileName', new_ref)
    # only to a .kf that exists: infantry share «Infantry.kf» (no <model>.kf next to the .nif), and the link stays on it
    has_kf = os.path.exists(os.path.splitext(dst)[0] + '.kf')
    game_anims = None
    for a in el.iter('object'):
        if a.get('type') == 'AnimationData' and prop(a, 'fileName'):
            if has_kf:
                st.set_prop(a, 'fileName', new_ref[:-4] + '.kf')
            elif not _ref_exists(s, prop(a, 'fileName')):    # 4.0 pointed infantry to a Custom .kf never written: the game's again
                if game_anims is None:
                    game_anims = _game_animations(os.path.basename(st.doc_of.get(el, '')), prop(el, 'strName'))
                if game_anims.get(prop(a, 'strName')):
                    st.set_prop(a, 'fileName', game_anims[prop(a, 'strName')])
                    notes.append('animación %s -> %s' % (prop(a, 'strName'), game_anims[prop(a, 'strName')]))
    notes.append('Sprite «%s» -> %s' % (prop(el, 'strName'), new_ref))
    return notes, sc.STORE.eid(el)


def _bring_textures(n, src_dir, dst_dir, prefix):
    """Textures as the working mods ship them (models edited in NifSkope): a .tga/.dds file next to the .nif, referenced by
    its bare name (a full path left the model pink in game: MH forum, 2011).
    - New textures (import, «Importar textura»; marked '_new' by nif_mesh) -> <prefix>_<n>.tga in Custom/.
    - External ones of the template -> copied from its folder; .png/.jpg converted to .tga (game and mods only use .tga/.dds/.bmp).
      A different file of the same name already in Custom/ (another unit's) is not overwritten: it gets its own name."""
    import filecmp
    notes = []
    srcs = [i for i, b in enumerate(n.blocks) if b['_type'] == 'NiSourceTexture']
    used = {os.path.basename(N.string(n.blocks[i].get('File Name', '')).replace('\\', '/')).lower()
            for i in srcs if n.blocks[i].get('Use External') == 1 and not n.blocks[i].get('_new')}

    def free(stem):
        k = 0
        while ('%s_%d.tga' % (stem, k)).lower() in used:
            k += 1
        used.add(('%s_%d.tga' % (stem, k)).lower())
        return '%s_%d.tga' % (stem, k)
    for i in srcs:
        b = n.blocks[i]
        if b.pop('_new', False):
            img, _ = M.texture_image(n, i)
            fn = free(prefix)
            _save_tga(img, os.path.join(dst_dir, fn))
            M.set_texture(n, i, None, embed=False, file_name=fn)
            notes.append('textura %s' % fn)
            continue
        if b.get('Use External') != 1:
            continue
        name = N.string(b.get('File Name', ''))
        f = M.texture_path(name, src_dir)
        if not f:       # e.g. «*-decal.tga»: the game puts the country's insignia
            if name != os.path.basename(name.replace('\\', '/')):
                b['File Name'] = N.set_string(os.path.basename(name.replace('\\', '/')))
            continue
        base = os.path.basename(f)
        convert = os.path.splitext(base)[1].lower() not in ('.tga', '.dds', '.bmp')
        if convert:
            base = os.path.splitext(base)[0] + '.tga'
        t = os.path.join(dst_dir, base)
        if os.path.exists(t) and os.path.normcase(os.path.abspath(t)) != os.path.normcase(os.path.abspath(f)) \
                and (convert or not filecmp.cmp(f, t, shallow=False)):
            base = free(prefix)
            t = os.path.join(dst_dir, base)
        if os.path.normcase(os.path.abspath(t)) != os.path.normcase(os.path.abspath(f)):
            if convert:
                _save_tga(M.texture_image(n, i, src_dir)[0], t)
            elif not os.path.exists(t):
                shutil.copy2(f, t)
            notes.append('textura %s' % base)
        if name != base:
            b['File Name'] = N.set_string(base)
    return notes


def _save_tga(img, path):
    """Uncompressed TGA, 24-bit or 32-bit if it has transparency, power-of-two sides (as the game's textures)."""
    img = M._pow2(img.convert('RGBA'))
    (img if img.getextrema()[3][0] < 255 else img.convert('RGB')).save(path, 'TGA')


def _ref_exists(s, ref):
    """A «/../Modern Europe/system/...» file of a Sprite: in the scenario (it goes first) or in the game."""
    rel = ref.replace('\\', '/').split('/system/', 1)[-1]
    return any(os.path.exists(os.path.join(d, *rel.split('/'))) for d in (s.dir, os.path.join(sc.GAME, 'Modern Europe', 'system')))


def _game_animations(lib_file, sprite):
    """{animation name: .kf} of the Sprite of the same name in the game's SpriteLib file."""
    p = os.path.join(sprite_scale.game_dir(), lib_file)
    if not os.path.exists(p):
        return {}
    for e in sc.STORE.open(p).getroot().iter('object'):
        if e.get('type') == 'Sprite' and prop(e, 'strName') == sprite:
            return {prop(a, 'strName'): prop(a, 'fileName') for a in e.iter('object') if a.get('type') == 'AnimationData'}
    return {}


def _add_game_sprite(s, game_el):
    """Copy of the game's Sprite in the scenario's SpriteLib file of the same name (or its first SpriteLib*.xml)."""
    import copy
    st = sc.STORE
    libs = [p for p in s.paths if _in_scenario(s, p) and os.path.basename(p).startswith('SpriteLib')
            and os.path.basename(p) != 'SpriteLibraries.xml' and p in st.docs]
    if not libs:
        raise ValueError('el escenario no tiene DisplayLibraries/SpriteLib*.xml')
    want = os.path.basename(st.doc_of.get(game_el, '')).lower()
    path = next((p for p in libs if os.path.basename(p).lower() == want), libs[0])
    el = copy.deepcopy(game_el)
    st.attach(el, st.docs[path].getroot(), path=path)
    return el


def _in_scenario(s, path_xml):
    return bool(path_xml) and os.path.normcase(os.path.abspath(path_xml)).startswith(os.path.normcase(os.path.abspath(s.dir)) + os.sep)


def _own_sprite_libraries(s):
    """Scenario without its own SpriteLib*.xml: copies the current game's sprite libraries and sprite maps into its
    DisplayLibraries (as converted scenarios do, tgw_units.own_display_libraries) and opens them in the editor."""
    import tgw_units
    st = sc.STORE
    sx = os.path.abspath(s.path('scenario.xml'))
    was_dirty = sx in st.dirty
    if os.path.isfile(sx) and re.search(r'name="str(?:SpriteLib|SpriteMap)Name" value="[^"]',
                                        open(sx, encoding='utf-8', errors='replace').read()):
        st.backup(sx, time.strftime('%Y%m%d-%H%M%S'))     # own_display_libraries rewrites it on disk, outside Store.save
    notes = tgw_units.own_display_libraries(s.dir, os.path.join(sc.GAME, 'Modern Europe', 'system'))
    # the same change in memory, so a later «Guardar» of scenario.xml does not undo it
    if sx in st.docs:
        for e in st.docs[sx].getroot().iter('object'):
            for k in ('strSpriteLibName', 'strSpriteMapName'):
                if prop(e, k):
                    st.set_prop(e, k, '')
        if not was_dirty:
            st.dirty.discard(sx)     # memory = disk again
    dl = os.path.join(s.dir, 'DisplayLibraries')
    for f in sorted(os.listdir(dl)):
        p = os.path.abspath(os.path.join(dl, f))
        if f.endswith('.xml') and p not in s.paths:
            s.paths.append(p)
            st.open(p)
    return notes


def _write_and_link(s, sprite_id, n, path):
    """Explicit «Guardar en el escenario y vincular»: writes the .nif and also saves the SpriteLib link (it used to stay unsaved)."""
    notes, sid = _write_to_scenario(s, sprite_id, n, path)
    # only the SpriteLib of this Sprite: other pending SpriteLib edits (3D scale) wait for their own «Guardar»
    lib = sc.STORE.doc_of[sc.STORE.get(sid)]
    r = sc.STORE.save([lib])
    return notes + ['guardado: %s' % ', '.join(os.path.basename(x) for x in r['written'])] * bool(r['written']), sid


def set_texture(s, p):
    """p: {path, block, png, sprite_id?, embed?}. Without sprite_id it only returns the preview .glb."""
    path = _allowed(p['path'])
    n = N.Nif.load(path)
    img = _img(p['png'])
    notes = _check_size(img, M.texture_image(n, int(p['block']), os.path.dirname(path))[0])
    M.set_texture(n, int(p['block']), img, embed=p.get('embed', True))
    n.compact()
    if not p.get('sprite_id'):
        return {'glb': base64.b64encode(M.export_glb(n, os.path.dirname(path))).decode(), 'notes': notes}
    saved, sid = _write_and_link(s, p['sprite_id'], n, path)
    return {'notes': notes + saved, 'sprite_id': sid}


def _check_size(img, old):
    """The new texture must keep the original's proportions (the model's UVs map onto it); another size is scaled."""
    if old is None or img.size == old.size:
        return []
    (w, h), (ow, oh) = img.size, old.size
    if w * oh != h * ow:
        raise ValueError('La textura nueva mide %d×%d y la original %d×%d: no encaja en el modelo. '
                         'Usa el mismo tamaño (o la misma proporción).' % (w, h, ow, oh))
    return ['La textura nueva mide %d×%d (la original %d×%d): se guarda a %d×%d.' % ((w, h, ow, oh) + M._pow2(img).size)]


def find_blender():
    """blender.exe: MH_BLENDER variable, PATH, or the usual install folders (installer and Steam)."""
    import glob
    cands = [os.environ.get('MH_BLENDER'), shutil.which('blender')]
    for pat in (os.path.join(r'C:\Program Files', 'Blender Foundation', '*', 'blender.exe'),
                os.path.join(r'C:\Program Files (x86)', 'Steam', 'steamapps', 'common', 'Blender', 'blender.exe'),
                os.path.join(os.environ.get('LOCALAPPDATA', ''), 'Programs', 'Blender Foundation', '*', 'blender.exe')):
        cands += sorted(glob.glob(pat), reverse=True)   # newest version first
    return next((c for c in cands if c and os.path.isfile(c)), None)


def blend_to_glb(raw):
    """.blend -> .glb with Blender in the background (only Blender reads the .blend format)."""
    import subprocess
    import tempfile
    exe = find_blender()
    if not exe:
        raise N.UserError('Para importar .blend hace falta Blender instalado (blender.org o Steam). '
                         'También puedes exportar desde Blender a .glb (Archivo › Exportar › glTF 2.0) e importar ese .glb.')
    with tempfile.TemporaryDirectory() as d:
        src, dst = os.path.join(d, 'in.blend'), os.path.join(d, 'out.glb')
        open(src, 'wb').write(raw)
        r = subprocess.run([exe, '--background', src, '--python-expr',
                            'import bpy,sys; bpy.ops.export_scene.gltf(filepath=sys.argv[-1], export_format="GLB", export_skins=True, export_animations=False)',
                            '--', dst], capture_output=True, text=True, timeout=300,
                           creationflags=getattr(subprocess, 'CREATE_NO_WINDOW', 0))
        if not os.path.exists(dst):
            raise N.UserError('Blender no pudo convertir el .blend: ' + (r.stderr or r.stdout)[-600:])
        return open(dst, 'rb').read()


def import_model(s, p):
    """p: {template(path .nif), file(b64), ext('glb'|'gltf'|'obj'|'zip'|'nif'|'blend'), extra{name: b64}?, keep[], target_size?, sprite_id?}"""
    path = _allowed(p['template'])
    n = N.Nif.load(path)
    raw = base64.b64decode(p['file'].split(',', 1)[-1])
    ext = p.get('ext', 'glb').lower()
    # files chosen together with the model (.mtl, textures, .bin): {name: data URL}
    side = {k: base64.b64decode(v.split(',', 1)[-1]) for k, v in (p.get('extra') or {}).items()}
    try:
        if ext == 'zip':       # the model and its side files inside: same as choosing them together
            z = zipfile.ZipFile(io.BytesIO(raw))
            side = {os.path.basename(k): z.read(k) for k in z.namelist() if not k.endswith('/')}
            main = next((k for e in ('.glb', '.gltf', '.fbx', '.obj', '.nif') for k in side if k.lower().endswith(e)), None)
            if not main:
                raise N.UserError('el .zip no tiene .glb, .gltf, .fbx, .obj ni .nif')
            ext, raw = main.rsplit('.', 1)[1].lower(), side.pop(main)
        axes = p.get('axes') or 'mh'
        if ext in ('glb', 'gltf'):
            meshes = M.load_gltf_meshes(raw, side)
        elif ext == 'blend':
            meshes = M.load_gltf_meshes(blend_to_glb(raw))
        elif ext == 'obj':
            meshes = M.load_obj_meshes(raw.decode('utf-8', 'replace'), side)
        elif ext == 'nif':      # its external textures come from the files chosen with it (as next to the .nif)
            meshes = M.load_nif_meshes(N.Nif.parse(raw), side, axes=axes)
        elif ext == 'fbx':
            meshes = M.load_fbx_meshes(raw, side, axes=axes)
        else:
            raise N.UserError('formato no soportado: %s' % ext)
        if not meshes:
            raise N.UserError('el .%s no tiene mallas' % ext)
    except Exception as e:
        if isinstance(e, N.UserError):     # a message about the chosen file, not a parser crash on a broken one
            raise
        raise ValueError('El archivo .%s está dañado o incompleto.' % ext) from e
    keep = tuple(p.get('keep') or M.KEEP_DEFAULT)
    r = M.import_meshes(n, meshes, keep=keep, target_size=float(p['target_size']) if p.get('target_size') else None, fit=p.get('fit', True),
                        default_parent=p.get('parent') or None)
    r['placed'] += M.fit_attachments(n)
    miss = _missing_side(ext, raw, side)
    if miss:
        r['placed'].insert(0, 'Sin elegir junto al modelo: %s. Esas texturas no se importan.' % ', '.join(miss))
    out = {'result': r}
    if p.get('sprite_id'):
        out['notes'], out['sprite_id'] = _write_and_link(s, p['sprite_id'], n, path)
        if miss:
            out['notes'].insert(0, r['placed'][0])
    else:
        out['glb'] = base64.b64encode(M.export_glb(n, os.path.dirname(path))).decode()
    return out


def _missing_side(ext, raw, files):
    """Files an .obj (its .mtl and the .mtl's textures) or a .gltf (its images) names that were not chosen with it."""
    import json
    if ext == 'obj':
        mtls = re.findall(r'^[ \t]*mtllib[ \t]+(.+?)\s*$', raw.decode('utf-8', 'replace'), re.M)
        # a lone image chosen without the .mtl is used as the texture (load_obj_meshes)
        names = [] if any(k.lower().endswith(('.png', '.jpg', '.jpeg', '.tga', '.bmp', '.dds')) for k in files) else list(mtls)
        for m in mtls:
            mtl = M._side_file(files, m)
            if mtl is not None:     # «map_Kd -bm 1 tex.png»: options before the file, as load_obj_meshes reads it
                names += [x.split()[-1] if x.startswith('-') else x
                          for x in re.findall(r'^[ \t]*map_Kd[ \t]+(.+?)\s*$', mtl.decode('utf-8', 'replace'), re.M)]
    elif ext == 'gltf':
        names = [x['uri'] for x in json.loads(raw).get('images', []) if x.get('uri') and not x['uri'].startswith('data:')]
    elif ext == 'nif':      # external textures (the insignia *-decal.tga is put by the game)
        n = N.Nif.parse(raw)
        return sorted({os.path.basename(N.string(b.get('File Name', '')).replace('\\', '/')) for i, b in enumerate(n.blocks)
                       if b['_type'] == 'NiSourceTexture' and b.get('Use External') == 1 and N.string(b.get('File Name', ''))
                       and 'decal' not in N.string(b.get('File Name', '')).lower() and M.texture_image(n, i, files)[0] is None})
    elif ext == 'fbx':      # textures the .fbx does not carry inside
        import fbx_read
        vids = [o for o in fbx_read.load(raw).find('Objects').children if o.name == 'Video']
        names = [v.find('RelativeFilename').props[0] for v in vids if v.find('RelativeFilename') is not None and v.find('RelativeFilename').props[0]
                 and not (v.find('Content') is not None and v.find('Content').props and len(v.find('Content').props[0]))]
    else:
        return []
    return [os.path.basename(x.replace('\\', '/')) for x in names if M._side_file(files, x) is None]


def save_spritelib(s):
    """Saves only the scenario's SpriteLib*.xml changed by the viewer (with backup, like «Guardar»)."""
    st = sc.STORE
    paths = [p for p in s.paths if p in st.dirty and os.path.basename(p).startswith('SpriteLib')]
    if not paths:
        return ['no hay cambios de SpriteLib sin guardar']
    r = st.save(paths)
    return ['guardado: %s' % ', '.join(os.path.basename(x) for x in r['written'])]


# ---------------------------------------------------------------- land unit validation
# Each land template needs an entry in three DisplayLibraries tables: without the UnitTemplatesLand one
# (and Combat) it shows a generic model; without the UnitTemplatesLandDecals one it shows without the flag base (decal).
LAND_TABLES = (('MKDTableUnitTemplatesLand.xml', 'modelo en el mapa'),
               ('MKDTableUnitTemplatesLandCombat.xml', 'modelo en combate'),
               ('MKDTableUnitTemplatesLandDecals.xml', 'decal (base con la bandera)'))


def _xml_values(path, name):
    import xml.etree.ElementTree as ET
    try:
        root = ET.parse(path).getroot()
    except (OSError, ET.ParseError):
        return None
    return {e.get('value') for e in root.iter('property') if e.get('name') == name and e.get('value')}


def _display_file(scen_dir, fname):
    for d in (os.path.join(scen_dir, 'DisplayLibraries'), os.path.join(sc.GAME, 'Modern Europe', 'system', 'DisplayLibraries', 'SpriteMaps')):
        p = os.path.join(d, fname)
        if os.path.exists(p):
            return p
    return None


def land_display_issues(scen_dir):
    """Warnings: scenario land templates without an entry in the model/decal tables, or pointing to a nonexistent Sprite."""
    import xml.etree.ElementTree as ET
    templates = {}
    for f in os.listdir(scen_dir):
        if f.startswith('sharedData') and f.endswith('.xml'):
            try:
                root = ET.parse(os.path.join(scen_dir, f)).getroot()
            except ET.ParseError:
                continue
            for o in root.iter('object'):
                if o.get('type') == 'UnitTemplate':
                    p = {e.get('name'): e.get('value') for e in o.findall('property')}
                    if p.get('eType') == 'UNIT_TYPE_ARMY' and p.get('strName'):
                        templates[p['strName']] = p.get('eUnitCategory')
    # the base game templates already have their entries (tanks and vehicles carry the flag in their own .nif):
    # only the scenario's new templates are checked
    base = _xml_values(os.path.join(sc.GAME, 'Modern Europe', 'system', 'DisplayLibraries', 'SpriteMaps', LAND_TABLES[0][0]), 'strKey') or set()
    new = sorted(t for t in templates if t not in base)
    out = []
    for fname, what in LAND_TABLES:
        p = _display_file(scen_dir, fname)
        keys = p and _xml_values(p, 'strKey')
        if keys is None:
            continue
        miss = [t for t in new  # the decal is required by infantry (their models lack NationLogo); vehicles carry it in their .nif
                if t not in keys and ('Decals' not in fname or templates[t] == 'UNIT_CATEGORY_INFANTRY')]
        if miss:
            out.append({'level': 'aviso', 'id': None, 'fix': None, 'templates': miss, 'table': fname,
                        'msg': '%d unidad(es) sin %s: falta su entrada en %s/%s (SpriteRefName%s): %s'
                               % (len(miss), what, 'DisplayLibraries' if p.startswith(scen_dir) else 'DisplayLibraries del juego',
                                  fname, ' «Infantry Base»' if 'Decals' in fname else ' al Sprite de su modelo', ', '.join(miss))})
    return out
