"""Small printed things and book spines for the shop windows.

    python data/draw_ephemera.py    writes ephemera.jpg, spines.png and ephemera.json

ephemera.jpg  globe map, open book pages, banknotes, tarot cards, dials, coin
              faces, painted miniatures, toy theatre sheets.
spines.png    128 spines as masks, 32 columns by 4 rows of 64 x 512 pixels:
              red = gilt or ink, green = lettering piece, blue = tone (0.5 neutral).
              The shader supplies the colours, so the same spine never looks twice alike.
"""
import math

import cv2
import numpy as np

from draw_artworks import canvas, cap, col, ell, engrave, flat, hair, head, join, lay, model, moved, printed, shag, skin, torso
from draw_covers import MAN, WOMAN, cat, fleuron, lamp_post, silhouette, stars
from draw_tools import CASPIAN, GILT, WORLD, Page, blend, coast, noise, polar, save_index, save_sheet, smooth, spline, stream

SIZE = (2048, 2048)
BANDS = (.150, .315, .480, .645, .810)          # raised bands on leather spines, measured from the head
CELLS = {}


def cell(name, x, y, w, h):
    """Register a picture on the sheet by position and size."""
    def register(fn):
        CELLS[name] = (x, y, w, h, fn); return fn
    return register


# --------------------------------------------------------------------------
# globe
# --------------------------------------------------------------------------
@cell('globe', 0, 0, 1024, 512)
def _():
    p = Page(1024, 512, '#A9C0B4', 2)
    f = lambda a, b: ((a + 180) / 360, (90 - b) / 360)
    land = p.layer()
    tints = dict(Africa='#E3C472', Eurasia='#DDA58E', Australia='#D9B07A', Greenland='#E6DCC0')
    r = stream('globe')
    for name, pts in WORLD.items():
        q = [f(a, b) for a, b in coast(pts, name, 2.6)]
        land.poly(q, 255)
        p.poly(q, tints.get(name, r.choice(['#BFC58A', '#D9B48A', '#CDBB7E'])))
    p.poly([f(a, b) for a, b in CASPIAN], '#A9C0B4')
    d = cv2.distanceTransform((np.asarray(land.im) < 128).astype(np.uint8), cv2.DIST_L2, 5)
    Y = np.mgrid[0:d.shape[0], 0:d.shape[1]][0]
    ink = np.clip(1.6 - np.abs(d - 1), 0, 1) * .8 + (np.cos(Y * 1.05) > .5) * (d > 1) * (d < 13) * .30
    a = p.array()
    a = a * (1 - ink[..., None]) + col('#3A2A1A') * ink[..., None]
    p.put(a)
    for k in range(-180, 181, 15): p.line([f(k, 90), f(k, -90)], '#8A8468' if k else '#5A3A2A', .0007)
    for k in range(-75, 90, 15): p.line([f(-180, k), f(180, k)], '#8A8468', .0007)
    for i in range(0, 90): x = i / 90; p.rect(x, .2492, x + 1 / 90, .2508, '#6E2A1E' if i % 2 else '#E9DDBF')
    p.line([f(k, 23.4 * math.sin(math.radians(k * 1.0))) for k in range(-180, 181, 6)], '#7A3A2A', .0012)
    for s, x, y, sz in (('AFRICA', 20, 8, .013), ('ASIA', 90, 48, .017), ('EUROPE', 22, 49, .008), ('NORTH AMERICA', -101, 46, .0105),
            ('SOUTH AMERICA', -58, -12, .009), ('NEW HOLLAND', 134, -25, .0080), ('THE ATLANTICK OCEAN', -38, 22, .0088),
            ('THE SOUTH SEA', -140, -14, .0120), ('INDIAN OCEAN', 78, -22, .0100), ('THE FROZEN OCEAN', 40, 81, .0078), ('GREENLAND', -40, 72, .0062),
            ('BRAZIL', -48, -8, .0056), ('CHINA', 108, 32, .0070), ('PERSIA', 56, 33, .0056), ('ARABIA', 46, 23, .0054), ('RUSSIA', 62, 60, .0080),
            ('CANADA', -78, 51, .0066)):
        p.text(s, *f(x, y), sz, 'IMFellSC', '#2E2015', track=.0016)
    x, y = f(-112, -42)
    p.disc(x, y, .036, '#E6D8B2', .030)
    p.ring(x, y, .036, '#3A2A1A', .0012, .030)
    p.text('A NEW', x, y - .016, .0068, 'IMFellSC', '#2E2015')
    p.text('GLOBE', x, y - .004, .0125, 'IMFellSC', '#2E2015')
    p.text('London 1799', x, y + .010, .0062, 'IMFellItalic', '#2E2015')
    a = p.final(); n = noise(512, 1024, 160, 4, 4); return a * (.92 + .20 * n)[..., None] * np.array([1, .96, .86])


# --------------------------------------------------------------------------
# open book pages
# --------------------------------------------------------------------------
PROSE = ('the lamps were lit along the lane and the rain came down in long bright threads upon the windows of the booksellers where a hundred quiet volumes '
         'stood waiting for a hand and nobody spoke for some time then the old man closed the ledger and said that it would clear by morning which it did not').split()


def text_page(p, r, top, bottom, left=.13, right=.87, size=.030, lead=.0445, drop=None):
    """Column of prose; a drop initial if given."""
    y = top; k = r.randrange(len(PROSE)); n = 0
    while y < bottom:
        x0 = left + (.115 if drop and n < 3 else (.05 if n % 9 == 0 and not (drop and n == 0) else 0)); line = []
        while True:
            w = PROSE[k % len(PROSE)]
            if p.width(' '.join(line + [w]), size, 'SortsMillGoudy') > right - x0: break
            line.append(w); k += 1
        s = ' '.join(line)
        s = s.capitalize() if n % 9 == 0 else s
        gap = (right - x0 - p.width(s.replace(' ', ''), size, 'SortsMillGoudy')) / max(1, len(line) - 1)
        x = x0
        for w in s.split(' '): p.text(w, x, y, size, 'SortsMillGoudy', 255, 'lm'); x += p.width(w, size, 'SortsMillGoudy') + gap
        y += lead; n += 1
    if drop: p.rect(left, top - .018, left + .10, top + .100, 255); p.text(drop, left + .05, top + .041, .115, 'IMFellSC', 0)


@cell('page_plain', 1024, 0, 256, 384)
def _():
    p = Page(256, 384, 0, 4, 'L')
    p.text('THE LAMPLIGHTER', .5, .085, .024, 'SortsMillGoudy', 255, track=.008)
    text_page(p, stream('p1'), .150, 1.36)
    p.text('84', .5, 1.42, .026, 'SortsMillGoudy', 255)
    return printed(p, 81, plate=0, spots=8, tone='#EFE4C8')


@cell('page_chapter', 1280, 0, 256, 384)
def _():
    p = Page(256, 384, 0, 4, 'L')
    [fleuron(p, .5 + k * .06, .155, .028, 255) for k in range(-5, 6)]
    p.block('CHAPTER THE FIRST', .5, .230, .60, .052, 'IMFellSC', 255)
    p.text('In which it rains', .5, .325, .040, 'IMFellItalic', 255)
    text_page(p, stream('p2'), .430, 1.36, drop='T')
    p.text('1', .5, 1.42, .026, 'SortsMillGoudy', 255)
    return printed(p, 82, plate=0, spots=8, tone='#EFE4C8')


@cell('page_plate', 1536, 0, 256, 384)
def _():
    p = Page(256, 384, 0, 4, 'L')
    p.rect(.13, .16, .87, 1.18, 255, .004)
    m = p.layer()
    m.rect(.135, .165, .865, 1.175, 255)
    q = p.layer()
    q.tree(.30, 1.10, .20, 255, stream('plate', 3), w=.034, depth=9, spread=25)
    lamp_post(q, .66, 1.12, .62, 255)
    q.poly([(.5, 1.17), (.52, 1.0), (.56, .985), (.60, 1.0), (.62, 1.17)], 0)
    H, W = p.im.size[1], p.im.size[0]
    Y, X = np.mgrid[0:H, 0:W] / p.k
    tone = np.clip(.35 + .7 * np.exp(-np.hypot(X - .66, Y - .61) / .22) - .12 * noise(H, W, 90, 3, 3), 0, 1)
    p.put(np.maximum(p.array(), engrave(tone, 9, 24) * np.asarray(m.im) / 255.))
    p.stamp(q, 255, inside=m)
    p.text('“He lit the last of them himself.”', .5, 1.265, .040, 'IMFellItalic', 255)
    p.text('To face page 85', .5, 1.33, .022, 'SortsMillGoudy', 255)
    return printed(p, 83, plate=.05, spots=8, tone='#EFE4C8')


@cell('page_verse', 1792, 0, 256, 384)
def _():
    p = Page(256, 384, 0, 4, 'L'); p.block('RAIN', .5, .150, .4, .070, 'IMFellSC', 255, track=.02); y = .290
    for st in range(4):
        for i, w in enumerate((.58, .50, .60, .46)):
            r = stream(st, i)
            k = r.randrange(40)
            p.text(' '.join(PROSE[k:k + 7]).capitalize(), .20 + .05 * (i % 2), y, .0315, 'IMFellItalic', 255, 'lm')
            y += .052
        y += .038
    fleuron(p, .5, y + .05, .034, 255); p.text('27', .5, 1.42, .026, 'SortsMillGoudy', 255); return printed(p, 84, plate=0, spots=8, tone='#EFE4C8')


# --------------------------------------------------------------------------
# banknotes of banks that never were
# --------------------------------------------------------------------------
def note(i, bank, value, place, ink, tint, scene):
    def draw():
        p = Page(256, 128, tint, 5); k = blend(ink, tint, .55)
        for cx, cy, R in ((.135, .25, .105), (.865, .25, .105), (.5, .25, .23)):
            for n, q in ((9, .32), (13, .22)):
                p.line([polar(cx, cy, R * (1 - q + q * math.cos(n * t)), math.degrees(t)) for t in np.linspace(0, 6.2832, 420)], k, .0012, True)
        p.rect(.018, .018, .982, .482, ink, .004)
        p.rect(.030, .030, .970, .470, ink, .0014)
        [p.star(.045 + j * .0379, y, .008, ink, 4, .4) for j in range(25) for y in (.045, .455)]
        p.rect(.250, .165, .750, .375, tint) if scene else None
        p.block(bank, .5, .070, .66, .060, 'UnifrakturCook', ink)
        p.text('I promise to pay the Bearer on Demand', .5, .185, .034, 'PinyonScript', ink)
        p.block(value, .5, .210, .44, .075, 'PlayfairSC', ink)
        p.text(f'{place}, the 25th Day of December 18{31 + i * 9}', .5, .315, .030, 'PinyonScript', ink)
        p.text(f'No. {7243 + i * 1081}', .30, .405, .026, 'IMFellSC', '#8E2A1E')
        p.text('H. Quill', .70, .405, .038, 'AlexBrush', ink)
        p.disc(.135, .25, .056, tint)
        p.disc(.865, .25, .056, tint)
        v = ('5', '1', '10', '20')[i]
        p.text('£' + v, .865, .25, .060 if len(v) == 1 else .050, 'PlayfairSC', ink)
        z = p.layer()
        silhouette(z, WOMAN if i % 2 else MAN, .088, .195, .095, 255, i % 2 == 1)
        m = p.layer()
        m.disc(.135, .25, .055, 255)
        p.stamp(z, ink, inside=m)
        a = p.final()
        return a * (.90 + .12 * noise(128, 256, 60, i, 3))[..., None] * (1 - .10 * (np.abs(np.arange(256) - 128) < 1.5))[None, :, None]
    return draw


for _i, (_b, _v, _pl, _ink, _t, _s) in enumerate((('Thames and Isis Bank', 'FIVE POUNDS', 'Lechlade', '#1E1B1A', '#EFE8D4', 1),
        ('The Strand Bank', 'ONE POUND', 'London', '#1F4A33', '#E6E9D2', 1), ('Lantern Street Bank', 'TEN POUNDS', 'London', '#5A2A1E', '#F0DFC4', 1),
        ('Marsh and Harbour Bank', 'TWENTY POUNDS', 'Rye', '#24386B', '#E3E4E2', 1))):
    CELLS[f'note_{_i}'] = (1024 + _i * 256, 384, 256, 128, note(_i, _b, _v, _pl, _ink, _t, _s))


# --------------------------------------------------------------------------
# tarot
# --------------------------------------------------------------------------
def card(i, numeral, name, sky, ground, scene):
    def draw():
        p = Page(146, 256, '#EFE3C2', 5)
        H = p.H
        p.rect(.06, .06, .94, H - .06, '#3A2A1C')
        p.rect(.075, .075, .925, H - .075, sky)
        p.rect(.075, 1.12, .925, 1.50, ground)
        scene(p, stream('tarot', i))
        p.rect(.075, 1.50, .925, H - .075, '#EFE3C2')
        p.rect(.075, .075, .925, .215, '#EFE3C2')
        p.rect(.075, 1.497, .925, 1.507, '#3A2A1C')
        p.rect(.075, .210, .925, .220, '#3A2A1C')
        p.text(numeral, .5, .148, .115, 'IMFellSC', '#3A2A1C')
        p.block(name, .5, 1.535, .80, .120, 'IMFellSC', '#3A2A1C')
        p.round_rect(.02, .02, .98, H - .02, .06, '#8E7A5A', .006)
        a = p.final(); return a * (.92 + .10 * noise(256, 146, 40, i, 3))[..., None] * np.array([1, .97, .88])
    return draw


def _person(p, x, y, s, robe, hat=None, skin_='#E3B08A'):
    p.poly(spline([(x - .085 * s, y), (x - .055 * s, y - .22 * s), (x, y - .30 * s), (x + .055 * s, y - .22 * s), (x + .085 * s, y)],
            6) + [(x, y + .01 * s)], robe)
    p.line([(x, y - .28 * s), (x, y)], blend(robe, '#1A1410', .4), .008 * s)
    p.disc(x, y - .340 * s, .040 * s, skin_, .050 * s)
    if hat:
        p.poly(spline([(x - .060 * s, y - .350 * s), (x - .04 * s, y - .405 * s), (x, y - .440 * s), (x + .04 * s, y - .405 * s),
                (x + .060 * s, y - .350 * s)], 5), hat)


def _moon(p, r):
    p.glow(.5, .50, .40, '#F2E2A0', .7)
    p.disc(.5, .50, .170, '#F0DC94')
    [p.brush([polar(.5, .50, .18, a), polar(.5, .50, .25 if a % 30 else .30, a)], .030, .002, '#F0DC94', curved=False) for a in range(0, 360, 15)]
    q = p.layer()
    silhouette(q, MAN, .40, .40, .185, 255)
    p.stamp(q, '#C9A84E')
    p.poly([(.075, 1.15), (.12, .80), (.24, .80), (.26, 1.15)], '#5A5A6A')
    p.poly([(.74, 1.15), (.76, .80), (.88, .80), (.925, 1.15)], '#5A5A6A')
    cat(p, .36, 1.22, .20, '#8E6A44')
    cat(p, .66, 1.22, .20, '#2A2624', 'sit', True)
    p.brush([(.5, 1.50), (.44, 1.30), (.52, 1.12)], .16, .03, '#D9C48A')
def _star(p, r):
    [p.star(x, y, s, '#F6E7A8', 8, .42) for x, y, s in ((.5, .48, .19), (.22, .38, .070), (.78, .38, .070), (.20, .66, .055), (.80, .66, .055),
            (.33, .82, .045), (.68, .82, .045))]
    _person(p, .46, 1.28, 1.15, '#C9D6D9')
    p.poly(spline([(.55, 1.45), (.70, 1.24), (.90, 1.20), (.925, 1.45)], 6), '#4E7F9A')
    [p.line(spline([(.58, 1.05), (.66, 1.12), (.70 + .02 * k, 1.28)], 6), '#9CC2D4', .010) for k in range(3)]
def _sun(p, r):
    p.disc(.5, .50, .165, '#F2B93C')
    [p.brush([polar(.5, .50, .175, a), polar(.5, .50, .31, a)], .050, .004, '#D9822B' if (a // 20) % 2 else '#F2B93C', curved=False) for a in range(0,
            360, 20)]
    [p.disc(.5 + s * .055, .475, .014, '#7A3A1A') for s in (-1, 1)]
    p.arc(.5, .52, .055, 20, 160, '#7A3A1A', .010)
    p.rect(.075, 1.02, .925, 1.16, '#B5835A')
    [p.disc(.16 + k * .17, .97, .055, '#F2C94C') or p.disc(.16 + k * .17, .97, .024, '#6A3A1C') or p.line([(.16 + k * .17, 1.02),
            (.16 + k * .17, 1.05)], '#4E6B34', .012) for k in range(5)]
    _person(p, .40, 1.40, .95, '#C23B2C', '#D9A23C')
    _person(p, .62, 1.40, .95, '#3E6B9A', '#6A3A1C')
def _fool(p, r):
    p.poly([(.075, 1.50), (.075, 1.24), (.46, 1.16), (.62, 1.22), (.56, 1.50)], '#6E7F4A')
    p.disc(.78, .38, .085, '#F6E7A8')
    _person(p, .42, 1.17, 1.35, '#C9802C', '#7A2F52')
    p.line([(.44, .86), (.66, .70)], '#5A3A20', .014)
    p.disc(.68, .69, .055, '#A8332A')
    cat(p, .22, 1.23, .16, '#EFEAD8', 'walk')
    [p.star(r.uniform(.35, .50), r.uniform(.90, 1.10), .012, '#F6E7A8') for _ in range(9)]
def _wheel(p, r):
    p.ring(.5, .82, .30, '#C9A24A', .040)
    p.ring(.5, .82, .18, '#C9A24A', .020)
    [p.line([polar(.5, .82, .05, a), polar(.5, .82, .29, a)], '#C9A24A', .020) for a in range(0, 360, 45)]
    p.disc(.5, .82, .055, '#C9A24A')
    [p.text(c, *polar(.5, .82, .24, a), .075, 'Cinzel', '#5A2A1E') for c, a in zip('ROTA', (-90, 0, 90, 180))]
    p.poly([(.40, 1.50), (.48, 1.08), (.52, 1.08), (.60, 1.50)], '#6E4A2C')
    [fleuron(p, x, y, .06, '#F2E2A0') for x in (.17, .83) for y in (.36, 1.32)]
def _tower(p, r):
    p.poly([(.36, 1.45), (.40, .55), (.62, .55), (.66, 1.45)], '#8E8A80')
    p.poly([(.56, 1.45), (.555, .55), (.62, .55), (.66, 1.45)], '#625E56')
    p.poly([(.34, .50), (.40, .34), (.72, .42), (.66, .56)], '#C9A24A')
    p.line([(.88, .24), (.74, .40), (.80, .41), (.60, .60)], '#F6E7A8', .022)
    [p.rect(x, y, x + .055, y + .10, '#F2A03C') for x, y in ((.45, .68), (.50, .92), (.46, 1.16))]
    [p.leaf(x, .60, .10, .045, a, '#E0662C') for x, a in ((.40, -120), (.48, -90), (.58, -70))]
    _person(p, .22, 1.16, .75, '#3E5F9A')
    [p.star(r.uniform(.10, .90), r.uniform(.60, 1.35), .013, '#F2C94C') for _ in range(18)]
def _lovers(p, r):
    p.disc(.5, .42, .150, '#F2C94C')
    [p.brush([polar(.5, .42, .16, a), polar(.5, .42, .24, a)], .030, .003, '#F2C94C', curved=False) for a in range(0, 360, 20)]
    p.poly(spline([(.5, .66), (.36, .56), (.40, .48), (.5, .54), (.60, .48), (.64, .56)], 6, True), '#B4304A')
    _person(p, .32, 1.34, 1.35, '#7A2F52', '#C9A24A')
    _person(p, .68, 1.34, 1.35, '#2E5A4A', '#4A2A1C')
    q = p.layer()
    q.tree(.885, 1.32, .115, 255, stream('l', 2), w=.018, depth=7)
    q.tree(.115, 1.32, .115, 255, stream('l', 3), w=.018, depth=7)
    p.stamp(q, '#4A6A34')
def _world(p, r):
    p.ring(.5, .85, .30, '#4E7A44', .060, .44)
    [p.leaf(.5 + .30 * math.cos(math.radians(a)), .85 + .44 * math.sin(math.radians(a)), .085, .034, a + 60, '#7FA05A') for a in range(0, 360, 12)]
    _person(p, .5, 1.12, 1.45, '#7A4A8E')
    [p.brush([(.5, .82), (.5 + s * .10, .78), (.5 + s * .17, .68)], .022, .010, '#E3B08A') for s in (-1, 1)]
    [p.disc(x, y, .062, c) for x, y, c in ((.17, .34, '#F2C94C'), (.83, .34, '#C9D6D9'), (.17, 1.36, '#B5562B'), (.83, 1.36, '#8E6A44'))]
def _hermit(p, r):
    p.poly([(.075, 1.50), (.075, 1.25), (.40, 1.10), (.75, 1.22), (.925, 1.12), (.925, 1.50)], '#D9DEDC')
    stars(p, r, 40, 1.05, '#F6E7A8', .004, .010, .09, .91, .25)
    _person(p, .44, 1.32, 1.75, '#6A6A70', '#54545A')
    p.line([(.64, .74), (.68, 1.34)], '#5A3A20', .018)
    p.glow(.72, .70, .22, '#F6D88A', .9)
    p.poly([(.67, .75), (.77, .75), (.79, .65), (.65, .65)], '#FFF3C4')
    p.poly([(.64, .65), (.80, .65), (.72, .58)], '#3A2A1C')
    p.line([(.67, .75), (.77, .75)], '#3A2A1C', .010)
def _death(p, r):
    p.disc(.76, .42, .085, '#E9A84A')
    p.poly(spline([(.28, 1.42), (.30, 1.00), (.42, .78), (.56, .78), (.66, 1.0), (.70, 1.42)], 7), '#17151A')
    p.disc(.49, .68, .075, '#E9E0C4', .090)
    [p.disc(.49 + s * .028, .675, .017, '#17151A', .022) for s in (-1, 1)]
    [p.line([(.47 + k * .014, .725), (.47 + k * .014, .75)], '#17151A', .005) for k in range(4)]
    p.line([(.72, .50), (.62, 1.40)], '#6A4A2C', .018)
    p.brush([(.72, .52), (.52, .42), (.28, .52)], .050, .004, '#B9BCC0')
    [fleuron(p, x, 1.44, .045, '#EFE3C2') for x in (.16, .34, .84)]


for _i, (_n, _nm, _sk, _gr, _sc) in enumerate((('XVIII', 'THE MOON', '#2E4A7A', '#4E6B4A', _moon), ('XVII', 'THE STAR', '#3A6A8E', '#6E8E54', _star),
        ('XIX', 'THE SUN', '#9CC6D9', '#7F9A4E', _sun), ('0', 'THE FOOL', '#E3C05A', '#A9B9A4', _fool),
        ('X', 'THE WHEEL', '#4A3A72', '#4A3A72', _wheel), ('XVI', 'THE TOWER', '#1E1D2C', '#3A3438', _tower),
        ('VI', 'THE LOVERS', '#A9CDDA', '#6E8E54', _lovers), ('XXI', 'THE WORLD', '#6FA0B8', '#6FA0B8', _world),
        ('IX', 'THE HERMIT', '#24304E', '#8E9AA4', _hermit), ('XIII', 'DEATH', '#7A8E9A', '#5E6A4A', _death))):
    CELLS[f'tarot_{_i}'] = (_i * 146, 512, 146, 256, card(_i, _n, _nm, _sk, _gr, _sc))


@cell('tarot_back', 1460, 512, 146, 256)
def _():
    p = Page(146, 256, '#24386B', 5)
    [fleuron(p, .08 + i * .14 + (j % 2) * .07, .06 + j * .115, .050, '#8FA6D0') for i in range(8) for j in range(16)]
    p.round_rect(.02, .02, .98, p.H - .02, .06, '#EFE3C2', .035)
    p.round_rect(.085, .085, .915, p.H - .085, .04, '#EFE3C2', .008)
    return p.final()


def court(suit, rank, red, pts):
    def draw():
        p = Page(146, 256, '#F3EEDF', 5)
        c = '#B3261E' if red else '#1A1A1E'
        pip = lambda x, y, s, up=1: (p.poly([(x, y - s * up), (x + s * .75, y), (x, y + s * up), (x - s * .75, y)],
                c) if suit == 'D' else [p.disc(x - s * .42, y - s * .15 * up, s * .52, c), p.disc(x + s * .42, y - s * .15 * up, s * .52, c),
                p.poly([(x - s * .88, y + s * .10 * up), (x + s * .88, y + s * .10 * up), (x, y + s * 1.05 * up)],
                c)] if suit == 'H' else [p.disc(x - s * .42, y + s * .15 * up, s * .52, c), p.disc(x + s * .42, y + s * .15 * up, s * .52, c),
                p.poly([(x - s * .88, y - s * .05 * up), (x + s * .88, y - s * .05 * up), (x, y - s * 1.05 * up)], c),
                p.poly([(x, y), (x + s * .28, y + s * up), (x - s * .28, y + s * up)], c)])
        H = p.H
        p.text(rank, .13, .15, .17, 'BodoniModa', c)
        pip(.13, .29, .055)
        p.text(rank, .87, H - .15, .17, 'BodoniModa', c, deg=180)
        pip(.87, H - .29, .055, -1)
        [pip(x, y, .11 if len(pts) > 1 else .26, 1 if y < H / 2 + .01 else -1) for x, y in pts]
        p.round_rect(.01, .01, .99, H - .01, .06, '#C9C2AE', .008)
        return p.final()
    return draw


for _i, _a in enumerate((('H', 'Q', True, ((.5, .60), (.5, 1.15))), ('S', 'A', False, ((.5, .877),)),
        ('D', '5', True, ((.32, .42), (.68, .42), (.5, .877), (.32, 1.33), (.68, 1.33))))):
    CELLS[f'card_{_i}'] = (1606 + _i * 146, 512, 146, 256, court(*_a))


# --------------------------------------------------------------------------
# dials, coins, porcelain
# --------------------------------------------------------------------------
def dial(roman, sub, hands, maker):
    def draw():
        p = Page(256, 256, '#F3EEDF', 4)
        p.disc(.5, .5, .5, '#EFE9D8')
        K = '#17161A'
        [p.line([polar(.5, .5, .455, a), polar(.5, .5, .480 if a % 30 else .492, a)], K, .005 if a % 30 else .014) for a in range(0, 360, 6)]
        p.ring(.5, .5, .482, K, .004)
        p.ring(.5, .5, .452, K, .003)
        for i, s in enumerate(('XII', 'I', 'II', 'III', 'IIII', 'V', 'VI', 'VII', 'VIII', 'IX', 'X', 'XI') if roman else ('12', '1', '2', '3', '4',
                '5', '6', '7', '8', '9', '10', '11')):
            a = i * 30 - 90
            x, y = polar(.5, .5, .375, a)
            (sub and i == 6) or p.text(s, x, y, .120 if roman else .125, 'BodoniModa', K, deg=(a + 90) if roman else 0)
        if sub:
            p.disc(.5, .735, .125, '#E6DFCB')
            p.ring(.5, .735, .125, K, .004)
            [p.line([polar(.5, .735, .100, a), polar(.5, .735, .120, a)], K, .004) for a in range(0, 360, 30)]
            p.line([(.5, .735), polar(.5, .735, .10, 200)], K, .006)
        p.text(maker, .5, .325, .044, 'PinyonScript', K)
        for a, L, w in hands: p.brush([polar(.5, .5, .06, a + 180), (.5, .5), polar(.5, .5, L, a)], .010, .006, '#1F2F5A', mid=w)
        p.disc(.5, .5, .022, '#1F2F5A'); return p.final() * (.95 + .06 * noise(256, 256, 90, 4, 3))[..., None]
    return draw


CELLS['watch'] = (0, 768, 256, 256, dial(True, True, ((-60, .24, .030), (90, .36, .022)), 'Chas. Fenn, London'))
CELLS['clock'] = (256, 768, 256, 256, dial(True, False, ((-85, .25, .040), (20, .38, .030)), 'Strand'))


@cell('compass', 512, 768, 256, 256)
def _():
    from draw_artworks import compass
    p = Page(256, 256, 0, 4, 'L')
    p.ring(.5, .5, .485, 255, .008)
    p.ring(.5, .5, .455, 255, .003)
    [p.line([polar(.5, .5, .455, a), polar(.5, .5, .485, a)], 255, .006 if a % 45 else .014) for a in range(0, 360, 5)]
    compass(p, .5, .52, .27)
    [p.text(s, *polar(.5, .5, .405, a), .070, 'IMFellSC', 255) for s, a in (('E', 0), ('S', 90), ('W', 180))]
    return printed(p, 91, tone='#EFE6CC', plate=0, spots=6)


@cell('porcelain', 768, 768, 256, 256)
def _():
    p = Page(256, 256, '#EEF1F1', 4); B, D = '#3A5FA8', '#1F3A7A'
    for dx in (-1, 0, 1):
        for dy in (-1, 0, 1):
            f = lambda a, b: (a + dx, b + dy)
            s = [f(-.05, .50), f(.20, .36), f(.45, .52), f(.70, .64), f(1.05, .50)]
            q = spline(s, 14)
            p.line(q, D, .012)
            for i, (k, a) in enumerate(((6, -70), (13, 100), (20, -120), (27, 60), (34, 80), (41, -80), (48, -50), (54, 110))):
                if k < len(q): p.leaf(q[k][0], q[k][1], .15, .060, a, B, D)
            for x, y, n in ((.25, .16, 8), (.76, .27, 7), (.50, .85, 9), (.98, .82, 7)):
                x, y = f(x, y)
                [p.leaf(x, y, .115, .070, i * 360 / n, '#7F9CD0', B) for i in range(n)]
                [p.leaf(x, y, .070, .045, i * 360 / n + 20, B, D) for i in range(n)]
                p.disc(x, y, .024, D)
            for x, y in ((.06, .27), (.45, .28), (.60, .10), (.92, .08), (.14, .72), (.30, .70), (.72, .92), (.80, .60)):
                p.disc(*f(x, y), .016, B)
                [p.disc(*polar(*f(x, y), .034, a), .008, B) for a in range(0, 360, 60)]
    return p.final()


def struck(kind, words, k):
    """Coin or medal face as grey relief, lit from the upper left."""
    def draw():
        p = Page(256, 256, 0, 4, 'L')
        p.ring(.5, .5, .492, 255, .028)
        [p.disc(*polar(.5, .5, .455, a), .009, 255) for a in range(0, 360, 6)]
        p.arc_text(words, .5, .5, .395, -90, .078, 'Cinzel', 230, .010)
        if kind == 'head': silhouette(p, MAN if k % 2 == 0 else WOMAN, .235, .215, .46, 235, k % 4 > 1)
        elif kind == 'rider':
            [p.brush(q, a, b, 235) for q, a, b in (([(.30, .56), (.50, .54), (.66, .56)], .13, .12), ([(.32, .55), (.24, .42), (.22, .34)], .10, .06),
                    ([(.23, .34), (.16, .39)], .07, .04), ([(.34, .60), (.27, .70), (.33, .76)], .04, .02), ([(.40, .60), (.42, .74)], .04, .02),
                    ([(.62, .60), (.70, .70), (.64, .78)], .05, .02), ([(.56, .60), (.55, .76)], .04, .02),
                    ([(.66, .54), (.75, .60), (.77, .72)], .03, .01), ([(.46, .52), (.45, .40), (.44, .32)], .07, .05),
                    ([(.45, .38), (.34, .36), (.22, .22)], .03, .015))]
            p.disc(.44, .275, .034, 235)
            p.brush([(.20, .80), (.45, .84), (.75, .78)], .02, .02, 200, mid=.06)
        else:
            s = p.layer()
            [s.leaf(*polar(.5, .52, .22, a), .10, .042, a + 100 * d, 240) for d, rr in ((1, range(100, 262, 18)),
                    (-1, range(-82, 82, 18))) for a in rr]
            p.stamp(s, 240)
            p.block('ONE\nCROWN' if k % 2 else 'FOR\nVALOUR', .5, .425, .25, .085, 'Cinzel', 240)
        h = cv2.GaussianBlur(p.array(), (0, 0), 5) * .7 + p.array() * .3
        g = np.roll(h, 3, 0) - np.roll(h, -3, 0) + np.roll(h, 3, 1) - np.roll(h, -3, 1)
        a = np.clip(.62 - g * .55 + h * .10, 0, 1) * (.86 + .2 * noise(1024, 1024, 220, k, 4))
        a = cv2.resize(a.astype(np.float32), (256, 256), interpolation=cv2.INTER_AREA)
        return np.repeat(a[..., None], 3, 2)
    return draw


for _i, _a in enumerate((('head', 'GEORGIVS III DEI GRATIA', 0), ('head', 'VICTORIA DEI GRATIA REGINA', 1), ('rider', 'DECVS ET TVTAMEN', 2),
        ('wreath', 'ANNO REGNI TRICESIMO', 3))):
    CELLS[f'coin_{_i}'] = (1024 + _i * 256, 768, 256, 256, struck(*_a))


# --------------------------------------------------------------------------
# miniatures on ivory, and cut-paper profiles
# --------------------------------------------------------------------------
MINI = (256, 320)
VIEW = (-.74, .74, -1.05, .80)


def sitter(i, yaw, tone, coat, wig, sky, woman=False, uniform=None):
    """A small oval portrait: powdered hair or curls, coat or gown, clouded sky."""
    def draw():
        hd, hc = moved(lambda P: head(P, .85 if woman else 1.05, .90 if woman else 1.0, 0 if woman else .3, 1.0 if woman else 0), yaw=yaw, pitch=1)
        def locks(P):
            d = hair(P, .085 if woman else .055, .07 if woman else .02, .012, 24) + .010 * shag(P, 20)
            if woman:
                d = join(d, join(ell(P, (0, .10, .50), (.30, .34, .20)), ell(P, (0, .45, .20), (.22, .20, .24)), .08), .08)
                [d := join(d, cap(P, (s * .34, .05, -.02), (s * .40, .06, -.50), .07, .05) + .012 * np.sin(P[:, 2] * 40), .02) for s in (-1, 1)]
            else:
                d = join(d, np.min([cap(P, (s * .34, -.02, -.10), (s * .34, .16, -.10), .062) for s in (-1, 1)], 0), .02)
                d = join(d, cap(P, (0, .42, .0), (.0, .50, -.62), .10, .05), .05)
            return d
        hr, _ = moved(locks, yaw=yaw, pitch=1)
        body = (lambda P: torso(P, .46, -.98)) if woman else (lambda P: torso(P, .54, -.96))
        stock = lambda P: join(cap(P, (0, .08, -.62), (0, .10, -.72), .235, .25), ell(P, (0, -.16, -.86), (.13, .11, .16)),
                .05) + .010 * np.sin(P[:, 2] * 50)
        parts = [(hd, hc(skin(tone, '#CF7C68', brow='#7A5A40' if woman else '#4A3424'))), (hr, flat(wig))]
        if woman:
            parts += [(body, flat('#E9C4AC')), (lambda P: np.maximum(body(P) - .026, P[:, 2] + 1.00 - .55 * np.abs(P[:, 0]) ** 1.5), flat(coat)),
                    (lambda P: np.maximum(np.abs(body(P) - .034) - .014,
                    np.abs(P[:, 2] + 1.01 - .55 * np.abs(P[:, 0]) ** 1.5 + .016 * np.sin(P[:, 0] * 50)) - .050), flat('#F3EEE2'))]
        else:
            parts += [(body, flat(coat)), (stock, flat('#F3EEE2')),
                    (lambda P: np.min([ell(P, (s * .16, -.30, -1.0 - k * .13), (.024,) * 3) for s in (-1, 1) for k in range(2)], 0), flat('#D9B25A'))]
            if uniform:
                parts += [(lambda P: np.minimum(cap(P, (-.20, -.17, -.74), (-.12, -.30, -1.4), .075),
                        cap(P, (.20, -.17, -.74), (.12, -.30, -1.4), .075)), flat(uniform)),
                        (lambda P: np.min([ell(P, (s * .56, .12, -.80), (.15, .13, .040)) for s in (-1, 1)], 0), flat('#D9B25A'))]
        lit, cov = model(parts, MINI, VIEW, (-.45, -.78, .46), .20, 8.0, .55)
        X, Y = canvas(MINI)
        n = noise(*X.shape, 190, i, 4)
        wall = lay(np.ones((*X.shape, 3), np.float32) * col(sky), col('#F1E6D2'), n * .55 * smooth(1.25 - Y, 0, 1.0))
        a = wall * (1 - cov[..., None]) + np.clip(lit, 0, 1.1) ** .80 * cov[..., None]
        r = np.random.default_rng(i)
        a = a * (1 + r.normal(0, .035, X.shape)[..., None])
        return np.clip(cv2.resize(a.astype(np.float32), MINI, interpolation=cv2.INTER_AREA), 0, 1)
    return draw


def shade(i, pts, flip, ground, ink='#17130F', bronze=False):
    """Cut-paper profile, perhaps touched with bronze."""
    def draw():
        p = Page(*MINI, ground, 3); s = p.layer(); silhouette(s, pts, .14, .165, .74, 255, flip); s.rect(0, 1.09, 1, 1.25, 0); p.stamp(s, ink)
        if i % 2:
            q = p.layer()
            q.brush([(.30, .90), (.50, 1.0), (.72, .93)], .02, .02, 255, mid=.05)
            p.stamp(q, blend(ink, '#8A7A5E', .4), .8, inside=s)
        if bronze:
            q = p.layer()
            [q.line(spline([(.36 + k * .035, .22 + abs(k - 5) * .012), (.42 + k * .030, .34), (.46 + k * .028, .46)], 6), 255,
                    .005) for k in range(9)]
            p.stamp(q, GILT, .7, inside=s)
        return p.final() * (.90 + .12 * noise(MINI[1], MINI[0], 130, i, 3))[..., None]
    return draw


_minis = [sitter(0, 24, '#E3B79C', '#24386B', '#D9D3C6', '#9FB4C4', uniform='#C9C2AE'), sitter(1, -22, '#EBC6B0', '#EDE6DA', '#6A4630', '#A9BBC4',
        True), shade(2, MAN, False, '#EFE5CC'), sitter(3, -28, '#DDA886', '#A8332A', '#4A3222', '#8FA3AE', uniform='#24386B'),
        sitter(4, 20, '#EDCBB6', '#7FA0C0', '#C9B48A', '#B4BFBE', True), shade(5, WOMAN, True, '#F1E8D2', bronze=True),
        sitter(6, 30, '#D9A684', '#2A2622', '#E0DACD', '#8E8472'), sitter(7, 26, '#E6BDA2', '#C98A9A', '#D6CFC0', '#A3B2B4', True),
          shade(8, WOMAN, False, '#E9DCC0'), sitter(9, -20, '#D7A07C', '#3E5A40', '#6A4A30', '#A39A84'), shade(10, MAN, True, '#F3EAD6', bronze=True),
          sitter(11, -30, '#E9C2A8', '#5A3A6A', '#3A2618', '#98A8B2', True), sitter(12, 18, '#D9A98A', '#1E1C22', '#B9B2A4', '#7A7466'),
          shade(13, WOMAN, True, '#EFE3C8'), sitter(14, 34, '#E0B092', '#8E5A2C', '#8A5A34', '#9FB0B2'),
          sitter(15, -24, '#EDC8B2', '#F1ECE0', '#8E5A34', '#8FA8B8', True)]
for _i, _f in enumerate(_minis):
    CELLS[f'miniature_{_i}'] = (_i % 8 * 256, 1024 + _i // 8 * 320, *MINI, _f)


# --------------------------------------------------------------------------
# toy theatre, tickets, labels
# --------------------------------------------------------------------------
@cell('theatre_front', 0, 1664, 512, 384)
def _():
    p = Page(512, 384, '#7A1E22', 3)
    H = p.H
    [p.brush([(x, .14), (x + .004 * math.sin(x * 40), .40), (x, .66)], .020, .020, '#5A1216' if i % 2 else '#A83034') for i,
            x in enumerate(np.linspace(.13, .87, 38))]
    for sx in (0, 1):
        X = lambda v: v if sx == 0 else 1 - v
        p.poly([(X(0), .10), (X(.13), .10), (X(.13), H), (X(0), H)], '#D9C08A')
        p.poly([(X(.025), .16), (X(.105), .16), (X(.105), H - .05), (X(.025), H - .05)], '#2E5A6A')
        p.rect(min(X(.045), X(.085)), .20, max(X(.045), X(.085)), H - .09, GILT)
        [p.ring(X(.065), .25 + k * .075, .013, '#5A2A1E', .004) for k in range(5)]
        p.disc(X(.065), .135, .032, GILT)
        p.disc(X(.065), .135, .018, '#C23B2C')
    p.poly([(0, .13), (0, .055), (.30, .055), (.36, .015), (.64, .015), (.70, .055), (1, .055), (1, .13)], '#E3CC98')
    p.poly([(.02, .115), (.02, .070), (.98, .070), (.98, .115)], '#A8332A')
    p.disc(.5, .070, .060, '#E3CC98')
    p.disc(.5, .070, .048, '#2E5A6A')
    silhouette(p, WOMAN, .470, .030, .062, '#F1E6CB')
    [p.block(s, x, .076, .26, .034, 'PlayfairSC', '#F6E7B8') for s, x in (('THEATRE', .25), ('ROYAL', .75))]
    for i in range(9):
        x = .17 + i * .0825
        p.poly(spline([(x - .042, .130), (x - .030, .185), (x, .205), (x + .030, .185), (x + .042, .130)], 5), '#A83034')
        p.line(spline([(x - .042, .165), (x - .030, .192), (x, .210), (x + .030, .192), (x + .042, .165)], 5), GILT, .006)
    p.rect(.13, H - .075, .87, H, '#D9C08A')
    [p.disc(.165 + i * .0745, H - .045, .016, '#C23B2C' if i % 2 else '#2E5A6A') for i in range(10)]
    [p.poly([(.160 + i * .0745, H - .080), (.185 + i * .0745, H - .080), (.180 + i * .0745, H - .105), (.165 + i * .0745, H - .105)],
            GILT) for i in range(10)]
    return p.final()


@cell('theatre_back', 512, 1664, 384, 256)
def _():
    p = Page(384, 256, '#8FB4C4', 3)
    p.grad([(0, '#3E6A94'), (.6, '#E3C79A'), (1, '#F0D8A8')])
    p.disc(.68, .22, .055, '#F6ECC4')
    p.poly(spline([(0, .42), (.2, .34), (.42, .40), (.66, .31), (1, .40)], 8) + [(1, .667), (0, .667)], '#7A93A0')
    p.poly([(.20, .47), (.20, .27), (.225, .27), (.225, .30), (.25, .30), (.25, .22), (.30, .22), (.30, .30), (.36, .30), (.36, .25), (.40, .25),
            (.40, .47)], '#A8A290')
    [p.poly([(x - .034, y), (x, y - .085), (x + .034, y)], '#A8432A') for x, y in ((.275, .22), (.38, .25), (.21, .27))]
    [p.rect(x, y, x + .014, y + .024, '#3A3428') for x, y in ((.268, .25), (.374, .29), (.31, .34), (.24, .36))]
    p.poly(spline([(0, .50), (.3, .44), (.6, .49), (1, .43)], 8) + [(1, .667), (0, .667)], '#6E8E4E')
    p.brush([(.30, .46), (.44, .52), (.40, .60), (.56, .68)], .010, .10, '#D9BF8A')
    [p.leaf(x, .52 + .02 * (i % 3), .13, .07, -90, c) for i, (x, c) in enumerate(((.06, '#3E5F34'), (.13, '#4E7240'), (.88, '#3E5F34'),
            (.95, '#4E7240'), (.80, '#5A7F48')))]
    return p.final()


def wing(i):
    def draw():
        p = Page(96, 256, '#6E8E9A', 4); p.grad([(0, '#5E86A0'), (1, '#C9BE92')]); r = stream('wing', i); H = p.H
        if i % 2 == 0:
            p.brush([(.40, H), (.46, 1.6), (.40, .7)], .22, .10, '#5A3F28')
            [p.leaf(.42 + r.uniform(-.15, .25), r.uniform(.25, 1.45), r.uniform(.25, .45), .20, r.uniform(-160, 20),
                    r.choice(['#2F5234', '#3F6B3E', '#567F48', '#24402A'])) for _ in range(70)]
        else:
            p.rect(.14, .30, .74, H, '#C9BFA6')
            p.rect(.56, .30, .74, H, '#9A8F78')
            p.rect(.06, .20, .84, .34, '#E3D9BE')
            p.rect(.06, H - .16, .84, H, '#E3D9BE')
            [p.line([(x, .36), (x, H - .18)], '#8A7F68', .016) for x in (.26, .38, .50)]
            [p.leaf(.2 + r.uniform(-.1, .4), .5 + k * .11, .20, .12, r.uniform(-60, 120), '#3F6B3E') for k in range(12)]
        return p.final()
    return draw


for _i in range(4): CELLS[f'wing_{_i}'] = (896 + _i * 96, 1664, 96, 256, wing(_i))


@cell('label', 1280, 1664, 256, 256)
def _():
    p = Page(256, 256, '#7A1620', 4)
    p.disc(.5, .5, .5, '#8E1B26')
    p.ring(.5, .5, .465, GILT, .010)
    p.ring(.5, .5, .20, GILT, .006)
    p.arc_text('LANTERN STREET RECORDS', .5, .5, .385, -90, .070, 'Limelight', GILT, .004)
    p.text('RAIN ON THE ROOF', .5, .745, .062, 'Federo', '#F1E6CB')
    p.text('Fox-trot', .5, .815, .048, 'LibreCaslonItalic', '#F1E6CB')
    p.disc(.5, .5, .030, '#0B0B0C')
    return p.final()


def ticket(i, lines, ink='#2A2018'):
    def draw():
        p = Page(256, 128, '#F1E9D4', 4); p.rect(.020, .020, .980, .480, ink, .006); y = .075
        for s, f, z in lines: y = p.block(s, .5, y, .86, z, f, ink, 1.08) + .010
        return p.final() * (.94 + .08 * noise(128, 256, 50, i, 3))[..., None]
    return draw


for _i, _l in enumerate(([('First Edition', 'LibreCaslonItalic', .13), ('ONE OF 250 COPIES', 'LibreCaslonText', .055), ('£ 850', 'PlayfairSC', .15)],
        [('Hand-coloured', 'LibreCaslonItalic', .12), ('ENGRAVING, c. 1760', 'LibreCaslonText', .065), ('£ 420', 'PlayfairSC', .15)],
        [('Please ring', 'LibreCaslonItalic', .15), ('FOR ATTENTION', 'LibreCaslonText', .075)],
        [('CLOSED', 'PlayfairSC', .17), ('Happy Christmas', 'LibreCaslonItalic', .13)])):
    CELLS[f'ticket_{_i}'] = (1536 + _i % 2 * 256, 1664 + _i // 2 * 128, 256, 128, ticket(_i, _l))


# --------------------------------------------------------------------------
# spines
# --------------------------------------------------------------------------
SW, SH = 64, 512
LEATHER = [('BOSWELL', 'LIFE OF\nJOHNSON'), ('GIBBON', 'DECLINE\nAND FALL'), ('POPE', 'WORKS'), ('MILTON', 'POETICAL\nWORKS'), ('SWIFT', 'WORKS'),
        ('HUME', 'HISTORY OF\nENGLAND'), ('COOK', 'VOYAGES'), ('PLUTARCH', 'LIVES'), ('HOMER', 'ILIAD'), ('VIRGIL', 'OPERA'),
        ('JOHNSON', 'DICTIONARY'), ('EVELYN', 'SYLVA'), ('PEPYS', 'DIARY'), ('STERNE', 'TRISTRAM\nSHANDY'), ('BURNS', 'POEMS'),
        ('SCOTT', 'WAVERLEY\nNOVELS'), ('BYRON', 'WORKS'), ('ADDISON', 'THE\nSPECTATOR'), ('FIELDING', 'TOM JONES'), ('PENNANT', 'LONDON'),
        ('STOW', 'SURVEY'), ('WHITE', 'SELBORNE'), ('BEWICK', 'BIRDS'), ('BURTON', 'ANATOMY'), ('LAMB', 'ELIA'), ('GOLDSMITH', 'WORKS'),
        ('WALTON', 'ANGLER'), ('BACON', 'ESSAYS'), ('HOLY BIBLE', ''), ('COMMON\nPRAYER', ''), ('HORACE', 'OPERA'), ('RACINE', 'THEATRE')]
CLOTH = [('BLEAK\nHOUSE', 'DICKENS'), ('EMMA', 'AUSTEN'), ('SHE', 'HAGGARD'), ('ESMOND', 'THACKERAY'), ('KIM', 'KIPLING'),
        ('MIDDLE-\nMARCH', 'ELIOT'), ('THE\nMOONSTONE', 'COLLINS'), ('WALDEN', 'THOREAU'), ('EREWHON', 'BUTLER'), ('OUR\nVILLAGE', 'MITFORD'),
        ('LAVENGRO', 'BORROW'), ('CRANFORD', 'GASKELL'), ('THE\nWARDEN', 'TROLLOPE'), ('POEMS', 'TENNYSON'), ('MARMION', 'SCOTT'),
        ('OLD\nLONDON', 'BESANT'), ('THE HOLLY\nTREE', 'DICKENS'), ('LORNA\nDOONE', 'BLACKMORE'), ('UNDER\nTHE LAMP', 'FENN'),
        ('PETER\nIBBETSON', 'DU MAURIER'), ('TRILBY', 'DU MAURIER'), ('BEAU\nBROCADE', 'ORCZY'), ('ROMOLA', 'ELIOT'), ('THE\nTHAMES', 'LEYLAND'),
        ('LYRICS', 'HOUSMAN'), ('IDYLLS', 'TENNYSON'), ('BEVIS', 'JEFFERIES'), ('SYLVIE\n& BRUNO', 'CARROLL'), ('GOBLIN\nMARKET', 'ROSSETTI'),
        ('FAIRY\nTALES', 'GRIMM'), ('ENGLISH\nMUSIC', 'NAGEL'), ('SEA\nDRIFT', 'WHITMAN')]
MODERN = ['THE WAVES', 'A PASSAGE TO INDIA', 'BRIGHTON ROCK', 'DECLINE AND FALL', 'THE THIRD MAN', 'EMPIRE OF THE SUN', 'THE SEA, THE SEA',
        'WATERLAND', 'MIDNIGHT’S CHILDREN', 'POSSESSION', 'THE REMAINS OF THE DAY', 'LONDON FIELDS', 'HAWKSMOOR', 'UNDER THE NET', 'LUCKY JIM',
        'THE COLLECTOR', 'KLARA AND THE SUN', '84, CHARING CROSS ROAD', 'NIGHT AND DAY', 'PRUFROCK', 'THE HOURS', 'COLLECTED POEMS',
          'THE LONELY LONDONERS', 'SWEET THURSDAY', 'ORLANDO', 'THE GOOD SOLDIER', 'NIGHTS AT THE CIRCUS', 'GRAND HOTEL', 'THE BELL', 'ARIEL',
          'NORTH', 'CROW', 'LOLLY WILLOWES', 'THE HEAT OF THE DAY', 'A BUYER’S MARKET', 'THE SLAVES OF SOLITUDE', 'HANGOVER SQUARE', 'REBECCA',
          'THE GO-BETWEEN', 'PARADE’S END', 'NOSTROMO', 'KIM', 'HOWARDS END', 'VILE BODIES', 'PNIN', 'STONER', 'JACOB’S ROOM', 'THE WASTE LAND',
          'HIGH WINDOWS', 'THE RAINBOW', 'AUSTERLITZ', 'WOLF HALL', 'ATONEMENT', 'THE LINE OF BEAUTY']
CHILD = ['ALICE', 'TREASURE ISLAND', 'THE LAMPLIGHTER', 'NONSENSE SONGS', 'FAIRY TALES', 'PETER PAN', 'BLACK BEAUTY', 'THE SNOW QUEEN', 'KIDNAPPED',
        'HEIDI']


def _spine(i):
    """(ink, label, tone) stencils of one spine; page unit = spine width, height 8."""
    ink, lab = Page(SW, SH, 0, 4, 'L'), Page(SW, SH, 0, 4, 'L')
    r = stream('spine', i)
    tone = np.full((SH, SW), .5, np.float32)
    Y = (np.arange(SH) + .5) / SH
    if i < 32:
        a, t = LEATHER[i]; e = [0] + [b * 8 for b in BANDS] + [8.0]
        for b in e[1:-1]:
            [ink.rect(0, b + d - .018, 1, b + d + .018, 255) for d in (-.17, .17)]
            (i % 3 == 0) and [ink.disc(.05 + k * .10, b, .022, 255) for k in range(10)]
            tone += (np.exp(-((Y - b / 8) / .006) ** 2) * .16 - np.exp(-((np.abs(Y - b / 8) - .015) / .008) ** 2) * .20)[:, None]
        [ink.rect(0, y - .02, 1, y + .02, 255) for y in (.12, .22, 7.72, 7.86)]
        (i % 2) and [ink.star(.05 + k * .1, 7.79, .05, 255, 4, .3) for k in range(10)]
        for k in range(6):
            y0, y1 = e[k] + .22, e[k + 1] - .22; m = (y0 + y1) / 2
            if k == 1:
                (i % 4 != 3) and lab.rect(0, y0, 1, y1, 255)
                [ink.rect(0, y, 1, y + .022, 255) for y in (y0 + .04, y1 - .06)]
                s = (a + ('\n' + t if t else '')).split('\n')
                z = min(.30, (y1 - y0 - .24) / len(s))
                y = m - z * len(s) / 2 + z * .1
                [ink.block(q, .5, y + j * z, .84, z * .86, 'LibreCaslonText', 255) for j, q in enumerate(s)]
            elif k == 3 and i % 3 != 1:
                (i % 2 == 0) and lab.rect(0, m - .30, 1, m + .30, 255)
                ink.text(str(r.randint(1, 8)), .5, m, .42, 'LibreCaslonText', 255)
                [ink.rect(0, y, 1, y + .022, 255) for y in (m - .27, m + .25)]
            elif i % 5 != 4:
                [fleuron(ink, .5, m, .30, 255, 45 * (i % 2)), (i % 3 == 1) and [ink.leaf(x, y, .20, .09, d, 255) for x, y,
                        d in ((.06, y0 + .08, 45), (.94, y0 + .08, 135), (.06, y1 - .08, -45), (.94, y1 - .08, -135))]]
        tone += (noise(SH, SW, 40, i, 4) - .5) * .30
    elif i < 64:
        t, a = CLOTH[i - 32]
        y = .55 + .3 * (i % 3)
        [ink.rect(.04, v, .96, v + w, 255) for v, w in ((.16, .05), (.27, .02), (7.66, .02), (7.74, .05))]
        z = .40 if '\n' not in t else .34
        for q in t.split('\n'):
            ink.block(q, .5, y, .88, z, ('PlayfairSC', 'Goudy1911', 'Cinzel', 'Federo', 'LibreCaslonText')[i % 5], 255)
            y += z * .95
        ink.rect(.32, y + .12, .68, y + .145, 255); ink.block(a, .5, y + .26, .80, .20, 'LibreCaslonText', 255); m = 4.3 + .4 * (i % 3); k = i % 8
        if k == 0: fleuron(ink, .5, m, .34, 255, 45); fleuron(ink, .5, m, .20, 0)
        elif k == 1:
            [ink.leaf(.5, m + .9 - j * .28, .42, .16, -90 + s * 48, 255) for j in range(6) for s in (-1, 1)]
            ink.rect(.485, m - .8, .515, m + 1.2, 255)
        elif k == 2: lamp_post(ink, .5, m + 1.2, 2.3, 255)
        elif k == 3: [ink.disc(.5, m + j * .32, .10 - abs(j) * .012, 255) for j in range(-4, 5)]
        elif k == 4: ink.star(.5, m, .34, 255, 8, .45); ink.star(.5, m - .75, .14, 255); ink.star(.5, m + .75, .14, 255)
        elif k == 5: s = ink.layer(); s.tree(.5, m + 1.1, .55, 255, stream(i), w=.10, depth=7); ink.stamp(s, 255)
        ink.block(('Lantern & Co', 'Hale & Son', 'Fenn & Marsh', 'Strand Press')[i % 4], .5, 7.36, .86, .16, 'LibreCaslonText', 255)
        tone += ((noise(SH, SW, 9, i, 2) - .5) * .10 + (noise(SH, SW, 90, i + 9, 2) - .5) * .16)
    else:
        t = (MODERN + CHILD)[i - 64]
        k = i % 4
        y0, y1 = .45, 5.6
        f = ('ArimoB', 'LibreBaskervilleB', 'Oswald', 'Limelight', 'BodoniModa', 'Federo', 'PlayfairSC')[i % 7]
        if k == 1: lab.rect(0, 0, 1, 1.7, 255)
        elif k == 2: lab.rect(0, 5.9, 1, 8, 255)
        elif k == 3: lab.rect(0, .3, 1, 5.75, 255)
        q = Page(int(SH * .70), SW, 0, 4, 'L')
        q.block(t, .5, .02, .94, .145, f, 255)
        w = np.rot90(np.asarray(q.im), -1)
        z = ink.array()
        y = int(y0 / 8 * z.shape[0])
        w = cv2.resize(w, (z.shape[1], min(w.shape[0], z.shape[0] - y)), interpolation=cv2.INTER_AREA)
        z[y:y + w.shape[0]] = np.maximum(z[y:y + w.shape[0]], w / 255.)
        ink.put(z)
        ink.block(('Lantern', 'Quill', 'Heron', 'Strand')[i % 4], .5, 7.30, .80, .24, 'LibreBaskerville', 255)
        (ink.disc(.5, 6.75, .22, 255), ink.disc(.5, 6.75, .15, 0)) if i % 3 == 0 else (ink.star(.5, 6.75, .24, 255, 6,
                .5) if i % 3 == 1 else fleuron(ink, .5, 6.75, .24, 255))
        tone += (noise(SH, SW, 120, i, 2) - .5) * .06
    u = np.abs(np.linspace(-1, 1, SW)); tone -= (smooth(u, .75, 1.0) * .10)[None]; tone[:6] += .12; tone[-6:] += .10
    return [cv2.resize(p.array().astype(np.float32), (SW, SH), interpolation=cv2.INTER_AREA) for p in (ink, lab)] + [np.clip(tone, 0, 1)]


def spines():
    a = np.zeros((4 * SH, 32 * SW, 3), np.float32); a[..., 2] = .5
    for i in range(128): y, x = i // 32 * SH, i % 32 * SW; a[y:y + SH, x:x + SW] = np.stack(_spine(i), -1)
    return a


def main():
    sheet = np.zeros((SIZE[1], SIZE[0], 3), np.float32)
    for name, (x, y, w, h, fn) in CELLS.items(): sheet[y:y + h, x:x + w] = fn()
    save_sheet('ephemera.jpg', sheet, 92); save_sheet('spines.png', spines())
    save_index('ephemera.json', dict(size=SIZE, bands=BANDS, cells={k: [v[0], v[1], v[0] + v[2], v[1] + v[3]] for k, v in CELLS.items()}))


if __name__ == '__main__':
    main()
