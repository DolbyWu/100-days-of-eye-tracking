"""Shared research labels, atlas parcels and display colors."""
from typing import NamedTuple


class Study(NamedTuple):
    title: str
    label: str
    caption: str
    credit: str
    doi: str
    regions: tuple


PARCELS = {
    'lateral': (85,34), 'superior': (60,9), 'pericalcarine': (57,6),
    'temporal': (79,28), 'lingual': (63,12), 'amygdala': (70,19),
}

MICROPSIA_REGIONS = (('occipital',(70,168,255)),('parietal',(255,107,112)))

STUDIES = {
    'fragmentation': Study('Visual Fragmentation','Fragmentation','Lateral occipital / superior parietal',
                           'Silverstein et al. 2015','10.1016/j.neuropsychologia.2015.07.003',
                           (('lateral',(250,174,90)),('superior',(194,124,249)))),
    'contrast': Study('Contrast Fade','Contrast','Early visual cortex (pericalcarine proxy)',
                      'Martinez et al. 2008','10.1523/JNEUROSCI.1852-08.2008',
                      (('pericalcarine',(84,213,254)),)),
    'motion': Study('Motion Trails','Motion','Middle temporal parcel (MT+ proxy)',
                    'Martinez et al. 2018','10.1176/appi.ajp.2018.18010072',
                    (('temporal',(103,244,157)),)),
    'depth': Study('Depth-Cue Conflict','Depth','Early visual / lateral occipital cortex',
                   'Dima et al. 2009','10.1016/j.neuroimage.2009.03.033',
                   (('pericalcarine',(98,147,255)),('lateral',(255,130,132)))),
    'hallucination': Study('Self-Face Distortion','Face Distortion','Amygdala / visual association cortex',
                           'Related atlas / Ford et al. 2015','10.1093/schbul/sbu031',
                           (('amygdala',(255,111,198)),('lingual',(168,241,137)))),
}


def study_colors(case):
    regions = MICROPSIA_REGIONS if case=='micropsia' else STUDIES[case].regions
    return tuple(rgb for _,rgb in regions)
