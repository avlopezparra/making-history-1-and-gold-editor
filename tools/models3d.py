"""3D models of the units (NIF Gamebryo 10.2.0.0).

The SpriteLib*.xml always point to «/../Modern Europe/system/ui/art/3D/...», but the game first looks for the same path
inside the scenario folder (scenarios/<Esc>/ui/art/3D/...). If the scenario ships the .nif, the model is its own; if
it only ships textures (.dds/.tga with the name the .nif asks for), it is the game's model with its own texture.
"""
import os
import re

import scenario_core as sc

_TEX = re.compile(rb'[\w\-. ]+\.(?:dds|tga|bmp)', re.I)
_CACHE = {}


def rel_path(file_name):
    """«/../Modern Europe/system/ui/art/3D/X.nif» -> «ui/art/3D/X.nif» (relative to system/ or to the scenario)."""
    f = file_name.replace('\\', '/')
    i = f.lower().find('/system/')
    if i >= 0:
        f = f[i + len('/system/'):]
        if f.lower().startswith('scenarios/'):   # explicit path to a scenario
            return None
    return f.lstrip('/')


def nif_textures(path):
    """Texture names the .nif asks for (NiSourceTexture strings)."""
    try:
        st = os.stat(path)
    except OSError:
        return []
    key = (path, st.st_mtime)
    if key not in _CACHE:
        data = open(path, 'rb').read()
        _CACHE[key] = sorted({m.decode('latin-1').strip() for m in _TEX.findall(data)})
    return _CACHE[key]


def external_textures(path):
    """Lower-case file names of the .nif's external textures (Use External = 1)."""
    import nif as N
    key = ('ext', path, os.stat(path).st_mtime)
    if key not in _CACHE:
        try:
            n = N.Nif.load(path)
            _CACHE[key] = {os.path.basename(N.string(b.get('File Name', '')).replace('\\', '/')).lower()
                           for b in n.blocks if b['_type'] == 'NiSourceTexture' and b.get('Use External') == 1}
        except Exception:      # unreadable .nif: keep the name match
            _CACHE[key] = {t.lower() for t in nif_textures(path)}
    return _CACHE[key]


def model_status(file_name, scen_dir=None):
    """{'model': 'scenario'|'game'|'missing', 'textures': [..propias..], 'nif': ruta usada}"""
    rel = rel_path(file_name)
    game_sys = os.path.join(sc.GAME, 'Modern Europe', 'system')
    if rel is None:     # absolute path to a scenario
        p = os.path.normpath(os.path.join(game_sys, file_name.replace('\\', '/').split('/system/', 1)[1]))
        return {'model': 'scenario' if os.path.exists(p) else 'missing', 'textures': [], 'nif': p}
    own = os.path.join(scen_dir, rel) if scen_dir else None
    if own and os.path.exists(own):
        return {'model': 'scenario', 'textures': [], 'nif': own}
    gp = os.path.join(game_sys, rel)
    if not os.path.exists(gp):      # Custom/ only exists in scenarios: name the scenario file that is gone
        miss = own if own and rel.lower().startswith('ui/art/3d/custom/') else gp
        return {'model': 'missing', 'textures': [], 'nif': os.path.normpath(miss)}
    tex = []
    if scen_dir:
        d = os.path.join(scen_dir, os.path.dirname(rel))
        if os.path.isdir(d):
            have = {f.lower() for f in os.listdir(d)}
            tex = [t for t in nif_textures(gp) if t.lower() in have]
            if tex:     # a loose file only replaces an external texture: the game's are all embedded in the .nif
                tex = [t for t in tex if t.lower() in external_textures(gp)]
    return {'model': 'game', 'textures': tex, 'nif': gp}


def label(st):
    if st['model'] == 'scenario':
        return 'modelo propio'
    if st['model'] == 'missing':
        return 'falta el .nif'
    return 'textura propia' if st['textures'] else 'juego'
