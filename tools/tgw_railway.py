"""TGW railway-gun models for the railway artillery of an MH1 scenario (made for Semyon227's «Darkest Hour»).

    python tools/tgw_railway.py <scenario folder>

Every *RailwayArtillery* template of the scenario gets its own sprite alias ALIAS_LAND_RAILWAY_GUN (before, they shared
ALIAS_LAND_ARTILLERY_SUPER_HEAVY with SuperHeavyTank, which keeps it), whose country alias «Railway Gun» shows the TGW
railway gun of each nation's set (German, British, French, American, Italian; others: the Generic one). Edits the folder in place.
"""
import os
import re
import sys
import xml.dom.minidom

import tgw_units as U
import tgw_new_units as N

ALIAS, SRC_ALIAS, LABEL, TGW_TMPL = 'ALIAS_LAND_RAILWAY_GUN', 'ALIAS_LAND_ARTILLERY_SUPER_HEAVY', 'Railway Gun', 'RailwayGuns'
UNIT_TABLES = ('MKDTableUnitTemplatesLand.xml', 'MKDTableUnitTemplatesLandCombat.xml', 'MKDTableUnitTemplatesLandDecals.xml')


def railway_templates():
    return re.findall(r'<property name="strName" value="(\w*RailwayArtillery\w*)"/>', N.rd('sharedDataUnitTemplates.xml'))


def point_templates(templates):
    """Each railway template -> ALIAS (node copied from RailwayArtillery where the table lacks it; decals keep theirs)."""
    for f in UNIT_TABLES:
        n = 'DisplayLibraries/' + f
        x = N.rd(n)
        proto = N.block(x, r'<property name="strKey" value="RailwayArtillery"/>')
        if not proto:
            continue
        body = x[proto[0]:proto[1]]
        add = ''
        for t in templates:
            b = N.block(x, r'<property name="strKey" value="%s"/>' % t)
            if b is None:
                add += N.sid_set(body, 'strKey', t)
        x = x[:proto[1]] + add + x[proto[1]:]
        if 'Decals' not in f:
            for t in templates:
                b = N.block(x, r'<property name="strKey" value="%s"/>' % t)
                x = x[:b[0]] + x[b[0]:b[1]].replace('value="%s"' % SRC_ALIAS, 'value="%s"' % ALIAS) + x[b[1]:]
        N.wr(n, x)


def run(scen_dir):
    N.S, N.MODULES = scen_dir, U.TGW_MODULES
    os.makedirs(os.path.join(scen_dir, 'ui', 'art', '3D', 'TGW'), exist_ok=True)
    notes, models = [], {}
    templates = railway_templates()
    al = 'DisplayLibraries/MKDTableTemplateAliasesLand.xml'
    x = N.rd(al)
    if 'value="%s"' % ALIAS not in x:
        b = N.block(x, r'<property name="strKey" value="%s"/>' % SRC_ALIAS)
        body = N.sid_set(x[b[0]:b[1]], 'strKey', ALIAS).replace('value="Super Heavy Artillery"', 'value="%s"' % LABEL)
        N.wr(al, x[:b[1]] + body + x[b[1]:])
        donor, picks = N.add_country_aliases('DisplayLibraries/MKDTableCountryAliasesLand.xml', 'CountryAliasLand',
                                             'Super Heavy Artillery', LABEL, TGW_TMPL, N.nation_sets())
        for model in sorted(picks):
            if not N.ensure_sprite('SpriteLibLandUnits.xml', donor, model, False, True, models, notes):
                notes.append('%s: sin sprite' % model)
    point_templates(templates)
    notes.append('MKDKeySet: %s' % N.sync_keyset())
    for f in os.listdir(os.path.join(scen_dir, 'DisplayLibraries')):
        if f.endswith('.xml'):
            xml.dom.minidom.parse(os.path.join(scen_dir, 'DisplayLibraries', f))
    notes.append('%d plantillas ferroviarias -> %s; modelos: %s' % (len(templates), ALIAS, ', '.join(sorted(models))))
    return notes


if __name__ == '__main__':
    print('\n'.join(run(sys.argv[1])))
