"""National anthems (global, like the «More Anthems» mod).

On entering the game, it plays the list 'PlayListAnthem' + the player's country name
(UI2DEnterGame.xml). That list and its track are declared in Modern Europe/system/UI/SoundPack.xml
(MusicPlayListData + MusicTrackData) and the audio is a 16-bit 44.1 kHz stereo PCM WAV in UI/sounds.
They do not depend on the scenario: they apply to all (except a scenario with its own ui/SoundPack.xml).

Imported audio is kept in ROOT/himnos (staged); it is only written to the game with install().
"""
import hashlib
import json
import os
import re
import shutil
import subprocess
import time
import unicodedata
import xml.etree.ElementTree as ET
from xml.sax.saxutils import escape, unescape

_ATTR = {'"': '&quot;'}

import gamepaths

STAGE = os.path.join(gamepaths.ROOT, 'himnos')
MANIFEST = os.path.join(STAGE, 'himnos.json')


def ui_dir(key=None):
    return os.path.join(gamepaths.path(key), 'Modern Europe', 'system', 'UI')


def _suffix(country, force=False):
    # non-ASCII names: ASCII fold + hash of the exact name, so 'España'/'Espaa' or two Cyrillic names never share files;
    # ASCII names get it only when their plain names are taken by another country ('Congo'/'CONGO', 'New Zealand'/'NewZealand')
    if country.isascii() and not force:
        return ''
    return '_' + hashlib.md5(country.encode('utf-8')).hexdigest()[:6]


def _fold(country):
    return unicodedata.normalize('NFKD', country).encode('ascii', 'ignore').decode('ascii')


def track_name(country, force=False):
    return 'Anthem' + re.sub(r'[^A-Za-z0-9]', '', _fold(country)) + _suffix(country, force)


def wav_rel(country, force=False):
    return 'sounds/anthem_%s%s.wav' % (re.sub(r'[^a-z0-9 _-]', '', _fold(country).lower()).strip(), _suffix(country, force))


def _names(txt, country):
    """(track, wav) for country: the plain names unless another playlist already uses that track or (case-insensitively,
    as Windows does) that WAV; then both get the name hash, so an existing non-colliding install keeps its names."""
    tracks = dict(re.findall(r'<property name="strName" value="([^"]*)"/>\s*<property name="fileName" value="([^"]*)"/>', txt))
    me = escape('PlayListAnthem' + country, _ATTR)
    used = {t.strip() for pl, ts in re.findall(r'<property name="strName" value="([^"]*)"/>\s*<property name="strTrackNames" value="([^"]*)"/>', txt)
            if pl != me for t in ts.split(',')}
    wavs = {tracks[t].lower() for t in used if t in tracks}
    tr, wav = track_name(country), wav_rel(country)
    if tr in used or wav.lower() in wavs:
        tr, wav = track_name(country, True), wav_rel(country, True)
    return tr, wav


def _read_soundpack(sp):
    """(text, encoding): decoded with the encoding its XML prolog declares (UTF-8 by default)."""
    b = open(sp, 'rb').read()
    mo = re.match(rb'<\?xml[^>]*encoding=["\']([A-Za-z0-9._-]+)', b)
    enc = mo.group(1).decode('ascii') if mo else 'utf-8'
    try:
        ''.encode(enc)
    except LookupError:
        enc = 'utf-8'
    try:
        return b.decode(enc), enc
    except UnicodeDecodeError:
        return b.decode('latin-1'), enc   # legacy: older versions wrote Latin-1 bytes into a UTF-8 file


def _manifest():
    try:
        return json.load(open(MANIFEST, encoding='utf-8'))
    except (OSError, ValueError):
        return {}


def _save_manifest(m):
    os.makedirs(STAGE, exist_ok=True)
    json.dump(m, open(MANIFEST, 'w', encoding='utf-8'), ensure_ascii=False, indent=1)


def game_anthems(ui=None):
    """{country: wav file} from the PlayListAnthem<country> lists of the game's SoundPack.xml."""
    ui = ui or ui_dir()
    txt = _read_soundpack(os.path.join(ui, 'SoundPack.xml'))[0]
    tracks = dict(re.findall(r'<object type="MusicTrackData"[^>]*>\s*<property name="strName" value="([^"]*)"/>\s*'
                             r'<property name="fileName" value="([^"]*)"/>', txt))
    out = {}
    for country, tr in re.findall(r'<property name="strName" value="PlayListAnthem([^"]*)"/>\s*'
                                  r'<property name="strTrackNames" value="([^"]*)"/>', txt):
        f = tracks.get(tr)
        out[unescape(country, {'&quot;': '"'})] = {'file': f, 'exists': bool(f) and os.path.isfile(os.path.join(ui, f))}
    return out


def status(ui=None):
    return {'game': game_anthems(ui), 'staged': _manifest()}


def ffmpeg():
    exe = shutil.which('ffmpeg')
    if exe:
        return exe
    base = os.path.join(os.environ.get('LOCALAPPDATA', ''), 'Microsoft', 'WinGet', 'Packages')
    for dp, _, fs in os.walk(base) if os.path.isdir(base) else []:
        if 'ffmpeg.exe' in fs:
            return os.path.join(dp, 'ffmpeg.exe')
    raise ValueError('falta ffmpeg para convertir el audio (instálalo: winget install ffmpeg)')


def import_audio(country, data, ext='mp3', max_sec=180):
    """Converts the audio (bytes in any format) to the game's WAV and stages it."""
    country = (country or '').strip()
    if not country or '"' in country or '<' in country:
        raise ValueError('nombre de país no válido')
    os.makedirs(STAGE, exist_ok=True)
    src = os.path.join(STAGE, '_entrada.' + re.sub(r'[^a-z0-9]', '', ext.lower())[:5])
    open(src, 'wb').write(data)
    m = _manifest()
    taken = {e['file'].lower() for c, e in m.items() if c != country}      # 'Congo'/'CONGO': one folder, case-insensitive
    dst = os.path.join(STAGE, os.path.basename(wav_rel(country, os.path.basename(wav_rel(country)).lower() in taken)))
    r = subprocess.run([ffmpeg(), '-y', '-v', 'error', '-i', src, '-t', str(max_sec), '-vn',
                        '-acodec', 'pcm_s16le', '-ar', '44100', '-ac', '2', dst], capture_output=True, text=True)
    os.remove(src)
    if r.returncode or not os.path.isfile(dst):
        raise ValueError('ffmpeg no pudo convertir el audio: ' + (r.stderr or '').strip()[-300:])
    m[country] = {'file': os.path.basename(dst), 'size': os.path.getsize(dst)}
    _save_manifest(m)
    return {'ok': True, 'country': country, 'size': m[country]['size'],
            'replaces': country in game_anthems()}


def remove_staged(country):
    m = _manifest()
    e = m.pop(country, None)
    if e:
        try:
            os.remove(os.path.join(STAGE, e['file']))
        except OSError:
            pass
    _save_manifest(m)
    return {'ok': True}


def _add_entries(txt, country, nl):
    """-> (txt, wav): txt with country's track and playlist, and the WAV path (relative to UI) that track uses."""
    (tr, wav), pl = _names(txt, country), escape('PlayListAnthem' + country, _ATTR)
    track = ('\t\t<object type="MusicTrackData" name="objMusicTracks">%s\t\t\t<property name="strName" value="%s"/>%s'
             '\t\t\t<property name="fileName" value="%s"/>%s\t\t\t<property name="fVolume" value="1.0"/>%s\t\t</object>%s'
             % (nl, tr, nl, wav, nl, nl, nl))
    plist = ('\t\t<object type="MusicPlayListData" name="objPlayLists">%s\t\t\t<property name="strName" value="%s"/>%s'
             '\t\t\t<property name="strTrackNames" value="%s"/>%s\t\t</object>%s' % (nl, pl, nl, tr, nl, nl))
    # track: its file is replaced if it already exists; otherwise it goes before «<!-- Play Lists -->»
    pat = r'(<property name="strName" value="%s"/>\s*<property name="fileName" value=")[^"]*(")' % re.escape(tr)
    if re.search(pat, txt):
        txt = re.sub(pat, lambda mo: mo.group(1) + wav + mo.group(2), txt)
    else:
        i = txt.find('<!-- Play Lists -->')
        if i < 0:
            i = txt.find('<object type="MusicPlayListData"')
        i = txt.rfind('\n', 0, i) + 1
        txt = txt[:i] + track + txt[i:]
    pat = r'(<property name="strName" value="%s"/>\s*<property name="strTrackNames" value=")[^"]*(")' % re.escape(pl)
    if re.search(pat, txt):
        txt = re.sub(pat, lambda mo: mo.group(1) + tr + mo.group(2), txt)
    else:
        i = txt.rfind('</objectDef>')
        i = txt.rfind('\n', 0, i) + 1
        txt = txt[:i] + plist + txt[i:]
    return txt, wav


def install(ui=None, backup=None):
    """Copies the staged anthems to the game (UI/sounds) and declares them in UI/SoundPack.xml, with a prior backup."""
    ui = ui or ui_dir()
    m = _manifest()
    if not m:
        return {'ok': False, 'error': 'no hay himnos preparados'}
    bdir = os.path.join(backup or os.path.join(gamepaths.backup_root(), 'himnos'), time.strftime('%Y%m%d_%H%M%S'))
    os.makedirs(os.path.join(bdir, 'sounds'), exist_ok=True)
    sp = os.path.join(ui, 'SoundPack.xml')
    shutil.copy2(sp, os.path.join(bdir, 'SoundPack.xml'))
    raw, enc = _read_soundpack(sp)
    nl = '\r\n' if '\r\n' in raw else '\n'
    wavs = {}
    for country in m:
        raw, wavs[country] = _add_entries(raw, country, nl)
    # validate before touching the game: the global SoundPack.xml must never be left empty or malformed
    try:
        data = raw.encode(enc)
        ET.fromstring(data)
    except (UnicodeError, ET.ParseError) as ex:
        raise ValueError('SoundPack.xml no sería válido; no se ha cambiado nada: %s' % ex)
    written = []
    for country, e in m.items():
        dst = os.path.join(ui, *wavs[country].split('/'))
        if os.path.isfile(dst):
            shutil.copy2(dst, os.path.join(bdir, 'sounds', os.path.basename(dst)))
        shutil.copy2(os.path.join(STAGE, e['file']), dst)
        written.append(country)
    tmp = sp + '.tmp'
    with open(tmp, 'wb') as f:
        f.write(data)
    os.replace(tmp, sp)
    for country in written:      # already installed: no longer staged
        remove_staged(country)
    return {'ok': True, 'installed': written, 'backup': bdir}
