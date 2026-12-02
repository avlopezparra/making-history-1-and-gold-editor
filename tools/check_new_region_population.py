"""Self-check of the population arithmetic of new regions (scenario_layers.move_population / take_population / manual_split).
Run: python check_new_region_population.py  ->  'ok' or an AssertionError. Touches no files."""
import xml.etree.ElementTree as ET

import scenario_layers as sl
from scenario_core import prop


class _Store:
    def set_prop(self, el, name, value):
        next(p for p in el if p.get('name') == name).set('value', value)


class _Scen:
    """Just what the population functions read: land regions with strName / nPopulation."""
    def __init__(self, pops):
        self.s = _Store()
        self.r = []
        for n, p in pops.items():
            o = ET.Element('object', type='Region')
            ET.SubElement(o, 'property', name='strName', value=n)
            ET.SubElement(o, 'property', name='nPopulation', value=str(p))
            self.r.append(o)

    def regions(self, sea=False):
        return [] if sea else self.r

    def pops(self):
        return {prop(r, 'strName'): int(prop(r, 'nPopulation')) for r in self.r}


def _new(pops):
    s = _Scen(dict(pops, New=0))
    return s, sum(s.pops().values())


# % per source region: each gives round(pop * f), the new one gets the sum, total conserved
s, tot = _new({'Bavaria': 9967000, 'Bohemia': 7125000, 'Ostmark': 5600000})
sl.move_population(s, 'New', {'Bavaria': 0.108})
p = s.pops()
assert p['New'] == round(9967000 * 0.108) == 1076436 and p['Bavaria'] == 9967000 - 1076436
assert p['Bohemia'] == 7125000 and p['Ostmark'] == 5600000 and sum(p.values()) == tot

s, tot = _new({'Bavaria': 9967000, 'Bohemia': 7125000})
sl.move_population(s, 'New', {'Bavaria': 0.1, 'Bohemia': 0.2})
p = s.pops()
assert p['New'] == 996700 + 1425000 and sum(p.values()) == tot

# hand-set figure, split by the area each source lost
land = {'Bavaria', 'Bohemia', 'New'}
a = sl.manual_split(500000, {'Bavaria': 3.0, 'Bohemia': 1.0, 'Sea': 2.0}, 'Bavaria', land)
assert a == {'Bavaria': 375000.0, 'Bohemia': 125000.0}, a
# «quitar población solo de la región seleccionada»: all of it from that one, neighbours give nothing
assert sl.manual_split(500000, {'Bavaria': 3.0, 'Bohemia': 1.0}, 'Bavaria', land, 'Bavaria') == {'Bavaria': 500000.0}
# no area info: all from the mother; an 'only' region not in the scenario is ignored
assert sl.manual_split(1000, None, 'Bavaria', land) == {'Bavaria': 1000.0}
assert sl.manual_split(1000, {'Bohemia': 1}, 'Bavaria', land, 'Nowhere') == {'Bohemia': 1000.0}

s, tot = _new({'Bavaria': 9967000, 'Bohemia': 7125000})
sl.take_population(s, 'New', sl.manual_split(500000, {'Bavaria': 3.0, 'Bohemia': 1.0}, 'Bavaria', land))
p = s.pops()
assert p['New'] == 500000 and p['Bavaria'] == 9967000 - 375000 and p['Bohemia'] == 7125000 - 125000 and sum(p.values()) == tot

s, tot = _new({'Bavaria': 9967000, 'Bohemia': 7125000})
sl.take_population(s, 'New', sl.manual_split(500000, {'Bavaria': 3.0, 'Bohemia': 1.0}, 'Bavaria', land, 'Bavaria'))
p = s.pops()
assert p['New'] == 500000 and p['Bohemia'] == 7125000 and sum(p.values()) == tot
print('ok')
