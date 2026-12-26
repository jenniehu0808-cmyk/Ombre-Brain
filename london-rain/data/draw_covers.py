"""Sixty-four invented book covers for the shop windows of Cecil Court.

Run with a plain Python that has Pillow, numpy, scipy and OpenCV:
    python data/draw_covers.py            writes covers.jpg and covers.json

The titles are real books that suit the street; every design is original and
drawn here from scratch. Sheet: 8 columns by 8 rows of 256 x 384 pixels, cover
0 at the top left, counted along the rows.
"""
import math

import numpy as np
from scipy.spatial import Voronoi

from draw_tools import GILT, Page, blend, mirror, noise, polar, save_index, save_sheet, smooth, spline, stream

COLS, ROWS, W, H = 8, 8, 256, 384
CREAM, BLACK, RED = '#F1E6CB', '#15130F', '#A8281E'
COVERS = []


def cover(title, author, kind, board):
    """Register a design. kind: cloth (stamped binding), leather, paper or jacket."""
    def register(fn):
        COVERS.append(dict(title=title, author=author, kind=kind, board=board, draw=fn))
        return fn
    return register


# --------------------------------------------------------------------------
# small motifs
# --------------------------------------------------------------------------
MAN = [(.30, .10), (.235, .20), (.222, .30), (.24, .345), (.195, .42), (.140, .49), (.175, .525), (.205, .54), (.185, .575),
       (.205, .60), (.195, .625), (.222, .655), (.205, .70), (.235, .745), (.33, .765), (.375, .80), (.33, .87), (.30, .95),
       (.22, 1.08), (.17, 1.25), (.92, 1.25), (.86, 1.08), (.74, .95), (.66, .86), (.70, .78), (.645, .72), (.72, .60),
       (.765, .42), (.73, .22), (.60, .08), (.45, .03)]
WOMAN = [(.31, .13), (.255, .22), (.245, .31), (.258, .35), (.222, .42), (.175, .475), (.205, .51), (.228, .525), (.208, .56),
         (.226, .585), (.215, .61), (.24, .64), (.228, .68), (.26, .725), (.36, .745), (.40, .79), (.385, .90), (.33, .99),
         (.20, 1.10), (.19, 1.25), (.80, 1.25), (.76, 1.08), (.62, .97), (.565, .88), (.575, .74), (.66, .66), (.80, .60),
         (.88, .47), (.84, .33), (.74, .28), (.66, .15), (.50, .05)]


def silhouette(p, pts, x, y, s, fill, flip=False):
    """Cut-paper profile, facing left; (x, y) is the top left corner."""
    q = [((1 - a if flip else a) * s + x, b * s + y) for a, b in spline(pts, 6, closed=True)]
    p.poly(q, fill)


def cat(p, x, y, s, fill, pose='sit', flip=False):
    """Cat in silhouette sitting, walking or curled on the point (x, y)."""
    f = -1 if flip else 1
    P = lambda *q: [(x + f * a * s, y - b * s) for a, b in q]
    if pose == 'sit':
        p.poly(spline(P((-.26, 0), (-.30, .28), (-.17, .60), (-.02, .74), (.12, .62), (.16, .30), (.13, 0)), 6), fill)
        hx, hy, hr = -.03, .88, .185
        p.brush(P((-.22, .05), (-.52, .06), (-.62, .30), (-.50, .46)), .085 * s, .04 * s, fill)
    elif pose == 'walk':
        p.poly(spline(P((-.62, .30), (-.55, .52), (-.1, .56), (.36, .54), (.44, .38), (.1, .30)), 6), fill)
        for a, b in ((-.55, -.60), (-.42, -.36), (.18, .10), (.33, .40)):
            p.brush(P((a, .40), ((a + b) / 2, .2), (b, 0)), .13 * s, .07 * s, fill)
        hx, hy, hr = .55, .68, .17
        p.brush(P((-.58, .44), (-.82, .62), (-.80, .92), (-.68, .98)), .08 * s, .04 * s, fill)
    else:
        p.poly(spline(P((-.56, 0), (-.60, .22), (-.32, .42), (.10, .44), (.42, .28), (.48, 0)), 6), fill)
        hx, hy, hr = .40, .28, .17
        p.brush(P((-.5, .04), (-.1, -.03), (.3, .03)), .1 * s, .05 * s, fill)
    p.disc(x + f * hx * s, y - hy * s, hr * s, fill, hr * s * .9)
    for e in (-1, 1):
        ex = hx + e * hr * .58
        p.poly(P((ex - hr * .42, hy + hr * .55), (ex + e * hr * .22, hy + hr * 1.55), (ex + hr * .42, hy + hr * .5)), fill)


def ship(p, x, y, s, fill, masts=3, sails=True, tilt=0.0):
    """Square-rigged ship; (x, y) is the middle of the waterline."""
    c, n = math.cos(math.radians(tilt)), math.sin(math.radians(tilt))
    P = lambda q: [(x + (a * c - b * n) * s, y - (a * n + b * c) * s) for a, b in q]
    p.poly(P([(-.52, .18), (-.42, 0), (.38, 0), (.52, .16), (.70, .27), (.40, .13), (-.36, .12), (-.40, .20)]), fill)
    for i in range(masts):
        mx = -.30 + .60 * i / max(1, masts - 1); h = (.80, .98, .74)[i % 3]
        p.line(P([(mx, .1), (mx, h)]), fill, .016 * s)
        if sails:
            for k, (z0, z1, wd) in enumerate(((.20, .42, .15), (.45, .64, .12), (.67, .80, .08))):
                if z1 < h: p.poly(P(spline([(mx - wd, z0), (mx - wd * .8, z1), (mx + wd * .8, z1), (mx + wd, z0), (mx + .02, z0 + .05)], 4)), fill)
        p.line(P([(mx, h - .05), (mx + (.45 if i == masts - 1 else .28), .14)]), fill, .006 * s)
        p.line(P([(mx, h - .05), (mx - .28, .14)]), fill, .006 * s)


def lamp_post(p, x, y, h, fill, light=None):
    """Street gas lamp standing on (x, y)."""
    p.brush([(x, y), (x, y - h * .74)], h * .045, h * .024, fill, curved=False)
    p.rect(x - h * .045, y - h * .07, x + h * .045, y, fill); p.rect(x - h * .03, y - h * .34, x + h * .03, y - h * .32, fill)
    p.line([(x - h * .10, y - h * .66), (x + h * .10, y - h * .66)], fill, h * .014)
    a, b = y - h * .74, y - h * .92
    p.poly([(x - h * .045, a), (x + h * .045, a), (x + h * .085, b), (x - h * .085, b)], light or fill)
    for q in (((x - h * .045, a), (x - h * .085, b)), ((x + h * .045, a), (x + h * .085, b)), ((x - h * .085, b), (x + h * .085, b)),
            ((x - h * .045, a), (x + h * .045, a))):
        p.line(q, fill, h * .012)
    p.poly([(x - h * .10, b), (x + h * .10, b), (x + h * .035, y - h * .985), (x - h * .035, y - h * .985)], fill)
    p.disc(x, y - h * .995, h * .018, fill)


def holly(p, x, y, s, deg, leaf='#2E5B34', vein='#7FA06A', berry=None):
    """One spiny leaf, with berries at its foot when a colour is given."""
    n = 5; pts = []
    for side in (1, -1):
        row = []
        for i in range(n + 1):
            t = i / n; w = math.sin(math.pi * min(1, t * .92 + .04)) * .24
            row.append((t, side * w))
            if i < n: row.append((t + .5 / n, side * max(.02, w * .62 + .03)))
        pts += row if side == 1 else row[::-1]
    c, d = math.cos(math.radians(deg)), math.sin(math.radians(deg))
    p.poly([(x + (a * c - b * d) * s, y + (a * d + b * c) * s) for a, b in pts], leaf)
    p.line([(x, y), (x + .96 * s * c, y + .96 * s * d)], vein, max(.002, s * .03))
    if berry:
        for a in (0, 120, 240):
            bx, by = polar(x, y, s * .09, a + deg); p.disc(bx, by, s * .085, berry)


def birds(p, pts, s, fill):
    for x, y in pts:
        p.brush([(x - s, y - s * .35), (x - s * .4, y - s * .45), (x, y)], .001, s * .22, fill)
        p.brush([(x + s, y - s * .42), (x + s * .45, y - s * .5), (x, y)], .001, s * .22, fill)


def fleuron(p, x, y, s, fill, deg=0):
    """Printer's flower: four petals and dots."""
    for k in range(4):
        p.leaf(x, y, s, s * .52, deg + 45 + k * 90, fill)
        px, py = polar(x, y, s * .8, deg + k * 90); p.disc(px, py, s * .12, fill)


def gilt_border(p, col=GILT, inset=.055, gap=.028, corner=.07):
    """Triple rule with corner flowers, as stamped on a Victorian binding."""
    p.frame(inset, col, .006); p.frame(inset + gap, col, .003)
    for x in (inset + gap + corner * .55, 1 - inset - gap - corner * .55):
        for y in (inset + gap + corner * .55, p.H - inset - gap - corner * .55):
            fleuron(p, x, y, corner * .5, col)


def stars(p, r, n, y1, fill, lo=.002, hi=.006, x0=0.0, x1=1.0, y0=0.0):
    for _ in range(n):
        p.disc(r.uniform(x0, x1), r.uniform(y0, y1), r.uniform(lo, hi) * r.random() ** .5, fill)


def snow(p, r, n, col=CREAM):
    s = p.layer()
    for _ in range(n):
        s.disc(r.random(), r.uniform(0, p.H), r.uniform(.002, .009), int(r.uniform(90, 255)))
    p.stamp(s, col, 1, .0012)


# --------------------------------------------------------------------------
# the covers, row by row
# --------------------------------------------------------------------------
@cover('Alice’s Adventures in Wonderland', 'Lewis Carroll', 'jacket', '#1F4B50')
def _(p, r):
    p.grad([(0, '#17393F'), (.62, '#2F6A6B'), (1, '#1C4448')])
    vy = .93
    for i in range(9):
        y0, y1 = vy + .57 * (i / 9) ** 1.7, vy + .57 * ((i + 1) / 9) ** 1.7
        for j in range(-7, 7):
            if (i + j) % 2: continue
            q = lambda jj, y: (.5 + jj * (y - vy + .055) * .33, y)
            p.poly([q(j, y0), q(j + 1, y0), q(j + 1, y1), q(j, y1)], CREAM)
    p.glow(.5, .90, .30, '#F6D489', .85)
    p.poly(spline([(.435, .955), (.435, .80), (.5, .735), (.565, .80), (.565, .955)], 6), '#6E2318')
    p.poly(spline([(.45, .955), (.45, .805), (.5, .755), (.55, .805), (.55, .955)], 6), '#F8D98E')
    p.line([(.5, 0), (.5, .075)], GILT, .006); p.ring(.5, .125, .05, GILT, .014); p.ring(.5, .125, .022, GILT, .006)
    p.line([(.5, .175), (.5, .315)], GILT, .016); p.rect(.5, .265, .545, .28, GILT); p.rect(.5, .295, .555, .312, GILT)
    y = p.block('ALICE’S', .5, .37, .8, .15, 'Goudy1911', CREAM, 1.0)
    y = p.block('ADVENTURES', .5, y - .005, .8, .105, 'Goudy1911', CREAM, 1.0)
    y = p.block('IN WONDERLAND', .5, y, .8, .078, 'Goudy1911', '#E8BE63', 1.0)
    p.rect(0, 1.395, 1, 1.5, '#17393F'); p.text('LEWIS CARROLL', .5, 1.447, .050, 'Goudy1911', CREAM, track=.012)


@cover('Through the Looking-Glass', 'Lewis Carroll', 'jacket', '#25335A')
def _(p, r):
    p.rect(0, 0, 1, .75, '#25335A'); p.rect(0, .75, 1, 1.5, '#C3CAD8')
    for i, x in enumerate((.17, .39, .61, .83)):
        for up in (1, -1):
            c = ('#E9E2CE' if i % 2 == 0 else '#B7394A') if up == 1 else ('#25335A' if i % 2 == 0 else '#B7394A')
            Y = lambda v: .75 - up * v
            p.poly([(x - .075, Y(.012)), (x + .075, Y(.012)), (x + .06, Y(.045)), (x + .026, Y(.075)), (x + .018, Y(.15)), (x + .04, Y(.165)),
                    (x - .04, Y(.165)), (x - .018, Y(.15)), (x - .026, Y(.075)), (x - .06, Y(.045))], c)
            p.disc(x, Y(.205), .042, c)
            if i in (1, 2):
                p.line([(x, Y(.24)), (x, Y(.30))], c, .012); p.line([(x - .022, Y(.275)), (x + .022, Y(.275))], c, .012)
    p.rect(0, .744, 1, .756, GILT)
    for ln, y, s in (('THROUGH', .12, .118), ('THE LOOKING', .235, .100), ('GLASS', .35, .125)):
        p.text(ln, .5, y, s, 'PlayfairSC', CREAM); p.text(ln, .5, 1.5 - y, s, 'PlayfairSC', '#25335A', flip=True)
    p.text('Lewis Carroll', .5, .045, .044, 'LibreCaslonItalic', '#C3CAD8')


@cover('The Waste Land', 'T. S. Eliot', 'jacket', '#B79A6A')
def _(p, r):
    p.grad([(0, '#D9C49A'), (.40, '#CDAF7C'), (.42, '#A98554'), (1, '#6E4F31')])
    p.disc(.78, .40, .115, '#A63A22')
    for x, h in ((.60, .06), (.66, .10), (.71, .05), (.82, .08), (.88, .05)):
        p.poly([(x, .63), (x + .006, .63 - h), (x + .03, .63 - h), (x + .036, .63)], '#8A6B45')
    pts = []
    for _ in range(260):
        t = r.random() ** .55; pts.append((.5 + r.uniform(-1, 1) * (.35 + t), .63 + t * .95))
    v = Voronoi(np.array(pts))
    for a, b in v.ridge_vertices:
        if a < 0 or b < 0: continue
        (x0, y0), (x1, y1) = v.vertices[a], v.vertices[b]
        if min(y0, y1) < .632 or math.hypot(x1 - x0, y1 - y0) > .5: continue
        mx, my = (x0 + x1) / 2 + r.uniform(-.008, .008), (y0 + y1) / 2 + r.uniform(-.008, .008)
        p.line([(x0, y0), (mx, my), (x1, y1)], '#3B2717', .003 + .011 * (y0 - .63))
    p.block('THE\nWASTE\nLAND', .08, .055, .60, .165, 'Cinzel', '#3B2717', .98, anchor='l')
    p.rect(0, 1.375, 1, 1.5, '#3B2717'); p.text('T. S. ELIOT', .08, 1.437, .052, 'Cinzel', CREAM, 'lm', .012)


@cover('Prufrock and Other Observations', 'T. S. Eliot', 'paper', '#D9BE72')
def _(p, r):
    p.grad([(0, '#E6CF8C'), (1, '#C9A654')])
    n = noise(1152, 768, 420, 7, 3, stretch=(1.6, .7)); a = p.array()
    for lv, c in ((.35, '#D8B963'), (.5, '#C6A04B'), (.62, '#B38A3B'), (.72, '#9C742F')):
        m = smooth(n, lv, lv + .015) * .55; a += (np.array([int(c[i:i + 2], 16) for i in (1, 3, 5)]) / 255 - a) * m[..., None]
    p.put(a)
    for x in (.18, .50, .82): p.rect(x - .006, .47, x + .006, 1.24, '#4A3717')
    for y in (.47, .85, 1.24): p.rect(.17, y - .006, .83, y + .006, '#4A3717')
    p.glow(.67, 1.02, .13, '#FFF1BE', .95, 1.2)
    y = p.block('Prufrock', .5, .10, .82, .17, 'IMFellItalic', '#2F220E', 1.02)
    p.block('and Other Observations', .5, y, .82, .072, 'IMFellItalic', '#2F220E')
    p.text('T. S. Eliot', .5, 1.36, .062, 'IMFellSC', '#2F220E')


@cover('Old Possum’s Book of Practical Cats', 'T. S. Eliot', 'jacket', '#1F3158')
def _(p, r):
    p.grad([(0, '#16213F'), (.75, '#34548A'), (1, '#4B6E9E')]); stars(p, r, 90, .9, CREAM)
    p.disc(.64, .84, .27, '#F2D27A'); p.disc(.57, .79, .035, '#E6C163'); p.disc(.74, .92, .05, '#E6C163'); p.disc(.68, .74, .022, '#E6C163')
    K = '#0D1220'
    p.poly([(0, 1.18), (.22, 1.02), (.44, 1.18), (.44, 1.5), (0, 1.5)], K); p.poly([(.38, 1.22), (.68, 1.04), (1, 1.24), (1, 1.5), (.38, 1.5)], K)
    for x, y, h in ((.33, 1.10, .16), (.80, 1.12, .19)):
        p.rect(x - .055, y - h * .55, x + .055, y + .12, K)
        for q in (-.032, .03): p.rect(x + q - .018, y - h, x + q + .018, y - h * .5, K)
    cat(p, .20, 1.035, .20, K, 'sit'); cat(p, .60, 1.095, .19, K, 'walk'); cat(p, .34, 1.015, .10, K, 'loaf'); cat(p, .80, .935, .12, K, 'sit', True)
    for x, y in ((.16, 1.32), (.30, 1.32), (.56, 1.34), (.70, 1.34), (.84, 1.34)):
        p.rect(x - .035, y - .05, x + .035, y + .04, '#E9B44C')
        p.rect(x - .003, y - .05, x + .003, y + .04, K)
        p.rect(x - .035, y - .008, x + .035, y - .002, K)
    y = p.block('OLD POSSUM’S', .5, .07, .84, .115, 'Federo', '#F2D27A', 1.02)
    p.block('Book of\nPractical Cats', .5, y, .80, .108, 'Federo', CREAM, 1.0)
    p.text('T. S. ELIOT', .5, 1.455, .044, 'Federo', CREAM, track=.02)


@cover('Mrs Dalloway', 'Virginia Woolf', 'jacket', '#DDE0C6')
def _(p, r):
    p.im.paste((226, 224, 203), (0, 0) + p.im.size)
    s = p.layer()
    for i in range(22): s.ring(.5, .66, .06 + i * .047, 255, .016 - i * .0005)
    p.stamp(s, '#8FA68A', .55)
    p.disc(.5, .66, .055, '#3C5742')
    for i in range(46):
        a = r.uniform(200, 340); x, y = polar(.5, 1.66, r.uniform(.30, .62), a)
        c = r.choice(['#C6607A', '#E39AA6', '#8C5C9E', '#F0C9C0', '#B8435C'])
        p.line([(x, y), (.5 + (x - .5) * .3, 1.54)], '#5C7A55', .004)
        for k in range(5): p.leaf(x, y, r.uniform(.04, .06), .045, k * 72 + a, c)
        p.disc(x, y, .010, '#F3E3A8')
    p.block('Mrs', .5, .09, .5, .105, 'LibreBaskerville', '#2B3F30', 1.0)
    p.block('Dalloway', .5, .19, .84, .17, 'LibreBaskerville', '#2B3F30', 1.0)
    p.text('VIRGINIA WOOLF', .5, .425, .046, 'LibreBaskerville', '#7C2F44', track=.012)


@cover('Night and Day', 'Virginia Woolf', 'jacket', '#1D2748')
def _(p, r):
    p.poly([(0, 0), (1, 0), (0, 1.5)], '#1D2748'); p.poly([(1, 0), (1, 1.5), (0, 1.5)], '#E9B95B')
    stars(p, r, 60, 1.3, CREAM, x1=.45)
    p.poly([(1, 0), (1, 1.5), (0, 1.5)], '#E9B95B')
    for i in range(24):
        a = -56 + i * 180 / 23; q0, q1 = polar(.5, .75, .27, a), polar(.5, .75, .40 if i % 2 else .35, a)
        p.brush([q0, q1], .022, .003, '#C8552B', curved=False)
    s = p.layer()
    s.disc(.5, .75, .225, 255)
    p.stamp(s, '#E6DFCB')
    t = p.layer()
    t.poly([(1, 0), (1, 1.5), (0, 1.5)], 255)
    p.stamp(s, '#C8552B', inside=t)
    p.disc(.40, .69, .030, '#C9C2B0'); p.disc(.36, .80, .045, '#C9C2B0'); p.disc(.46, .60, .018, '#C9C2B0')
    p.text('NIGHT', .07, .13, .165, 'Limelight', CREAM, 'lm'); p.text('AND', .07, .26, .062, 'Limelight', '#E9B95B', 'lm', .02)
    p.text('DAY', .94, 1.33, .19, 'Limelight', '#1D2748', 'rm'); p.text('VIRGINIA WOOLF', .94, 1.45, .040, 'Federo', '#1D2748', 'rm', .010)


@cover('To the Lighthouse', 'Virginia Woolf', 'jacket', '#6D8893')
def _(p, r):
    for i, c in enumerate(['#E5D6B2', '#DDC79A', '#C9B79A', '#A9B0A6', '#8BA2A6', '#6D8893', '#557480', '#3F5F6E', '#304E5E', '#24404F', '#1B3340']):
        y = .10 + i * .135
        p.poly([(0, 1.5)] + spline([(0, y), (.25, y + r.uniform(-.02, .02)), (.55, y + r.uniform(-.025, .025)), (.8, y + r.uniform(-.02, .02)),
                (1, y)], 8) + [(1, 1.5)], c)
    s = p.layer(); s.poly([(.735, .555), (-.1, .30), (-.1, .72)], 255); p.stamp(s, '#FFF6D6', .5, .004)
    p.poly([(.70, .98), (.712, .60), (.758, .60), (.77, .98)], '#F6F0DF')
    p.rect(.705, .70, .765, .755, '#B4472F')
    p.rect(.702, .83, .768, .89, '#B4472F')
    p.rect(.70, .585, .77, .60, '#23333B'); p.rect(.716, .53, .754, .585, '#FFE9A6'); p.poly([(.708, .53), (.762, .53), (.735, .495)], '#23333B')
    p.poly(spline([(.55, 1.02), (.64, .965), (.76, .955), (.86, .985), (.97, 1.03)], 6) + [(.97, 1.06), (.55, 1.06)], '#1C2A30')
    p.block('To the\nLighthouse', .08, 1.10, .84, .150, 'MarcellusSC', CREAM, .98, anchor='l')
    p.text('VIRGINIA WOOLF', .085, .085, .050, 'MarcellusSC', '#24404F', 'lm', .012)


@cover('A Room of One’s Own', 'Virginia Woolf', 'jacket', '#3B2537')
def _(p, r):
    for i in range(9):
        for j in range(13): fleuron(p, .06 + i * .11 + (j % 2) * .055, .06 + j * .115, .032, '#46304290'[:7])
    p.glow(.5, .92, .50, '#8C5B3C', .75)
    p.rect(.27, .56, .73, 1.24, '#EDE2C6'); p.rect(.295, .585, .705, 1.215, '#F6C667')
    p.glow(.5, .85, .30, '#FFF0C0', .8)
    for x in (.432, .568): p.rect(x - .006, .585, x + .006, 1.215, '#EDE2C6')
    for y in (.74, .90, 1.06): p.rect(.295, y - .006, .705, y + .006, '#EDE2C6')
    p.rect(.295, .892, .705, .912, '#EDE2C6'); p.rect(.24, 1.235, .76, 1.275, '#EDE2C6')
    p.rect(.445, 1.165, .505, 1.235, '#2A1A27')
    p.disc(.475, 1.165, .030, '#2A1A27', .012)
    p.brush([(.48, 1.17), (.56, 1.05), (.62, .93)], .004, .045, '#2A1A27')
    p.block('A ROOM OF\nONE’S OWN', .5, .12, .84, .125, 'CormorantSC', CREAM, 1.02)
    p.text('Virginia Woolf', .5, 1.39, .062, 'LibreCaslonItalic', '#D8B98C')


@cover('Kew Gardens', 'Virginia Woolf', 'jacket', '#F1ECDD')
def _(p, r):
    p.im.paste((243, 238, 224), (0, 0) + p.im.size)
    for i in range(420):
        a, q = r.uniform(0, 360), r.random() ** .5; x, y = .5 + .40 * q * math.cos(math.radians(a)), .92 + .40 * q * math.sin(math.radians(a))
        g = r.random() < .45
        p.leaf(x, y, r.uniform(.05, .10), r.uniform(.022, .042), r.uniform(-130, -50) if g else r.uniform(0, 360),
                r.choice(['#4E7A4B', '#6F9A5C', '#2F5C46']) if g else r.choice(['#C73A34', '#2E5FA8', '#E8B632', '#E07A5F', '#5B85C2', '#F2D16B']))
    p.poly(spline([(.36, 1.13), (.42, 1.10), (.62, 1.115), (.68, 1.085), (.70, 1.12), (.62, 1.145), (.40, 1.15)], 6), '#5A4632')
    q = [polar(.52, 1.055, .072 * (1 - i / 70), i * 13) for i in range(68)]
    p.disc(.52, 1.055, .075, '#C98A4B')
    p.line(q, '#5A3A20', .008)
    p.line([(.685, 1.09), (.705, 1.05)], '#5A4632', .005)
    p.line([(.675, 1.09), (.68, 1.045)], '#5A4632', .005)
    p.block('KEW\nGARDENS', .5, .10, .86, .165, 'SortsMillGoudy', '#24423A', .98)
    p.text('VIRGINIA WOOLF', .5, 1.41, .045, 'SortsMillGoudy', '#24423A', track=.014)


@cover('Orlando', 'Virginia Woolf', 'cloth', '#181613')
def _(p, r):
    s = p.layer(); s.tree(.5, .92, .115, 255, stream('oak', 4), w=.040, depth=9, spread=30); p.stamp(s, GILT)
    s = p.layer(); s.tree(.5, .92, .075, 255, stream('root', 9), deg=90, w=.036, depth=6, spread=38); p.stamp(s, GILT)
    p.line([(.10, .925), (.90, .925)], GILT, .005); p.frame(.05, GILT, .005); p.frame(.068, GILT, .002)
    p.block('ORLANDO', .5, .115, .80, .16, 'Cinzel', GILT); p.text('A BIOGRAPHY', .5, .275, .040, 'Cinzel', GILT, track=.02)
    p.text('VIRGINIA WOOLF', .5, 1.36, .050, 'Cinzel', GILT, track=.012)


@cover('Bleak House', 'Charles Dickens', 'jacket', '#6B6F72')
def _(p, r):
    p.grad([(0, '#A9ABA6'), (.55, '#C9C6B9'), (1, '#5F6264')])
    K = '#33373B'
    p.poly([(.30, 1.12), (.30, .80), (.36, .72), (.42, .80), (.42, .76), (.50, .66), (.58, .76), (.58, .80), (.64, .72), (.70, .80), (.70, 1.12)], K)
    for x in (.345, .455, .625): p.rect(x - .016, .60 + abs(x - .5) * .5, x + .016, .80, K)
    p.rect(.482, .845, .518, .905, '#F5CE72'); p.rect(.485, .985, .52, 1.12, '#23262A')
    for i, (y, al) in enumerate(((.88, .5), (1.00, .65), (1.10, .8), (1.22, .6))):
        s = p.layer()
        s.poly([(0, y + .16)] + spline([(0, y), (.2, y - .03), (.42, y + .035), (.68, y - .025), (1, y + .02)], 8) + [(1, y + .16)], 255)
        p.stamp(s, '#C9C7BC', al, .022)
    lamp_post(p, .86, 1.42, .52, '#22252A', '#FFE7A8'); p.glow(.86, .99, .16, '#FFE7A8', .8)
    birds(p, [(.20, .52), (.28, .58), (.72, .50), (.64, .56), (.80, .59)], .022, K)
    p.block('BLEAK\nHOUSE', .5, .10, .84, .195, 'BodoniModa', '#23262A', .94)
    p.text('CHARLES DICKENS', .06, 1.43, .042, 'BodoniModa', CREAM, 'lm', .008)


@cover('A Christmas Carol', 'Charles Dickens', 'cloth', '#1D3A29')
def _(p, r):
    p.frame(.045, GILT, .008); p.frame(.065, GILT, .003)
    for i in range(16):
        a = i * 22.5; x, y = polar(.5, .80, .285, a)
        holly(p, x, y, .15, a + 68, '#3F7446' if i % 2 else '#33633B', GILT, None)
    for i in range(16):
        a = i * 22.5 + 11; x, y = polar(.5, .80, .285 + (.018 if i % 2 else -.018), a); p.disc(x, y, .017, '#B3261C')
    p.rect(.472, .76, .528, .93, CREAM)
    p.poly([(.42, .93), (.58, .93), (.555, .965), (.445, .965)], GILT)
    p.poly(spline([(.5, .755), (.475, .715), (.5, .645), (.525, .715), (.5, .755)], 6), GILT)
    for i in range(18):
        a = i * 20; q0, q1 = polar(.5, .70, .085, a), polar(.5, .70, .12 if i % 2 else .145, a)
        if q1[1] < .80: p.line([q0, q1], GILT, .005)
    p.block('A CHRISTMAS', .5, .15, .78, .105, 'PlayfairSC', GILT); p.block('CAROL', .5, .262, .78, .175, 'PlayfairSC', GILT)
    p.text('CHARLES DICKENS', .5, 1.29, .056, 'PlayfairSC', GILT, track=.006); p.star(.5, 1.38, .018, GILT)


@cover('Great Expectations', 'Charles Dickens', 'jacket', '#7A4B3A')
def _(p, r):
    p.grad([(0, '#3F4A5C'), (.35, '#8D7E7C'), (.60, '#D9925B'), (.66, '#EDBE7A'), (.67, '#4B4136'), (1, '#1F1B17')])
    a = p.array()
    n = noise(1152, 768, 300, 19, 4, stretch=(3.0, .35))
    m = smooth(n, .52, .8)[:, :, None] * smooth(np.linspace(1.5, 0, 1152), .5, .8)[:, None, None] * .5
    p.put(a * (1 - m) + np.array([.20, .20, .25]) * m)
    for i in range(7):
        y = 1.02 + i * .055; x = .3 + .25 * math.sin(i * 1.7); w = .18 + i * .05
        p.poly(spline([(x - w, y), (x, y - .006), (x + w, y), (x, y + .008)], 6, True), '#C98A56' if i < 3 else '#8A6248')
    K = '#14110F'
    p.line([(.20, 1.02), (.20, .72), (.31, .72)], K, .010)
    p.line([(.20, .78), (.26, .72)], K, .006)
    p.line([(.30, .72), (.30, .80)], K, .003)
    p.disc(.30, .82, .012, K, .024)
    p.line([(.74, 1.01), (.74, .84)], K, .008); p.poly([(.715, .84), (.765, .84), (.755, .795), (.725, .795)], K); p.rect(0, 1.002, 1, 1.01, K)
    p.disc(.52, .985, .011, K); p.poly([(.505, 1.04), (.51, .998), (.53, .998), (.535, 1.04)], K)
    p.block('GREAT', .5, .09, .84, .15, 'LibreCaslonText', CREAM, 1.0); p.block('EXPECTATIONS', .5, .245, .86, .115, 'LibreCaslonText', CREAM, 1.0)
    p.text('CHARLES DICKENS', .5, 1.42, .048, 'LibreCaslonText', '#D9925B', track=.012)


@cover('The Old Curiosity Shop', 'Charles Dickens', 'jacket', '#2B2A33')
def _(p, r):
    p.grad([(0, '#1D2130'), (1, '#2C2B33')])
    p.rect(.10, .36, .90, .56, '#3A1F18'); p.rect(.115, .375, .885, .545, GILT, .004)
    p.block('The Old', .5, .383, .5, .052, 'IMFellItalic', GILT, 1.0); p.block('CURIOSITY SHOP', .5, .432, .72, .082, 'IMFellSC', GILT, 1.0)
    p.rect(.10, .56, .90, 1.32, '#3A1F18'); p.glow(.5, .95, .7, '#5B3423', .6)
    p.rect(.15, .60, .85, 1.14, '#F2BE62'); p.glow(.5, .83, .42, '#FFE8AE', .85)
    K = '#4A2A18'
    p.poly(spline([(.22, 1.14), (.24, 1.05), (.21, .98), (.26, .92), (.31, .98), (.28, 1.05), (.30, 1.14)], 5), K)
    p.rect(.36, 1.02, .47, 1.14, K)
    p.rect(.375, .95, .455, 1.02, K)
    p.disc(.555, .99, .058, K)
    p.line([(.555, 1.04), (.555, 1.13)], K, .012)
    p.rect(.515, 1.12, .595, 1.14, K)
    p.poly([(.66, 1.14), (.66, 1.0), (.70, .90), (.76, .90), (.80, 1.0), (.80, 1.14)], K)
    p.disc(.73, .955, .034, '#F2BE62')
    p.line([(.33, .60), (.33, .70)], K, .004)
    p.poly([(.30, .74), (.36, .74), (.345, .70), (.315, .70)], K)
    for i in range(6): p.rect(.15 + i * .14 - .006, .60, .15 + i * .14 + .006, 1.14, '#2A1510')
    for j in range(5): p.rect(.15, .60 + j * .135 - .005, .85, .60 + j * .135 + .005, '#2A1510')
    p.rect(.12, 1.14, .88, 1.18, '#50291D')
    for i in range(3): p.rect(.16 + i * .235, 1.205, .37 + i * .235, 1.30, '#50291D', .006)
    s = p.layer(); s.poly([(.10, 1.33), (.90, 1.33), (1.0, 1.5), (0, 1.5)], 255); p.stamp(s, '#A8743A', .55, .02)
    p.block('CHARLES\nDICKENS', .5, .10, .60, .088, 'IMFellSC', CREAM, 1.05)


@cover('The Lamplighter', 'Maria S. Cummins', 'jacket', '#2C3A55')
def _(p, r):
    p.grad([(0, '#1C2742'), (.7, '#4C5F86'), (1, '#8B8794')]); stars(p, r, 60, .95, '#E9E2CC')
    p.glow(.66, .60, .42, '#F8D27C', .95, 1.6)
    p.poly([(0, 1.5), (0, 1.02), (.10, 1.02), (.10, .95), (.20, .88), (.30, .95), (.30, 1.10), (.46, 1.10), (.46, 1.06), (.56, 1.00), (.66, 1.06),
            (.66, 1.14), (.88, 1.14), (.88, 1.02), (1, .96), (1, 1.5)], '#25304A')
    lamp_post(p, .66, 1.38, .84, '#10131C', '#FFF0BE')
    K = '#10131C'
    p.line([(.52, 1.38), (.625, .84)], K, .008); p.line([(.575, 1.38), (.665, .84)], K, .008)
    for i in range(9): t = (i + .5) / 9; p.line([(.52 + .105 * t, 1.38 - .54 * t), (.575 + .09 * t, 1.38 - .54 * t)], K, .006)
    p.brush([(.545, 1.12), (.56, 1.02), (.575, .92)], .055, .050, K)
    p.disc(.582, .868, .024, K)
    p.rect(.556, .838, .610, .85, K)
    p.rect(.565, .80, .60, .845, K)
    p.brush([(.575, .93), (.62, .86), (.655, .78)], .022, .012, K); p.brush([(.55, 1.12), (.545, 1.22), (.555, 1.29)], .034, .020, K)
    p.block('THE', .5, .075, .3, .062, 'Goudy1911', CREAM, 1.0, .02); p.block('LAMPLIGHTER', .5, .145, .86, .13, 'Goudy1911', CREAM, 1.0)
    p.text('MARIA S. CUMMINS', .5, 1.445, .042, 'Goudy1911', CREAM, track=.012)


@cover('The Turn of the Screw', 'Henry James', 'jacket', '#221C2C')
def _(p, r):
    p.im.paste((27, 22, 35), (0, 0) + p.im.size)
    n = 44
    for i in range(n):
        a = i * 27; t = 1 - i / n; r1, r0 = .92 * t ** 1.25 + .035, .92 * max(0, t - .24) ** 1.25 + .012
        q = [polar(.5, .88, r1, a), polar(.5, .88, r1 * .975, a + 25), polar(.5, .88, r0, a + 25), polar(.5, .88, r0, a)]
        p.poly(q, blend('#EDE4CF', '#2A2238', min(1, .10 + abs(math.sin(math.radians(a / 2 + 20))) * .85)))
    p.glow(.5, .88, .12, '#FFE9B0', 1.0, 1.0)
    p.rect(0, 0, 1, .47, '#1B1623'); p.rect(0, .462, 1, .47, '#C9A66B')
    p.block('The Turn', .5, .07, .84, .15, 'BodoniModa', CREAM, 1.0); p.block('of the Screw', .5, .215, .84, .128, 'BodoniModa', CREAM, 1.0)
    p.text('HENRY JAMES', .5, .405, .046, 'BodoniModa', '#C9A66B', track=.02)


@cover('84 Charing Cross Road', 'Helene Hanff', 'jacket', '#EDE3CC')
def _(p, r):
    p.im.paste((238, 229, 206), (0, 0) + p.im.size)
    for k in range(60):
        x = -.1 + k * .066; c = '#B5322B' if k % 2 else '#2C4C86'
        for y0, y1 in ((0, .05), (1.45, 1.5)): p.poly([(x, y1), (x + .04, y1), (x + .065, y0), (x + .025, y0)], c)
        for x0, x1 in ((0, .05), (.95, 1)): p.poly([(x0, x + .03), (x1, x), (x1, x + .04), (x0, x + .07)], c)
    p.rect(.05, .05, .95, 1.45, '#EEE5CE')
    p.poly([(.18, .74), (.80, .68), (.86, 1.24), (.23, 1.31)], '#6F4B2B'); p.poly([(.17, .72), (.79, .66), (.85, 1.22), (.22, 1.29)], '#B58857')
    p.poly([(.17, .72), (.79, .66), (.80, .705), (.175, .765)], '#A4774A')
    p.line([(.475, .69), (.53, 1.255)], '#EFE3C4', .010)
    p.line([(.19, .99), (.82, .93)], '#EFE3C4', .010)
    p.ring(.48, .945, .040, '#EFE3C4', .008, .022)
    p.ring(.555, .945, .040, '#EFE3C4', .008, .022)
    p.poly([(.24, 1.05), (.47, 1.028), (.483, 1.17), (.252, 1.192)], '#F6EFDC')
    for i in range(4): p.line([(.268 + i * .003, 1.075 + i * .026), (.44 - .02 * (i % 2), 1.058 + i * .026)], '#4A4038', .005)
    p.rect(.66, .74, .76, .86, '#8F2B33'); p.rect(.672, .752, .748, .848, '#E8C9B8'); p.disc(.71, .795, .022, '#8F2B33')
    p.text('84', .10, .175, .23, 'LibreBaskervilleB', '#B5322B', 'lm')
    p.block('CHARING\nCROSS ROAD', .10, .30, .80, .110, 'LibreBaskervilleB', '#23252B', 1.05, anchor='l')
    p.text('HELENE HANFF', .5, 1.385, .052, 'LibreBaskerville', '#23252B', track=.012)


@cover('Peter Pan in Kensington Gardens', 'J. M. Barrie', 'jacket', '#5A5C86')
def _(p, r):
    p.grad([(0, '#343A66'), (.55, '#8084AE'), (.75, '#D9B9B4'), (1, '#8F8AA6')]); stars(p, r, 45, .6, CREAM)
    p.crescent(.68, .60, .10, '#F7EBC0', -.42, -.12)
    p.poly([(0, 1.13), (1, 1.10), (1, 1.5), (0, 1.5)], '#3E4569')
    p.poly(spline([(.05, 1.5), (.30, 1.32), (.62, 1.22), (.50, 1.15), (.72, 1.115), (.80, 1.14), (.90, 1.24), (.70, 1.36), (.62, 1.5)], 8), '#B9B7CE')
    K = '#20233F'
    for x, s, k, l in ((.05, .19, 3, 3), (.93, .17, 8, -4), (.24, .10, 5, 1)):
        q = p.layer(); q.tree(x, 1.17 if s < .15 else 1.34, s, 255, stream('elm', k), w=s * .16, depth=9, spread=23, lean=l); p.stamp(q, K)
    p.poly(spline([(.49, 1.255), (.53, 1.29), (.61, 1.29), (.65, 1.25), (.57, 1.265)], 5, True), K)
    p.line([(.57, 1.26), (.57, 1.13)], K, .005)
    p.poly(spline([(.575, 1.14), (.645, 1.19), (.58, 1.24)], 5), '#F7F0DC')
    p.disc(.45, .745, .013, K)
    p.brush([(.45, .757), (.475, .785), (.51, .80)], .022, .008, K)
    p.brush([(.46, .77), (.43, .80), (.405, .785)], .010, .004, K)
    p.brush([(.465, .765), (.50, .755), (.525, .735)], .010, .004, K)
    p.block('PETER PAN', .5, .09, .84, .145, 'Federo', '#F7EBC0', 1.0)
    p.block('in Kensington Gardens', .5, .245, .82, .080, 'Federo', '#F7EBC0', 1.0)
    p.rect(0, 1.395, 1, 1.5, '#20233F'); p.text('J. M. BARRIE', .5, 1.447, .048, 'Federo', '#F7EBC0', track=.02)


@cover('The Wind in the Willows', 'Kenneth Grahame', 'jacket', '#6E8B4E')
def _(p, r):
    p.grad([(0, '#E3DDA9'), (.55, '#B9C98B'), (.60, '#7FA7A0'), (1, '#33605F')])
    for i in range(16):
        y = .95 + i * .036
        x = r.uniform(.1, .8)
        w = r.uniform(.08, .24)
        p.brush([(x - w, y), (x, y - .004), (x + w, y)], .001, .001, '#CFE0CF', mid=.007)
    p.poly(spline([(0, .90), (.15, .84), (.4, .875), (.62, .84), (.85, .87), (1, .85)], 8) + [(1, .92), (0, .92)], '#5E7F48')
    K = '#26352A'
    p.poly(spline([(.33, 1.09), (.38, 1.15), (.62, 1.15), (.70, 1.075), (.60, 1.105), (.44, 1.105)], 6, True), '#7A3B22')
    p.line([(.40, 1.05), (.56, 1.19)], K, .007)
    for x, s in ((.45, 1.0), (.57, .86)):
        p.brush([(x, 1.11), (x, 1.06), (x + .003, 1.02)], .055 * s, .040 * s, K)
        p.disc(x + .004, .998, .025 * s, K)
        p.disc(x - .013, .976, .009, K)
        p.disc(x + .02, .976, .009, K)
        p.brush([(x + .01, 1.0), (x + .042 * s, 1.008)], .022, .004, K, curved=False)
    for i in range(70):
        x = r.uniform(-.05, 1.05)
        e = abs(x - .5) * 2
        ln = r.uniform(.30, .55) + .75 * e ** 2
        sw = r.uniform(-.06, .06)
        c = r.choice(['#3E5D2C', '#54782F', '#6D9240', '#2F4A26'])
        q = spline([(x, -.02), (x + sw * .4, ln * .5), (x + sw, ln)], 14); p.line(q, c, .003)
        for k in range(3, len(q) - 1, 2):
            for sd in (-1, 1): p.leaf(q[k][0], q[k][1], .045, .010, 90 + sd * r.uniform(18, 38), c)
    s = p.layer(); s.round_rect(.13, .47, .87, .83, .03, 255); p.stamp(s, '#F3EDCB', .90)
    p.block('THE WIND', .5, .505, .62, .115, 'IMFellSC', '#26352A', 1.0)
    p.block('IN THE WILLOWS', .5, .625, .64, .085, 'IMFellSC', '#26352A', 1.0)
    p.text('Kenneth Grahame', .5, .765, .048, 'IMFellItalic', '#7A3B22')


@cover('The Tempest', 'William Shakespeare', 'cloth', '#1C3844')
def _(p, r):
    for i in range(13):
        y = .98 + i * .040; amp = .020 + i * .0022; ph = i * 1.9
        q = [(x / 60, y + amp * math.sin(x / 60 * 15 + ph) + amp * .5 * math.sin(x / 60 * 31 + ph * 2)) for x in range(61)]
        p.poly(q + [(1, 1.5), (0, 1.5)], '#1C3844'); p.line(q, GILT, .0055 if i % 3 == 0 else .0028)
    s = p.layer(); ship(s, .47, 1.01, .42, 255, tilt=11); m = p.layer(); m.rect(0, 0, 1, 1.03, 255); p.stamp(s, GILT, inside=m)
    for q in ([(.80, .46), (.72, .60), (.775, .595), (.69, .76), (.735, .745), (.665, .88)], [(.20, .48), (.25, .57), (.215, .57), (.27, .68)]):
        p.line(q, GILT, .007)
    p.frame(.045, GILT, .006); p.frame(.063, GILT, .002)
    p.block('THE', .5, .12, .3, .058, 'Cinzel', GILT, 1.0, .02); p.block('TEMPEST', .5, .185, .78, .16, 'Cinzel', GILT, 1.0)
    p.text('SHAKESPEARE', .5, .40, .050, 'Cinzel', GILT, track=.018)


@cover('Sonnets', 'William Shakespeare', 'paper', '#E3D6B4')
def _(p, r):
    c = '#5A2A1E'
    for i in range(12):
        t = .085 + i * .0755
        for y in (.085, 1.415): fleuron(p, t, y, .026, c, 45)
    for i in range(1, 17):
        for x in (.085, .915): fleuron(p, x, .085 + i * .0782, .026, c, 45)
    p.frame(.13, c, .003); p.frame(.04, c, .003)
    p.block('SONNETS', .5, .33, .66, .15, 'IMFellSC', '#1E1812', 1.0); p.line([(.34, .52), (.66, .52)], c, .003)
    p.text('by', .5, .58, .05, 'IMFellItalic', '#1E1812'); p.block('WILLIAM\nSHAKESPEARE', .5, .625, .56, .070, 'IMFellSC', '#1E1812', 1.15)
    s = mirror(p, lambda q: [q.brush([(.5, .99), (.42, .95), (.36, 1.0), (.40, 1.05), (.44, 1.01)], .004, .012, 255),
            q.brush([(.5, 1.0), (.43, 1.09), (.35, 1.08), (.30, 1.02)], .010, .002, 255), q.leaf(.42, .955, .06, .03, -120, 255),
            q.leaf(.36, 1.0, .06, .03, 190, 255), q.leaf(.40, 1.085, .06, .03, 120, 255)])
    p.stamp(s, c); p.disc(.5, .985, .015, c); p.text('LONDON', .5, 1.25, .040, 'IMFellSC', '#1E1812', track=.02)


@cover('Fly Fishing', 'J. R. Hartley', 'cloth', '#2C4631')
def _(p, r):
    q = spline([(.12, 1.30), (.30, 1.18), (.62, 1.23), (.86, 1.10), (.80, .92), (.50, .90), (.30, .98), (.34, 1.08), (.56, 1.05), (.74, .84),
            (.63, .68)], 16)
    p.line(q, GILT, .004)
    p.line(spline([(.66, .66), (.52, .665), (.40, .685), (.325, .735), (.335, .80), (.385, .815), (.41, .785)], 8), GILT, .010)
    p.poly([(.41, .785), (.385, .80), (.425, .75)], GILT)
    p.ring(.672, .658, .012, GILT, .005)
    p.brush([(.65, .662), (.52, .667), (.41, .69)], .024, .010, '#B4562B')
    [p.line([(.62 - i * .034, .650), (.612 - i * .034, .684)], GILT, .004) for i in range(6)]
    for i in range(17):
        a = 62 + i * 3.4
        q1 = polar(.62, .665, .115 + .02 * (i % 3), a)
        p.brush([(.62, .665), q1], .006, .001, '#D8C9A0', curved=False)
    for i in range(6):
        q1 = (.40 - .012 * i, .50 + .012 * i)
        p.brush([(.625, .65), (.53, .54 + i * .008), q1], .010, .024, '#C9B98C' if i % 2 else '#8E7B4E')
    for i in range(5): p.line([(.405, .69), (.29 - i * .004, .66 + i * .016)], '#D8C9A0', .003)
    p.frame(.05, GILT, .004)
    p.block('FLY FISHING', .5, .17, .78, .135, 'LibreCaslonText', GILT, 1.0)
    p.text('Memories of Angling Days', .5, .335, .052, 'LibreCaslonItalic', GILT)
    p.text('J. R. HARTLEY', .5, 1.385, .056, 'LibreCaslonText', GILT, track=.012)


@cover('The Letters of Mozart', 'Edited and translated', 'jacket', '#BFCBCF')
def _(p, r):
    p.grad([(0, '#CBD5D8'), (1, '#AEBCC2')])
    p.poly([(.17, .60), (.79, .53), (.86, 1.20), (.23, 1.28)], '#8E9AA0'); p.poly([(.16, .585), (.78, .515), (.85, 1.18), (.22, 1.26)], '#F1E8D0')
    for i in range(11):
        y = .635 + i * .047
        s = r.choice(['Mon très cher Père, je vous', 'embrasse mille fois ma sœur', 'le concert de mardi passé', 'und bin ewig dero gehorsamster',
                'die neue Sinfonia ex D', 'servitore umilissimo et fils'])
        p.text(s, .52 + i * .0055, y, .046, 'PinyonScript', '#4A3B2C', deg=-6.4)
    p.poly([(.16, .585), (.78, .515), (.50, .60)], '#E2D6B8')
    p.disc(.60, 1.16, .062, '#7E1C1A'); p.disc(.595, 1.153, .052, '#A8281E'); p.star(.595, 1.153, .030, '#7E1C1A', 8, .55)
    p.block('The Letters of', .5, .11, .70, .083, 'LibreCaslonItalic', '#25323A', 1.0)
    p.block('MOZART', .5, .205, .84, .19, 'LibreCaslonText', '#25323A', 1.0)
    p.line([(.12, .435), (.88, .435)], '#A8281E', .004); p.text('EDITED AND TRANSLATED', .5, 1.40, .036, 'LibreCaslonText', '#25323A', track=.010)


@cover('Early British Cinema', 'Pictures from Flicker Alley', 'jacket', '#17171B')
def _(p, r):
    p.im.paste((22, 22, 27), (0, 0) + p.im.size)
    s = p.layer(); s.poly([(.86, 1.28), (.20, .28), (.96, .28)], 255); p.stamp(s, '#F3E6BE', .92, .004); p.glow(.86, 1.28, .35, '#FFF6D8', .9)
    p.rect(.80, 1.24, .97, 1.36, '#2F3038')
    p.rect(.82, 1.27, .86, 1.31, '#FFF6D8')
    p.disc(.84, 1.20, .055, '#3B3C46')
    p.disc(.94, 1.21, .045, '#3B3C46')
    p.line([(.86, 1.36), (.82, 1.5)], '#2F3038', .012)
    p.line([(.92, 1.36), (.97, 1.5)], '#2F3038', .012)
    p.rect(.04, 0, .21, 1.5, '#0B0B0D')
    for i in range(12):
        y = .02 + i * .125; p.round_rect(.066, y, .184, y + .098, .008, '#C9BE9C' if i % 2 else '#A79C7C')
        cat(p, .125, y + .086, .055, '#17171B', 'walk') if i % 2 else p.brush([(.115 + .004 * i, y + .088), (.12, y + .05)], .022, .016, '#17171B',
                curved=False)
        for k in range(3):
            for x in (.049, .201): p.rect(x - .006, y - .006 + k * .042, x + .006, y + .012 + k * .042, CREAM)
    p.block('EARLY', .60, .325, .50, .125, 'Limelight', '#17171B')
    p.block('BRITISH', .645, .465, .46, .115, 'Limelight', '#17171B')
    p.block('CINEMA', .69, .600, .37, .110, 'Limelight', RED)
    p.text('Pictures from Flicker Alley', .61, .14, .048, 'Federo', '#F3E6BE')


@cover('The Tarot', 'Its Pictures and Their Meaning', 'cloth', '#3A2350')
def _(p, r):
    p.frame(.05, GILT, .007); p.frame(.072, GILT, .003)
    for i in range(16):
        p.brush([polar(.5, .74, .135, i * 22.5), polar(.5, .74, .33 if i % 2 == 0 else .25, i * 22.5)], .040, .002, GILT, curved=False)
    p.disc(.5, .74, .125, '#3A2350'); p.ring(.5, .74, .125, GILT, .006)
    p.poly(spline([(.405, .74), (.45, .695), (.5, .682), (.55, .695), (.595, .74), (.55, .785), (.5, .798), (.45, .785)], 6, True), GILT)
    p.disc(.5, .74, .040, '#3A2350')
    p.disc(.5, .74, .018, GILT)
    for i, x in enumerate((.18, .34, .50, .66, .82)):
        k = abs(i - 2)
        p.disc(x, 1.19, .040, GILT)
        if k: p.disc(x + (-1 if i < 2 else 1) * -.018 * k * -1, 1.19, .038, '#3A2350')
    p.block('THE TAROT', .5, .16, .78, .135, 'Metamorphous', GILT, 1.0)
    p.text('ITS PICTURES AND THEIR MEANING', .5, 1.33, .036, 'MarcellusSC', GILT, track=.006)


@cover('London Walks', 'Twelve Rambles on Foot', 'jacket', '#EFE7D3')
def _(p, r):
    p.im.paste((240, 232, 212), (0, 0) + p.im.size)
    for i in range(34):
        x, y = r.uniform(-.1, 1.1), r.uniform(.45, 1.5)
        a = r.choice([12, 102, 24, 108])
        L = r.uniform(.2, .9)
        p.line([(x, y), polar(x, y, L, a)], '#D3C7AA', r.choice([.004, .007, .012]))
    p.brush([(-.05, 1.12), (.15, 1.14), (.27, 1.02), (.29, .86), (.44, .775), (.68, .80), (.84, .93), (.95, .86), (1.05, .84)], .065, .085, '#7FA9BF')
    for x, y, a in ((.275, .95, 5), (.36, .815, -45), (.52, .775, 85), (.66, .80, 95)):
        p.line([polar(x, y, .055, a), polar(x, y, .055, a + 180)], '#F4EEDF', .012)
    q = spline([(.14, 1.33), (.25, 1.22), (.40, 1.18), (.46, 1.04), (.40, .93), (.52, .87), (.61, .96), (.73, 1.05), (.80, 1.20), (.66, 1.30)], 9)
    for i in range(0, len(q), 4): p.disc(q[i][0], q[i][1], .0085, '#C2352B')
    p.disc(*q[0], .020, '#C2352B'); p.star(*q[-1], .034, '#C2352B')
    p.poly(spline([(.70, .60), (.735, .50), (.81, .465), (.885, .50), (.92, .60)], 7), '#23324F')
    [p.disc(.727 + i * .055, .603, .0275, '#F0E8D4', .018) for i in range(4)]
    p.line([(.81, .47), (.81, .70)], '#23324F', .007)
    p.arc(.83, .70, .02, 0, 180, '#23324F', .007)
    p.block('LONDON', .08, .10, .84, .20, 'Oswald', '#23324F', 1.0, anchor='l')
    p.block('WALKS', .08, .30, .56, .20, 'Oswald', '#C2352B', 1.0, anchor='l')
    p.text('TWELVE RAMBLES ON FOOT', .5, 1.43, .042, 'Oswald', '#23324F', track=.012)


@cover('Rain', 'W. Somerset Maugham', 'jacket', '#1E4F55')
def _(p, r):
    p.grad([(0, '#123840'), (.6, '#2F6E70'), (1, '#0E2B31')])
    K = '#08191D'
    for x, h, b in ((.16, .62, .12), (.30, .44, .10), (.86, .55, .10)):
        tx, ty = x + b, 1.36 - h; p.brush([(x, 1.42), (x + b * .25, 1.36 - h * .5), (tx, ty)], .030, .016, K)
        for a in (-170, -140, -100, -60, -25, 10, 40, 150):
            p.brush([(tx, ty), (tx + .10 * math.cos(math.radians(a)) + .03, ty + .09 * math.sin(math.radians(a)) - .02),
                    (tx + .19 * math.cos(math.radians(a)) + .07, ty + .16 * math.sin(math.radians(a)) + .07)], .008, .002, K, mid=.036)
    p.rect(0, 1.385, 1, 1.5, K)
    p.poly([(.44, 1.385), (.44, 1.27), (.40, 1.27), (.54, 1.17), (.70, 1.27), (.66, 1.27), (.66, 1.385)], K)
    p.rect(.49, 1.30, .53, 1.345, '#F0B757')
    p.rect(.575, 1.30, .615, 1.385, '#F0B757')
    s = p.layer()
    for i in range(170):
        x, y, L = r.uniform(-.2, 1.2), r.uniform(-.1, 1.45), r.uniform(.08, .30)
        s.line([(x, y), (x - L * .32, y + L)], int(r.uniform(90, 230)), r.choice([.002, .003, .004]))
    p.stamp(s, '#CDE3DC', .75)
    p.block('RAIN', .5, .13, .84, .33, 'Limelight', CREAM, 1.0); p.text('W. SOMERSET MAUGHAM', .5, .50, .049, 'Federo', '#F0B757', track=.010)


@cover('Klara and the Sun', 'Kazuo Ishiguro', 'jacket', '#D5D2DC')
def _(p, r):
    p.im.paste((222, 220, 226), (0, 0) + p.im.size)
    g = .145
    for j in range(7):
        for i in range(6):
            x, y = .065 + i * g, .43 + j * g; d = math.hypot(x + g / 2 - .60, y + g / 2 - .98) + r.uniform(-.05, .05)
            c = blend('#F08A3C', '#F6D27A', min(1, d / .24)) if d < .25 else blend('#AEB6CC', '#7F8CB0', r.random())
            p.rect(x + .006, y + .006, x + g - .006, y + g - .006, c)
            if d < .34:
                ox = r.uniform(-.012, .012)
                s = p.layer()
                s.rect(x + .006, y + .006, x + g - .006, y + g - .006, 255)
                t = p.layer()
                t.disc(.60 + ox, .98 + ox, .23, 255)
                p.stamp(t, '#F6A94A', .9, inside=s)
    p.block('Klara and\nthe Sun', .065, .075, .84, .148, 'Arimo', '#2C3350', 1.02, anchor='l')
    p.text('Kazuo Ishiguro', .935, 1.468, .050, 'Arimo', '#2C3350', 'rm')


@cover('Wuthering Heights', 'Emily Brontë', 'jacket', '#4A5557')
def _(p, r):
    p.grad([(0, '#2F383D'), (.5, '#7D8784'), (.72, '#C9BE9F'), (1, '#4A4A38')])
    n = noise(1152, 768, 330, 5, 5, .55, (2.6, .6))
    m = (smooth(n, .42, .75) * smooth(np.linspace(1.5, 0, 1152), .35, .8)[:, None] * .65)[..., None]
    p.put(p.array() * (1 - m) + np.array([.13, .16, .18]) * m)
    p.poly([(0, 1.5), (0, 1.12)] + spline([(0, 1.12), (.3, 1.06), (.6, 1.09), (1, .98)], 8) + [(1, 1.5)], '#2C2E22')
    p.poly([(0, 1.5), (0, 1.26)] + spline([(0, 1.26), (.4, 1.18), (1, 1.27)], 8) + [(1, 1.5)], '#1C1D16')
    s = p.layer(); s.tree(.36, 1.20, .115, 255, stream('thorn', 12), deg=-74, w=.030, depth=9, spread=22, lean=9); p.stamp(s, '#11120E')
    p.rect(.80, .945, .90, 1.02, '#1C1D16')
    p.poly([(.79, .95), (.85, .90), (.91, .95)], '#1C1D16')
    p.rect(.865, .895, .88, .93, '#1C1D16')
    p.rect(.83, .97, .845, .99, '#F4C66A')
    s = p.layer()
    [s.line([(x, y), (x + .035, y - .012)], 180, .002) for x, y in ((r.random(), r.uniform(1.2, 1.5)) for _ in range(160))]
    p.stamp(s, '#8A835E', .8)
    p.block('Wuthering', .5, .09, .84, .165, 'IMFellItalic', CREAM, .95); p.block('Heights', .5, .235, .62, .165, 'IMFellItalic', CREAM, .95)
    p.text('Emily Brontë', .5, 1.40, .060, 'IMFellSC', '#C9BE9F')


@cover('Jane Eyre', 'Charlotte Brontë', 'jacket', '#46201C')
def _(p, r):
    for i in range(8):
        t = i / 8; w, y0 = .46 * (1 - t) ** 1.15 + .035, .42 + .32 * t
        c = blend('#2A1210', '#C98644', (t ** 1.5))
        s = p.layer()
        s.poly([(.5 - w, 1.5 - .42 * t), (.5 - w, y0 + w * .5)] + [polar(.5, y0 + w * .5, w, a) for a in range(180, 361, 10)] + [(.5 + w,
                1.5 - .42 * t)], 255)
        p.stamp(s, c)
    p.glow(.5, .92, .30, '#FFD98A', .9)
    p.rect(.487, .945, .513, 1.09, CREAM)
    p.poly(spline([(.5, .94), (.487, .915), (.5, .87), (.513, .915), (.5, .94)], 5), '#FFF6D0')
    p.poly([(.445, 1.09), (.555, 1.09), (.54, 1.11), (.46, 1.11)], '#1B0B0A')
    p.ring(.565, 1.10, .022, '#1B0B0A', .006)
    p.block('JANE EYRE', .5, .105, .84, .165, 'LibreBaskerville', CREAM, 1.0)
    p.text('CHARLOTTE BRONTË', .5, .305, .046, 'LibreBaskerville', '#D9A25C', track=.010)


@cover('Pride and Prejudice', 'Jane Austen', 'jacket', '#E3C5BC')
def _(p, r):
    p.im.paste((230, 203, 193), (0, 0) + p.im.size)
    for i in range(26): p.rect(i * .04, 0, i * .04 + .012, 1.5, '#DDB9AE')
    for x, pts, fl in ((.275, WOMAN, True), (.725, MAN, False)):
        p.disc(x, .84, .205, '#4B2A33', .27)
        p.disc(x, .84, .190, '#F6EDDD', .253)
        s = p.layer()
        silhouette(s, pts, x - .175, .665, .35, 255, fl)
        m = p.layer()
        m.disc(x, .84, .190, 255, .253)
        p.stamp(s, '#231519', inside=m)
        p.ring(x, .84, .197, GILT, .008, .262)
    s = mirror(p, lambda q: [q.brush([(.5, .505), (.40, .47), (.33, .52), (.42, .54), (.5, .505)], .012, .012, 255),
            q.brush([(.5, .51), (.44, .56), (.30, .585)], .012, .020, 255)])
    p.stamp(s, '#8E3A46')
    p.disc(.5, .507, .017, '#8E3A46')
    p.block('Pride & Prejudice', .5, .165, .86, .17, 'GreatVibes', '#4B2A33', 1.0)
    p.text('JANE AUSTEN', .5, 1.27, .074, 'CormorantSC', '#4B2A33', track=.02)


@cover('The Diary of Samuel Pepys', 'Samuel Pepys', 'leather', '#5C3720')
def _(p, r):
    gilt_border(p, inset=.04, gap=.022)
    p.round_rect(.20, .30, .80, .62, .012, '#5E1814'); p.round_rect(.212, .312, .788, .608, .008, GILT, .003)
    p.block('THE DIARY OF', .5, .345, .42, .042, 'IMFellSC', GILT, 1.0); p.block('SAMUEL\nPEPYS', .5, .40, .48, .082, 'IMFellSC', GILT, 1.02)
    p.brush([(.34, 1.22), (.44, 1.00), (.64, .76)], .003, .004, GILT)
    for i in range(26):
        t = .25 + i * .029
        q = spline([(.34, 1.22), (.44, 1.00), (.64, .76)], 14)[int(t * 28)]
        w = .085 * math.sin(math.pi * min(1, (t - .2) / .85)) + .012
        p.brush([q, (q[0] - w * .5, q[1] - w * .75)], .008, .001, GILT, curved=False)
        p.brush([q, (q[0] + w * .95, q[1] - w * .15)], .008, .001, GILT, curved=False)
    p.line(spline([(.34, 1.22), (.42, 1.235), (.50, 1.20), (.58, 1.24), (.68, 1.21)], 8), GILT, .004)


@cover('Frankenstein', 'Mary Shelley', 'jacket', '#2D4757')
def _(p, r):
    p.grad([(0, '#0F1D2B'), (.6, '#456B7E'), (1, '#A9C2C6')])
    for k, (y, c, sc) in enumerate(((.86, '#6E93A3', .30), (1.0, '#A9C5CC', .34), (1.18, '#DCE8E6', .24))):
        x = -.15
        while x < 1.1:
            w = r.uniform(.16, .30) * (1 + k * .3); h = sc * r.uniform(.5, 1.1); ax = x + w * r.uniform(.35, .65)
            p.poly([(x - .05, y + .25), (ax, y - h), (x + w + .05, y + .25)], c)
            p.poly([(ax, y - h), (x + w + .05, y + .25), (ax + w * .08, y + .02), (ax - w * .06, y - h * .4)], blend(c, '#24394A', .42))
            x += w * .75
        p.rect(0, y + .20, 1, 1.5, c)
    p.line([(.62, .40), (.55, .54), (.615, .535), (.50, .73), (.565, .72), (.475, .885)], '#F4F2D8', .012); p.glow(.55, .62, .28, '#DCEBF0', .5)
    p.brush([(.62, 1.31), (.622, 1.255)], .030, .020, '#14202B', curved=False)
    p.disc(.623, 1.237, .012, '#14202B')
    p.line([(.61, 1.27), (.592, 1.31)], '#14202B', .006)
    p.line([(.634, 1.27), (.654, 1.305)], '#14202B', .006)
    p.block('FRANKENSTEIN', .5, .11, .88, .14, 'Oswald', '#F4F2D8', 1.0)
    p.text('OR, THE MODERN PROMETHEUS', .5, .268, .036, 'Oswald', '#A9C5CC', track=.016)
    p.text('MARY SHELLEY', .5, 1.43, .054, 'Oswald', '#14202B', track=.02)


@cover('Dracula', 'Bram Stoker', 'jacket', '#17131A')
def _(p, r):
    p.grad([(0, '#0E0B12'), (.7, '#3A1F2C'), (1, '#0C090E')])
    p.disc(.56, .72, .255, '#B3261C')
    a = p.array()
    n = noise(1152, 768, 160, 3, 4)
    m = p.layer()
    m.disc(.56, .72, .255, 255)
    mm = (np.asarray(m.im) / 255. * smooth(n, .45, .9) * .4)[..., None]
    p.put(a * (1 - mm) + np.array([.35, .05, .06]) * mm)
    K = '#0B080D'
    p.poly([(.26, 1.5), (.36, 1.16), (.41, 1.10), (.41, .80), (.395, .80), (.395, .755), (.415, .755), (.415, .775), (.435, .775), (.435, .755),
            (.455, .755), (.455, .775), (.475, .775), (.475, .755), (.495, .755), (.495, .80), (.48, .80), (.48, 1.02), (.56, 1.02), (.56, .95),
            (.60, .87), (.64, .95), (.64, 1.10), (.76, 1.22), (.86, 1.5)], K)
    p.poly([(.395, .757), (.445, .62), (.495, .757)], K)
    p.rect(.438, .86, .452, .895, '#F0B757'); p.rect(.593, .985, .605, 1.012, '#F0B757')
    for x, y, s in ((.22, .60, .055), (.33, .50, .038), (.80, .58, .046), (.68, .50, .030), (.14, .76, .032)):
        w = mirror_wing(x, y, s); p.poly(w, K)
    p.block('Dracula', .5, .10, .84, .26, 'UnifrakturCook', '#C63A2A', 1.0); p.text('BRAM STOKER', .5, 1.41, .056, 'CormorantSC', CREAM, track=.022)


def mirror_wing(x, y, s):
    """Outline of a bat."""
    h = [(0, -.10), (.10, -.28), (.16, -.12), (.45, -.38), (1.0, -.30), (.78, .02), (.62, -.05), (.48, .14), (.32, .02), (.14, .20), (0, .34)]
    return [(x + a * s, y + b * s) for a, b in h] + [(x - a * s, y + b * s) for a, b in h[::-1]]


@cover('The Picture of Dorian Gray', 'Oscar Wilde', 'jacket', '#59462F')
def _(p, r):
    p.im.paste((46, 58, 52), (0, 0) + p.im.size)
    for i in range(7):
        for j in range(11): p.leaf(.02 + i * .16 + (j % 2) * .08, .06 + j * .14, .06, .035, -90, '#35443C')
    s = p.layer()
    s.rect(.165, .52, .835, 1.30, 255)
    p.stamp(s, '#8E6B2C')
    p.rect(.19, .545, .81, 1.275, '#C99A45')
    p.rect(.225, .58, .775, 1.24, '#7D5B22')
    p.rect(.24, .595, .76, 1.225, '#1C1411')
    for x in (.165, .835):
        for y in (.52, 1.30): [p.disc(*polar(x, y, .035, k * 60), .026, '#C99A45') for k in range(6)]; p.disc(x, y, .024, '#E3BC6B')
    for i in range(12): p.disc(.24 + i * .0475, .533, .010, '#E3BC6B'); p.disc(.24 + i * .0475, 1.288, .010, '#E3BC6B')
    p.glow(.5, .86, .26, '#6B4A34', .8)
    for a, c in ((-90, '#E7D3D8'), (-18, '#D9B6C4'), (54, '#D9B6C4'), (126, '#D9B6C4'), (198, '#D9B6C4')):
        p.leaf(.5, .84, .125, .095, a, c, '#A8637E')
    p.leaf(.5, .83, .075, .055, 90, '#7C2B4C')
    p.disc(.5, .84, .016, '#F0D27A')
    p.brush([(.5, .92), (.48, 1.06), (.44, 1.2)], .008, .006, '#55703F')
    p.leaf(.475, 1.08, .12, .035, -150, '#55703F')
    p.leaf(.465, 1.14, .12, .035, -30, '#46603A')
    p.block('THE PICTURE OF', .5, .115, .62, .058, 'BodoniModa', '#E3BC6B', 1.0, .01)
    p.block('DORIAN GRAY', .5, .195, .84, .135, 'BodoniModa', CREAM, 1.0)
    p.text('OSCAR WILDE', .5, 1.405, .050, 'BodoniModa', '#E3BC6B', track=.02)


@cover('Treasure Island', 'Robert Louis Stevenson', 'jacket', '#7FA3A0')
def _(p, r):
    p.im.paste((139, 172, 166), (0, 0) + p.im.size)
    for j in range(34):
        y = .40 + j * .034; p.line([(x / 24, y + .004 * math.sin(x * 1.3 + j)) for x in range(25)], '#7C9F9A', .002)
    isle = spline([(.30, .66), (.42, .56), (.58, .60), (.70, .56), (.80, .68), (.74, .80), (.80, .93), (.72, 1.08), (.58, 1.12), (.50, 1.22),
            (.36, 1.16), (.32, 1.02), (.22, .94), (.26, .80)], 9, True)
    for w, c in ((.050, '#9DBDB5'), (.024, '#B8D0C4')): p.line(isle, c, w, True)
    p.poly(isle, '#E8D5A2'); p.line(isle, '#5A3D22', .006, True)
    for x, y, s in ((.55, .74, .07), (.62, .77, .055), (.47, .78, .05)):
        p.line([(x - s, y + s * .7), (x, y - s * .5), (x + s, y + s * .7)], '#5A3D22', .006)
        [p.line([(x + s * .15 * k, y - s * .3 + s * .28 * k), (x + s * .15 * k, y + s * .6)], '#5A3D22', .003) for k in range(1, 5)]
    for i in range(16):
        x, y = r.uniform(.34, .48), r.uniform(.90, 1.10)
        p.line([(x, y), (x, y - .03)], '#5A3D22', .004)
        p.disc(x, y - .036, .014, '#7D8B4E')
    q = spline([(.72, .98), (.62, .93), (.56, 1.0), (.46, .96), (.42, .86), (.36, .82)], 8)
    for i in range(0, len(q) - 2, 4): p.line(q[i:i + 3], '#A8281E', .008)
    p.line([(.33, .79), (.39, .85)], '#A8281E', .014); p.line([(.39, .79), (.33, .85)], '#A8281E', .014)
    for k in range(8):
        p.brush([(.85, 1.26), polar(.85, 1.26, .075 if k % 2 == 0 else .045, k * 45 - 90)], .022, .001, '#5A3D22' if k % 2 == 0 else '#A8281E',
                curved=False)
    ship(p, .15, .54, .15, '#3B2A1A')
    p.block('TREASURE\nISLAND', .5, .085, .86, .17, 'Rye', '#3B2A1A', .92)
    p.text('ROBERT LOUIS STEVENSON', .5, 1.42, .046, 'IMFellSC', '#3B2A1A', track=.006)


@cover('The Moonstone', 'Wilkie Collins', 'jacket', '#1C1D3D')
def _(p, r):
    p.grad([(0, '#12132C'), (.65, '#2B2D5E'), (1, '#5B4A5E')]); stars(p, r, 80, 1.1, '#CFC8DD'); p.glow(.5, .83, .52, '#D9A94A', .62, 1.7)
    T = [(.26, .75), (.36, .66), (.50, .63), (.64, .66), (.74, .75)]
    B = (.5, 1.08)
    m = [(.26, .75), (.385, .765), (.5, .775), (.615, .765), (.74, .75)]
    cs = ['#F6D98A', '#E9B54B', '#FFF0B8', '#D99C35', '#F2C968', '#C98A2B', '#FBE3A0', '#B97722']
    for i in range(4): p.poly([T[i], T[i + 1], m[i + 1], m[i]], cs[i]); p.poly([m[i], m[i + 1], B], cs[i + 4])
    for q in ([T[0]] + [B], [T[4]] + [B], m, T, [m[1], B], [m[2], B], [m[3], B], [T[1], m[1]], [T[2], m[2]], [T[3], m[3]]):
        p.line(q, '#FFF6D8', .0025)
    for i in range(3):
        y = 1.20 + i * .09
        p.poly([(0, 1.5), (0, y + .05)] + spline([(0, y + .05), (.3, y - .02 + i * .02), (.65, y + .05), (1, y)], 8) + [(1, 1.5)],
                ('#3E3350', '#2C2440', '#1A1630')[i])
    p.block('THE MOONSTONE', .5, .13, .86, .13, 'Cinzel', '#F6E6B8', 1.0); p.text('WILKIE COLLINS', .5, .30, .050, 'Cinzel', '#D9A94A', track=.014)


@cover('The Time Machine', 'H. G. Wells', 'cloth', '#27473F')
def _(p, r):
    c = '#D8C79A'
    for i, (q, a0, a1, w) in enumerate(((.40, 200, 520, .010), (.35, 0, 360, .004), (.30, 140, 430, .016), (.24, 0, 360, .004), (.20, 300, 560, .010),
            (.14, 0, 360, .006))):
        p.arc(.5, .84, q, a0, a1, GILT if i % 2 == 0 else c, w)
    for k in range(60):
        a = k * 6
        L = .030 if k % 5 == 0 else .014
        p.line([polar(.5, .84, .35, a), polar(.5, .84, .35 - L, a)], c, .005 if k % 5 == 0 else .0025)
    for k in range(12): p.disc(*polar(.5, .84, .27, k * 30), .009, GILT)
    p.brush([(.5, .84), polar(.5, .84, .325, -58)], .020, .002, GILT, curved=False)
    p.brush([(.5, .84), polar(.5, .84, .22, 100)], .024, .002, c, curved=False)
    p.disc(.5, .84, .028, GILT)
    p.disc(.5, .84, .011, '#27473F')
    p.block('THE TIME MACHINE', .5, .145, .82, .13, 'Federo', c, 1.0)
    p.text('AN INVENTION', .5, .285, .042, 'Federo', GILT, track=.03)
    p.text('H. G. WELLS', .5, 1.365, .064, 'Federo', c, track=.02)


@cover('The Invisible Man', 'H. G. Wells', 'jacket', '#D8D6CC')
def _(p, r):
    p.grad([(0, '#DEDCD2'), (1, '#BEBBAF')]); K = '#1E1D1F'
    p.poly(spline([(.32, .70), (.335, .56), (.42, .50), (.50, .515), (.58, .50), (.665, .56), (.68, .70)], 7), K)
    p.poly(spline([(.20, .715), (.32, .69), (.68, .69), (.80, .715), (.66, .745), (.34, .745)], 7, True), K)
    p.rect(.325, .655, .675, .69, '#6B2B2B')
    for x in (.415, .585):
        p.disc(x, .865, .064, K)
        p.ring(x, .865, .070, '#8F8B7E', .008)
        p.poly([(x - .035, .89), (x - .01, .825), (x + .012, .825), (x - .012, .89)], '#55534F')
    p.arc(.5, .87, .028, 200, 340, '#8F8B7E', .009)
    p.poly(spline([(.27, 1.12), (.36, 1.06), (.50, 1.085), (.64, 1.06), (.73, 1.12), (.72, 1.21), (.5, 1.245), (.28, 1.21)], 8, True), '#7A2F2C')
    p.poly(spline([(.56, 1.18), (.64, 1.20), (.70, 1.36), (.60, 1.40)], 6, True), '#8E3B36')
    for i in range(5):
        p.line([(.605 + i * .021, 1.385 - i * .006), (.605 + i * .022, 1.415 - i * .006)], '#7A2F2C', .006)
        p.line(spline([(.30 + i * .008, 1.13 + i * .016), (.5, 1.105 + i * .028), (.70 - i * .008, 1.13 + i * .016)], 6), '#93433D', .003)
    p.block('THE INVISIBLE MAN', .5, .13, .86, .13, 'ArimoB', K, 1.0); p.text('H. G. WELLS', .5, .275, .058, 'Arimo', '#6B2B2B', track=.03)


@cover('A Study in Scarlet', 'A. Conan Doyle', 'jacket', '#EDEAE0')
def _(p, r):
    p.im.paste((238, 235, 225), (0, 0) + p.im.size)
    for i in range(46):
        x = .03 + i * .0208
        p.line(spline([(x, -.02), (x + r.uniform(-.006, .006), .5), (x + r.uniform(-.006, .006), 1.0), (x + r.uniform(-.004, .004), 1.52)], 8),
                '#D9D4C5', .0035)
    q = spline([(.62, -.02), (.60, .40), (.66, .62), (.50, .78), (.33, .70), (.36, .56), (.54, .58), (.62, .76), (.58, .96), (.40, 1.06), (.44, 1.20),
            (.60, 1.26), (.56, 1.52)], 18)
    p.line([(a + .006, b + .008) for a, b in q], '#B9B3A2', .010)
    p.line(q, '#C21F1A', .011)
    p.rect(.0, .13, 1, .36, '#EEEBE1')
    p.block('A STUDY IN SCARLET', .5, .16, .86, .12, 'LibreBaskerville', '#17161A', 1.0)
    p.text('A. CONAN DOYLE', .5, .305, .048, 'LibreBaskerville', '#C21F1A', track=.014)


@cover('Moby-Dick', 'Herman Melville', 'cloth', '#2D5257')
def _(p, r):
    c = '#E6DDC2'
    s = mirror(p, lambda q: q.poly(spline([(.5, 1.10), (.455, 1.04), (.462, .90), (.40, .78), (.24, .69), (.10, .70), (.21, .635), (.36, .62),
            (.46, .675), (.5, .72), (.5, .9)], 8), 255))
    p.stamp(s, c)
    p.line([(.5, .74), (.5, 1.0)], '#2D5257', .004)
    for i in range(7):
        w = .17 + i * .055
        y = 1.075 + i * .042
        p.brush([(.5 - w, y), (.5, y + .016 + .002 * i), (.5 + w, y)], .001, .001, c, mid=.012 - i * .001)
    for x, y in ((.40, 1.0), (.36, .95), (.61, 1.01), (.65, .94), (.42, .93), (.585, .92)): p.disc(x, y, .009, c)
    p.block('MOBY-DICK', .5, .17, .82, .165, 'PlayfairSC', c, 1.0)
    p.text('OR, THE WHALE', .5, .37, .054, 'PlayfairSC', GILT, track=.02)
    p.text('HERMAN MELVILLE', .5, 1.405, .052, 'PlayfairSC', c, track=.010)
    p.frame(.045, c, .005)


@cover('Songs of Innocence and of Experience', 'William Blake', 'paper', '#E6D8B4')
def _(p, r):
    p.grad([(0, '#EADFC0'), (.5, '#EFD9A4'), (1, '#D98F52')])
    s = p.layer()
    for i in range(34):
        x = r.uniform(.02, .98)
        h = r.uniform(.25, .95) * (1.15 - .5 * math.sin(math.pi * x))
        s.brush([(x, 1.52), (x + r.uniform(-.07, .07), 1.52 - h * .5), (x + r.uniform(-.09, .09), 1.52 - h)], r.uniform(.05, .10), .002,
                int(r.uniform(70, 170)))
    p.stamp(s, '#C8472A', .75, .004); p.stamp(s, '#F2C14E', .35, .02)
    for x0, sg in ((.10, 1), (.90, -1)):
        q = spline([(x0, 1.46), (x0 + .05 * sg, 1.15), (x0 - .04 * sg, .85), (x0 + .05 * sg, .55), (x0, .22)], 16); p.line(q, '#3F5B39', .007)
        for k in range(4, len(q), 5): p.leaf(q[k][0], q[k][1], .075, .032, -90 + sg * r.uniform(20, 75), r.choice(['#4F7244', '#6C8C4B', '#3F5B39']));
    p.block('SONGS', .5, .15, .60, .125, 'IMFellSC', '#3A2A1C', 1.0)
    y = p.block('of Innocence\nand of Experience', .5, .285, .66, .088, 'IMFellItalic', '#3A2A1C', 1.02)
    p.text('William Blake', .5, y + .06, .062, 'IMFellItalic', '#8A2F1E')
    birds(p, [(.40, .66), (.58, .62), (.50, .72)], .035, '#3A2A1C')


@cover('The Rime of the Ancient Mariner', 'S. T. Coleridge', 'jacket', '#A84A2A')
def _(p, r):
    p.grad([(0, '#C8632F'), (.5, '#E79A4B'), (.655, '#F2BE6A'), (.66, '#7C3622'), (1, '#4A1F18')])
    p.disc(.5, .82, .20, '#F9E3A8'); p.rect(0, .99, 1, 1.0, '#5E281C')
    for i in range(12):
        y = 1.015 + i * .035
        w = .19 - i * .009 + r.uniform(-.02, .02)
        p.brush([(.5 - w, y), (.5, y), (.5 + w, y)], .001, .001, '#F0B262', mid=.012)
    K = '#241010'
    p.poly(spline([(.20, .93), (.30, .99), (.72, .99), (.80, .92), (.70, .945), (.34, .95)], 5, True), K)
    for x, h in ((.36, .42), (.51, .50), (.65, .38)):
        p.line([(x, .96), (x, .96 - h)], K, .008)
        [p.line([(x - w, .96 - h * t), (x + w, .96 - h * t)], K, .005) for t, w in ((.45, .070), (.66, .056), (.86, .040))]
        p.line([(x, .96 - h), (x + .11, .95)], K, .002); p.line([(x, .96 - h), (x - .10, .95)], K, .002)
    p.brush([(.60, .43), (.68, .405), (.76, .43)], .004, .020, CREAM)
    p.brush([(.92, .42), (.84, .40), (.76, .43)], .004, .020, CREAM)
    p.brush([(.745, .425), (.79, .445)], .020, .006, CREAM, curved=False)
    p.block('THE RIME OF THE', .5, .075, .66, .062, 'AlmendraSC', K, 1.0)
    p.block('ANCIENT MARINER', .5, .150, .88, .118, 'AlmendraSC', K, 1.0)
    p.text('S. T. COLERIDGE', .5, 1.43, .054, 'AlmendraSC', '#F2BE6A', track=.012)


@cover('The Raven and Other Poems', 'Edgar Allan Poe', 'jacket', '#85888A')
def _(p, r):
    p.grad([(0, '#A3A5A2'), (1, '#6A6D70')]); s = p.layer(); s.disc(.55, .82, .30, 255); p.stamp(s, '#D6D3C6', 1, .01); K = '#141417'
    p.brush([(-.02, 1.18), (.30, 1.10), (.70, 1.13), (1.02, 1.05)], .040, .022, K)
    s = p.layer()
    s.tree(.22, 1.12, .10, 255, stream('twig', 2), deg=-120, w=.014, depth=6, spread=28)
    s.tree(.86, 1.08, .09, 255, stream('twig', 7), deg=-60, w=.012, depth=6, spread=28)
    p.stamp(s, K)
    p.poly(spline([(.40, .66), (.44, .605), (.52, .60), (.575, .64), (.62, .74), (.675, .86), (.74, 1.00), (.80, 1.14), (.70, 1.13), (.62, 1.05),
            (.54, 1.06), (.455, 1.02), (.41, .92), (.405, .80), (.415, .72)], 8, True), K)
    p.poly([(.425, .628), (.30, .665), (.32, .682), (.42, .690)], K)
    p.disc(.468, .642, .009, '#D6D3C6')
    p.line([(.50, 1.05), (.49, 1.115)], K, .011)
    p.line([(.56, 1.055), (.555, 1.12)], K, .011)
    for i in range(6): p.line([(.54 + i * .018, .80 + i * .035), (.64 + i * .02, .98 + i * .022)], '#34353B', .0035)
    p.block('THE RAVEN', .5, .12, .84, .145, 'UncialAntiqua', K, 1.0)
    p.text('and Other Poems', .5, .30, .066, 'IMFellItalic', K)
    p.text('Edgar Allan Poe', .5, 1.36, .066, 'UncialAntiqua', '#E9E5D8')


@cover('Goblin Market', 'Christina Rossetti', 'cloth', '#243A24')
def _(p, r):
    def fruit(x, y):
        k = r.random()
        if k < .32:
            [p.disc(x + (i - (3 - j) / 2) * .040, y + j * .036, .023,
                    r.choice(['#5C3B78', '#7A5597', '#4A2C63'])) for j in range(4) for i in range(4 - j)]
        elif k < .62:
            p.disc(x, y, .060, '#B8452E')
            p.disc(x - .018, y - .018, .018, '#DE8A62')
            p.poly([(x - .02, y - .054), (x, y - .09), (x + .02, y - .054)], '#8A2F20')
        elif k < .82: p.disc(x, y, .052, '#D9A441', .060); p.disc(x - .014, y - .02, .014, '#F2D58E')
        else: [p.disc(x + a, y + b, .028, '#A32638') for a, b in ((0, 0), (.045, .012), (.02, .045))]
        for a in (-150, -30, 80): p.leaf(x, y - .02, .105, .040, a + r.uniform(-20, 20), r.choice(['#55773F', '#6F8F4C', '#3E5F33']))
    for i in range(6):
        for x, y in ((.09 + i * .165, .10), (.09 + i * .165, 1.41)): fruit(x, y)
    for i in range(1, 8):
        for x in (.09, .91): fruit(x, .10 + i * .165)
    p.round_rect(.20, .30, .80, 1.20, .02, '#1C2E1C'); p.round_rect(.215, .315, .785, 1.185, .015, GILT, .005)
    p.block('GOBLIN\nMARKET', .5, .43, .50, .145, 'AlmendraSC', GILT, 1.0)
    fleuron(p, .5, .79, .050, GILT)
    p.block('CHRISTINA\nROSSETTI', .5, .92, .42, .068, 'AlmendraSC', GILT, 1.08)


@cover('A Child’s Garden of Verses', 'Robert Louis Stevenson', 'jacket', '#8FBFCB')
def _(p, r):
    p.grad([(0, '#6FAEC4'), (.7, '#CFE3DC'), (1, '#CFE3DC')])
    for x, y, s in ((.20, .62, .8), (.78, .50, 1.0), (.62, .80, .6)):
        [p.disc(x + a * s, y + b * s, q * s, '#F7F3E4') for a, b, q in ((-.08, .01, .05), (0, -.02, .07), (.08, .01, .05), (0, .025, .055),
                (-.12, .03, .03), (.12, .03, .03))]
    p.poly([(0, 1.5), (0, 1.20)] + spline([(0, 1.20), (.30, 1.10), (.65, 1.16), (1, 1.04)], 8) + [(1, 1.5)], '#7FA357')
    p.poly([(0, 1.5), (0, 1.36)] + spline([(0, 1.36), (.4, 1.28), (1, 1.36)], 8) + [(1, 1.5)], '#5F8644')
    for i in range(60): x, y = r.random(), r.uniform(1.32, 1.49); p.disc(x, y, .009, r.choice(['#F2D16B', '#E77A6A', '#F7F3E4', '#C98AB8']))
    p.poly([(.70, .56), (.80, .65), (.74, .80), (.64, .68)], '#D2402F')
    p.line([(.70, .56), (.74, .80)], '#8A2418', .004)
    p.line([(.64, .68), (.80, .65)], '#8A2418', .004)
    q = spline([(.74, .80), (.70, .90), (.76, .96), (.72, 1.03)], 8)
    p.line(q, '#8A2418', .004)
    [p.poly([(x - .02, y - .012), (x + .02, y + .012), (x + .02, y - .012), (x - .02, y + .012)], c) for (x, y),
            c in zip(q[5::7], ('#F2D16B', '#3F6FA8', '#F2D16B'))]
    p.line(spline([(.66, .70), (.50, .86), (.385, 1.02)], 8), '#5A5A50', .003)
    p.poly([(.30, 1.15), (.33, 1.03), (.37, 1.03), (.40, 1.15)], '#3F6FA8')
    p.disc(.35, 1.005, .030, '#E9BE98')
    p.disc(.345, .992, .031, '#7A4A2A', .022)
    p.line([(.365, 1.05), (.39, 1.015)], '#E9BE98', .012)
    p.line([(.335, 1.15), (.33, 1.19)], '#4A3528', .013)
    p.line([(.37, 1.15), (.375, 1.19)], '#4A3528', .013)
    p.block('A CHILD’S GARDEN', .5, .10, .86, .11, 'Goudy1911', '#1F3F52', 1.0)
    p.block('of Verses', .5, .22, .56, .115, 'Goudy1911', '#D2402F', 1.0)
    p.text('R. L. STEVENSON', .5, 1.435, .050, 'Goudy1911', CREAM, track=.010)


@cover('The Secret Garden', 'Frances Hodgson Burnett', 'jacket', '#7F4A38')
def _(p, r):
    for j in range(32):
        for i in range(-1, 8):
            c = blend('#8C4B36', '#6B3528', r.random())
            x = i * .15 + (j % 2) * .075
            p.rect(x + .004, j * .048 + .004, x + .146, j * .048 + .044, c)
    p.poly([(.30, 1.42), (.30, .84)] + [polar(.5, .84, .20, a) for a in range(180, 361, 12)] + [(.70, 1.42)], '#3B2219')
    p.poly([(.325, 1.42), (.325, .845)] + [polar(.5, .845, .175, a) for a in range(180, 361, 12)] + [(.675, 1.42)], '#3F6B4A')
    for x in (.395, .465, .535, .605): p.line([(x, .70), (x, 1.42)], '#2D5038', .004)
    for y in (.86, 1.28): p.rect(.325, y, .56, y + .022, '#20251F')
    p.ring(.625, 1.10, .020, '#20251F', .007); p.disc(.625, 1.16, .009, '#15130F')
    for i in range(420):
        x = r.random(); e = min(1, abs(x - .5) * 2.1); y = r.random() ** (1.5 - e) * (.42 + 1.0 * e ** 1.7) ;
        if .33 < x < .67 and y > .74: continue
        p.leaf(x, y, r.uniform(.035, .06), r.uniform(.03, .045), r.uniform(20, 160),
                r.choice(['#3F6B35', '#2C5128', '#56813F', '#70954F', '#26451F']))
    p.disc(.80, 1.045, .034, '#6D5138', .030)
    p.disc(.785, 1.055, .021, '#C9512B')
    p.disc(.775, 1.02, .020, '#6D5138')
    p.poly([(.757, 1.018), (.738, 1.026), (.758, 1.03)], '#2A2018')
    p.brush([(.82, 1.05), (.87, 1.075)], .018, .008, '#5B4230', curved=False)
    s = p.layer(); s.round_rect(.12, .30, .88, .60, .03, 255); p.stamp(s, '#F2E9CF', .96)
    p.block('The Secret Garden', .5, .335, .68, .11, 'CormorantSC', '#2C5128', 1.0)
    p.block('FRANCES HODGSON BURNETT', .5, .485, .62, .042, 'CormorantSC', '#7F3423', 1.0)


@cover('The Railway Children', 'E. Nesbit', 'jacket', '#3C5673')
def _(p, r):
    p.grad([(0, '#294260'), (.55, '#7F9AA8'), (.72, '#F0C58A'), (1, '#6B8456')])
    p.poly([(0, 1.5), (0, 1.02)] + spline([(0, 1.02), (.35, .96), (.7, 1.0), (1, .94)], 8) + [(1, 1.5)], '#5D7B55')
    V = '#5B4038'
    p.rect(0, 1.06, 1, 1.10, V)
    for i in range(6):
        x = .02 + i * .19
        p.poly([(x, 1.10), (x + .19, 1.10), (x + .19, 1.38), (x + .165, 1.38), (x + .165, 1.24)] + [polar(x + .095, 1.24, .07, a) for a in range(0,
                -181, -15)] + [(x + .025, 1.38), (x, 1.38)], V)
    p.poly([(0, 1.5), (0, 1.36), (.5, 1.33), (1, 1.37), (1, 1.5)], '#3F5A3C')
    K = '#1C2422'
    p.round_rect(.20, .945, .42, 1.015, .03, '#2E5A3E')
    p.rect(.40, .90, .50, 1.03, '#2E5A3E')
    p.rect(.42, .92, .47, .965, '#F6D58E')
    p.rect(.39, .885, .51, .902, K)
    p.rect(.18, 1.01, .50, 1.03, '#A8281E')
    p.poly([(.225, .945), (.232, .89), (.222, .885), (.262, .885), (.252, .89), (.258, .945)], K)
    p.disc(.33, .945, .018, GILT)
    for x in (.525, .705, .885):
        p.round_rect(x, .92, x + .165, 1.03, .008, '#7E2A22')
        [p.rect(x + .016 + k * .038, .94, x + .040 + k * .038, .975, '#F6D58E') for k in range(4)]
    for x in (.23, .30, .37, .45, .56, .65, .74, .83, .92): p.disc(x, 1.045, .021, K); p.disc(x, 1.045, .008, '#8E8E84')
    s = p.layer()
    [s.disc(.25 + t * .62, .86 - t * .16 + .016 * math.sin(t * 25), .024 + t * .060, int(235 - t * 130)) for t in (i / 30 for i in range(31))]
    p.stamp(s, '#F6EEDC', .95, .008)
    p.block('THE RAILWAY', .5, .115, .80, .12, 'Federo', CREAM, 1.0)
    p.block('CHILDREN', .5, .245, .80, .155, 'Federo', '#F0C58A', 1.0)
    p.text('E. NESBIT', .5, 1.44, .058, 'Federo', CREAM, track=.03)


@cover('Nonsense Songs', 'Edward Lear', 'jacket', '#23405C')
def _(p, r):
    p.grad([(0, '#1B3150'), (.68, '#3E6C8E'), (.69, '#245069'), (1, '#173748')]); stars(p, r, 60, .9, '#F5E7B0', .003, .007)
    p.disc(.5, .70, .165, '#F5E7B0')
    for i in range(9):
        y = 1.06 + i * .046
        w = .14 + .03 * i
        p.brush([(.5 - w, y), (.5 + r.uniform(-.03, .03), y), (.5 + w, y)], .001, .001, '#F5E7B0' if i < 4 else '#5E8FA6', mid=.010)
    p.poly(spline([(.22, 1.035), (.30, 1.14), (.70, 1.14), (.79, 1.02), (.66, 1.06), (.36, 1.065)], 7, True), '#7FA84A')
    p.line(spline([(.25, 1.055), (.36, 1.085), (.66, 1.08), (.77, 1.04)], 8), '#4E7230', .008)
    p.poly(spline([(.35, 1.07), (.34, .96), (.365, .88), (.42, .87), (.465, .90), (.475, 1.0), (.455, 1.07)], 6, True), '#7A5636')
    p.disc(.415, .955, .042, '#D9BE92', .062)
    for x in (.392, .438): p.disc(x, .908, .022, '#F7F0DA'); p.disc(x + .002, .908, .011, '#15130F')
    p.poly([(.409, .920), (.421, .920), (.415, .938)], '#E0A33A')
    p.poly([(.363, .89), (.372, .853), (.392, .876)], '#7A5636')
    p.poly([(.467, .895), (.458, .856), (.438, .876)], '#7A5636')
    cat(p, .60, 1.075, .205, '#1A1A20', 'sit'); p.disc(.583, .893, .006, '#CDE08A'); p.disc(.606, .893, .006, '#CDE08A')
    p.rect(.486, 1.0, .535, 1.07, '#E3A93D'); p.rect(.482, .985, .539, 1.003, '#F7F0DA')
    p.block('NONSENSE', .5, .10, .84, .15, 'PlayfairSC', '#F5E7B0', 1.0)
    p.block('SONGS', .5, .255, .56, .15, 'PlayfairSC', '#E98A5B', 1.0)
    p.text('EDWARD LEAR', .5, 1.42, .060, 'PlayfairSC', '#F5E7B0', track=.010)


@cover('The Snow Queen', 'Hans Christian Andersen', 'jacket', '#9FBCD0')
def _(p, r):
    p.grad([(0, '#5E86A6'), (.6, '#B6CFDD'), (1, '#E2ECEE')]); snow(p, r, 130, '#F4F8F8')
    for k in range(6):
        a = k * 60 - 90; c = '#FBFCFA'; p.line([(.5, .84), polar(.5, .84, .34, a)], c, .012)
        for d, L in ((.10, .055), (.17, .10), (.25, .075), (.31, .035)):
            x, y = polar(.5, .84, d, a); [p.brush([(x, y), polar(x, y, L, a + s * 58)], .010, .004, c, curved=False) for s in (-1, 1)]
        p.poly([polar(.5, .84, .050, a), polar(.5, .84, .085, a + 30), polar(.5, .84, .050, a + 60), (.5, .84)], '#D7E6EE')
        p.disc(*polar(.5, .84, .352, a), .013, c)
    p.disc(.5, .84, .020, '#5E86A6')
    p.block('THE SNOW QUEEN', .5, .135, .86, .13, 'Cinzel', '#F7FAF8', 1.0)
    p.text('HANS CHRISTIAN ANDERSEN', .5, 1.375, .044, 'Cinzel', '#33566F', track=.006)


@cover('Household Tales', 'The Brothers Grimm', 'jacket', '#1F2C2A')
def _(p, r):
    p.grad([(0, '#3D5A55'), (.62, '#A9B08A'), (1, '#1A2321')])
    p.glow(.52, 1.05, .34, '#F4C66A', .7)
    for k, (c, n, w0) in enumerate((('#6E7F6A', 15, .018), ('#42564A', 11, .032), ('#1A2321', 7, .062))):
        for i in range(n):
            x = (i + r.uniform(.2, .8)) / n
            if k == 2 and .28 < x < .74: continue
            w = w0 * r.uniform(.8, 1.3); p.brush([(x, 1.5), (x + r.uniform(-.02, .02), .8), (x + r.uniform(-.04, .04), -.02)], w * 1.4, w * .7, c)
            for _ in range(4):
                y = r.uniform(.35, .95)
                d = r.choice([-1, 1])
                p.brush([(x, y), (x + d * .07, y - .05), (x + d * r.uniform(.10, .18), y - r.uniform(.05, .13))], w * .4, .002, c)
        if k == 1:
            p.poly([(.40, 1.24), (.40, 1.08), (.64, 1.08), (.64, 1.24)], '#3A2A1E')
            p.poly([(.36, 1.09), (.44, .95), (.60, .95), (.68, 1.09)], '#2A1D15')
            p.rect(.575, .90, .605, .98, '#2A1D15')
            p.rect(.445, 1.12, .495, 1.175, '#FFD98A')
            p.rect(.545, 1.13, .59, 1.24, '#1C130E')
            s = p.layer()
            [s.disc(.59 + i * .012, .88 - i * .03, .012 + i * .004, 160 - i * 18) for i in range(8)]
            p.stamp(s, '#D6D3C6', .8, .006)
    p.poly([(0, 1.5), (0, 1.27)] + spline([(0, 1.27), (.35, 1.22), (.7, 1.23), (1, 1.30)], 8) + [(1, 1.5)], '#1A2321')
    p.block('Household Tales', .5, .12, .86, .16, 'UnifrakturCook', CREAM, 1.0)
    p.text('THE BROTHERS GRIMM', .5, 1.41, .050, 'IMFellSC', '#F4C66A', track=.010)


@cover('The Jungle Book', 'Rudyard Kipling', 'jacket', '#C7742C')
def _(p, r):
    p.im.paste((205, 122, 46), (0, 0) + p.im.size); K = '#1A1410'
    for sg in (0, 1):
        for i in range(13):
            y = .44 + i * .085
            X = lambda x: x if sg == 0 else 1 - x
            p.brush([(X(-.03), y - .02), (X(.14 + .05 * math.sin(i * 1.3)), y + .025), (X(.33 + .06 * math.sin(i * 2.1)), y + .01 * math.cos(i))],
                    .046, .002, K)
    for x in (.385, .615):
        p.poly(spline([(x - .075, .90), (x, .855), (x + .075, .90), (x, .935)], 6, True), '#F6E08A')
        p.disc(x, .895, .026, K, .034)
        p.disc(x - .008, .885, .007, '#FFF6D0')
        p.line(spline([(x - .085, .90), (x, .845), (x + .085, .90)], 8), K, .012)
    p.poly(spline([(.44, 1.06), (.5, 1.045), (.56, 1.06), (.53, 1.10), (.5, 1.115), (.47, 1.10)], 6, True), '#5A2A20')
    p.line(spline([(.5, 1.11), (.5, 1.15), (.44, 1.175)], 6), K, .008)
    p.line(spline([(.5, 1.15), (.56, 1.175)], 6), K, .008)
    for i in range(26):
        x = r.choice([r.uniform(-.02, .24), r.uniform(.76, 1.02)])
        p.leaf(x, 1.55, r.uniform(.25, .55), r.uniform(.05, .09), -90 + (.5 - x) * r.uniform(-20, 70), r.choice(['#2F5A33', '#477A3C', '#1F4227']),
                '#8FB060')
    p.rect(0, 0, 1, .42, '#1F4227')
    p.block('THE JUNGLE BOOK', .5, .115, .84, .14, 'Federo', '#F6E08A', 1.0)
    p.text('RUDYARD KIPLING', .5, .305, .054, 'Federo', '#E99A4B', track=.014)


@cover('Dubliners', 'James Joyce', 'jacket', '#59697A')
def _(p, r):
    p.grad([(0, '#39475A'), (.7, '#8796A0'), (1, '#C9CFD0')])
    for sg in (0, 1):
        X = lambda x: x if sg == 0 else 1 - x
        for i in range(4):
            x0, x1 = i * .115, (i + 1) * .115
            t0, t1 = .50 + x0 * .75, .50 + x1 * .75
            b0, b1 = 1.36 - x0 * .42, 1.36 - x1 * .42
            p.poly([(X(x0), t0), (X(x1), t1), (X(x1), b1), (X(x0), b0)], blend('#2B3542', '#4B5866', i / 4))
            [p.poly([(X(x0 + .03), t0 + .10 + k * .19), (X(x0 + .085), t0 + .13 + k * .18), (X(x0 + .085), t0 + .23 + k * .17),
                    (X(x0 + .03), t0 + .22 + k * .18)], '#F0C878' if (i * 3 + k * 5 + sg) % 7 == 1 else '#1F2731') for k in range(3)]
    p.poly([(0, 1.5), (0, 1.36), (.46, 1.165), (.54, 1.165), (1, 1.36), (1, 1.5)], '#DCE0DE')
    p.glow(.66, .93, .24, '#FFE9B0', .85); lamp_post(p, .66, 1.32, .46, '#161B22', '#FFF3CE'); snow(p, r, 420, '#F7F8F4')
    p.block('DUBLINERS', .5, .12, .86, .17, 'LibreCaslonText', CREAM, 1.0)
    p.text('JAMES JOYCE', .5, .315, .058, 'LibreCaslonText', '#F0C878', track=.02)


@cover('A Shropshire Lad', 'A. E. Housman', 'jacket', '#7E95A0')
def _(p, r):
    p.grad([(0, '#6C8794'), (1, '#A9BCC0')])
    B = '#3A2A24'
    q = spline([(1.03, 1.30), (.82, 1.08), (.58, .96), (.34, .82), (.10, .60)], 14)
    p.brush([(1.03, 1.30), (.82, 1.08), (.58, .96), (.34, .82), (.10, .60)], .040, .008, B)
    tw = [q]
    for i, (L, a) in ((8, (.26, -100)), (16, (.30, -95)), (24, (.30, -70)), (30, (.26, 150)), (38, (.24, -95)), (20, (.24, 140))):
        x, y = q[i]
        e = polar(x, y, L, a)
        t = spline([(x, y), ((x + e[0]) / 2 + .02, (y + e[1]) / 2 - .01), e], 10)
        p.brush(t, .012, .004, B, curved=False)
        tw.append(t)
    for t in tw:
        for x, y in t[3::3]:
            x += r.uniform(-.03, .03); y += r.uniform(-.03, .03); s = r.uniform(.030, .043); a0 = r.uniform(0, 72)
            for k in range(5): cx, cy = polar(x, y, s * .62, a0 + k * 72); p.disc(cx, cy, s * .52, '#FBF3EE' if r.random() < .75 else '#F3D9DC')
            [p.line([(x, y), polar(x, y, s * .55, a0 + k * 45)], '#C77F86', .002) for k in range(8)]; p.disc(x, y, s * .16, '#D9A94A')
    for _ in range(22): p.disc(r.random(), r.uniform(.9, 1.35), .010, '#FBF3EE', .007)
    p.block('A SHROPSHIRE LAD', .5, .13, .86, .13, 'SortsMillGoudy', '#1F2F38', 1.0)
    p.text('A. E. HOUSMAN', .5, 1.405, .054, 'SortsMillGoudy', '#1F2F38', track=.014)


@cover('British Birds', 'Thomas Bewick', 'paper', '#DCD2B4')
def _(p, r):
    p.frame(.05, '#3A3226', .004); K = '#2B241B'
    p.brush([(.12, 1.07), (.40, 1.02), (.70, 1.05), (.90, .98)], .022, .012, '#5A4A35')
    [p.leaf(x, y, .075, .030, a, '#66744A', '#3E4A2C') for x, y, a in ((.20, 1.05, -60), (.30, 1.035, 50), (.76, 1.04, -50), (.84, 1.01, 40),
            (.88, .985, -20))]
    p.poly(spline([(.29, .72), (.345, .655), (.42, .655), (.48, .71), (.58, .75), (.68, .83), (.80, .93), (.835, .985), (.78, .975), (.66, .925),
            (.55, .965), (.42, .955), (.34, .89), (.315, .80)], 9, True), '#7A5A3A')
    p.poly(spline([(.315, .775), (.37, .765), (.45, .85), (.50, .945), (.42, .955), (.34, .89)], 8, True), '#C4552E')
    p.poly(spline([(.40, .93), (.50, .90), (.57, .955), (.47, .965)], 7, True), '#E9DEC0')
    p.poly(spline([(.46, .76), (.58, .79), (.72, .895), (.60, .885), (.50, .85)], 8, True), '#5E4329')
    [p.line([(.50 + i * .028, .795 + i * .012), (.58 + i * .026, .865 + i * .008)], '#8E6D4A', .003) for i in range(6)]
    p.poly([(.298, .705), (.245, .722), (.297, .735)], K); p.disc(.347, .706, .012, K); p.disc(.344, .702, .0035, CREAM)
    for x in (.46, .52): p.line([(x, .955), (x - .008, 1.035)], K, .006); p.line([(x - .03, 1.035), (x + .015, 1.035)], K, .006)
    s = p.layer()
    [s.line([(x, y), (x + .018, y + .010)], 200, .002) for x, y in ((r.uniform(.33, .72), r.uniform(.68, .94)) for _ in range(150))]
    p.stamp(s, K, .28)
    p.block('A HISTORY OF', .5, .125, .5, .046, 'IMFellSC', K, 1.0)
    p.block('BRITISH BIRDS', .5, .185, .80, .13, 'IMFellSC', K, 1.0)
    p.line([(.30, .345), (.70, .345)], K, .003)
    p.text('The Figures Engraved on Wood', .5, .40, .048, 'IMFellItalic', K)
    p.text('THOMAS BEWICK', .5, 1.265, .062, 'IMFellSC', K, track=.006)
    p.text('NEWCASTLE', .5, 1.36, .036, 'IMFellSC', K, track=.02)


@cover('The Complete Herbal', 'Nicholas Culpeper', 'cloth', '#4C4E2C')
def _(p, r):
    p.brush([(.5, 1.12), (.49, .85), (.505, .56)], .012, .005, GILT)
    for i in range(8):
        y = 1.02 - i * .058; s = 1 - i * .085
        for sd in (-1, 1): p.leaf(.497, y, .20 * s, .070 * s, -90 + sd * (62 - i * 3), GILT, '#4C4E2C')
    for a in range(-160, -19, 14): x, y = polar(.505, .56, .070, a); p.line([(.505, .56), (x, y)], GILT, .003); p.star(x, y, .017, GILT, 5, .55)
    for i in range(9):
        a = 90 + (i - 4) * 17
        x, y = polar(.5, 1.12, .15 - abs(i - 4) * .012, a)
        p.brush([(.5, 1.115), ((.5 + x) / 2 + .012 * math.sin(i * 2), (1.115 + y) / 2), (x, y)], .009, .001, GILT)
    p.frame(.05, GILT, .007, .03)
    p.frame(.075, GILT, .003, .02)
    p.block('THE COMPLETE HERBAL', .5, .18, .76, .11, 'IMFellSC', GILT, 1.0)
    p.text('of Nicholas Culpeper', .5, .315, .060, 'IMFellItalic', GILT)
    p.text('PHYSICK & ASTROLOGY', .5, 1.355, .040, 'IMFellSC', GILT, track=.012)


@cover('Ghost Stories of an Antiquary', 'M. R. James', 'jacket', '#3B4042')
def _(p, r):
    p.grad([(0, '#23282B'), (.52, '#747C7A'), (.56, '#A9AB9C'), (.57, '#6D685A'), (1, '#2A2824')])
    for i in range(8):
        t = i / 8
        x = .60 + .44 * t ** 1.4
        y = .86 + .60 * t ** 1.5
        h = .05 + .20 * t
        p.rect(x - .006 - .016 * t, y - h, x + .006 + .016 * t, y, '#171614')
    s = p.layer()
    s.brush([(.425, 1.09), (.418, .99), (.43, .90), (.445, .842)], .085, .030, 150, mid=.058)
    s.disc(.447, .838, .019, 190, .024)
    s.brush([(.43, .91), (.475, .955), (.525, .945)], .026, .004, 120)
    s.brush([(.425, .92), (.375, .985), (.335, .99)], .026, .003, 110)
    [s.brush([(.40 + i * .018, .95), (.385 + i * .026, 1.12)], .004, .010, 215 if i % 2 else 60, curved=False) for i in range(4)]
    p.stamp(s, '#EDEBDF', .9, .006)
    s = p.layer()
    s.disc(.42, 1.105, .075, 255, .010)
    p.stamp(s, '#23211D', .55, .008)
    p.poly([(.18, 1.27), (.52, 1.245), (.53, 1.30), (.33, 1.312), (.27, 1.345), (.20, 1.335)], '#8E6A33')
    p.disc(.225, 1.305, .034, '#A98042')
    p.rect(.34, 1.258, .375, 1.284, '#2A2118')
    p.ring(.16, 1.315, .022, '#8E6A33', .008)
    p.line([(.20, 1.275), (.52, 1.252)], '#D9B56B', .004)
    p.block('GHOST STORIES', .5, .115, .86, .13, 'IMFellSC', '#E9E6D8', 1.0)
    p.text('of an Antiquary', .5, .285, .078, 'IMFellItalic', '#D9B56B')
    p.text('M. R. JAMES', .74, 1.42, .056, 'IMFellSC', '#E9E6D8', track=.012)


@cover('The Canterbury Tales', 'Geoffrey Chaucer', 'jacket', '#7E1F1C')
def _(p, r):
    p.im.paste((133, 33, 29), (0, 0) + p.im.size)
    for i in range(12):
        for j in range(18): p.star(.045 + i * .083, .045 + j * .083, .013, '#94342B', 4, .35, 0 if (i + j) % 2 else 45)
    p.rect(0, .62, 1, 1.18, '#E9D9AE'); [p.rect(0, y, 1, y + .012, GILT) for y in (.62, 1.168)]
    p.poly([(0, 1.168), (0, 1.09)] + spline([(0, 1.09), (.3, 1.06), (.7, 1.085), (1, 1.05)], 8) + [(1, 1.168)], '#6E7F45')
    for i, x in enumerate((.17, .42, .68, .92)):
        c = ('#5B3A22', '#2B2A2C', '#8A6B45', '#4A2A1C')[i]; g = 1.075; robe = ('#2E4C7A', '#7E1F1C', '#3F6B3A', '#C9A24A')[i]
        p.poly(spline([(x - .085, .985), (x + .06, .975), (x + .085, 1.0), (x + .07, 1.03), (x - .07, 1.035)], 6, True), c)
        p.brush([(x - .07, .99), (x - .115, .93), (x - .10, .895)], .042, .026, c)
        p.brush([(x - .10, .90), (x - .150, .925)], .028, .016, c, curved=False)
        for a, b in ((-.065, -.085), (-.045, -.035), (.05, .035), (.068, .085)): p.line([(x + a, 1.025), (x + b, g + .015)], c, .011)
        p.brush([(x + .08, .99), (x + .115, 1.03), (x + .108, 1.06)], .012, .004, c)
        p.poly([(x - .035, .985), (x - .025, .87), (x + .02, .87), (x + .045, .985)], robe)
        p.disc(x - .004, .845, .022, '#E3BE97')
        p.poly([(x - .034, .842), (x - .006, .795 if i % 2 else .81), (x + .028, .842)], robe if i % 2 else '#2B2A2C')
    p.line([(.42 + .04, .96), (.42 + .055, .70)], '#3A2A1C', .006); p.poly([(.475, .70), (.56, .715), (.477, .745)], '#2E4C7A')
    p.block('The', .5, .10, .3, .10, 'UnifrakturCook', '#E9D9AE', 1.0)
    p.block('Canterbury\nTales', .5, .20, .84, .19, 'UnifrakturCook', '#E9D9AE', .95)
    p.text('GEOFFREY CHAUCER', .5, 1.33, .058, 'AlmendraSC', '#E9D9AE', track=.012)


@cover('Paradise Lost', 'John Milton', 'cloth', '#191717')
def _(p, r):
    p.brush([(.5, 1.20), (.495, .86), (.505, .50)], .050, .030, '#5E4522')
    [p.leaf(x, y, .12, .045, d, '#8E7035') for x, y, d in ((.50, .50, -140), (.50, .50, -40), (.50, .50, -90), (.50, .54, 175), (.50, .54, 5))]
    for i in range(6):                                                   # the coils, front halves only
        y = 1.14 - i * .098
        w = .115 - i * .008
        q = spline([(.5 - w, y - .012), (.5 - w * .7, y + .030), (.5, y + .012), (.5 + w * .7, y - .052), (.5 + w, y - .080)], 10)
        p.brush([q[0], q[10], q[20], q[30], q[-1]], .020, .020, GILT, mid=.056 - i * .004); [p.disc(x, yy, .0055, '#191717') for x, yy in q[8:34:4]]
    p.brush([(.385, 1.128), (.35, 1.18), (.42, 1.23), (.56, 1.225), (.66, 1.20)], .030, .003, GILT)
    p.brush([(.575, .570), (.63, .535), (.60, .485), (.545, .478)], .034, .026, GILT)
    p.poly(spline([(.565, .455), (.515, .452), (.480, .478), (.500, .502), (.560, .500)], 6, True), GILT)
    p.disc(.515, .470, .006, '#191717')
    p.line([(.482, .480), (.440, .488)], '#A8281E', .004)
    p.line([(.440, .488), (.422, .480)], '#A8281E', .003)
    p.line([(.440, .488), (.424, .498)], '#A8281E', .003)
    p.disc(.335, .56, .052, '#A8281E')
    p.disc(.317, .545, .014, '#D8664E')
    p.line([(.335, .51), (.35, .47)], GILT, .006)
    p.leaf(.35, .485, .07, .030, -20, GILT)
    p.frame(.05, GILT, .008)
    p.frame(.070, GILT, .003)
    p.block('PARADISE LOST', .5, .175, .78, .13, 'Cinzel', GILT, 1.0)
    p.text('A POEM IN TWELVE BOOKS', .5, .325, .037, 'Cinzel', GILT, track=.006)
    p.text('JOHN MILTON', .5, 1.345, .058, 'Cinzel', GILT, track=.018)


@cover('Coins of England', 'A Collector’s Guide', 'cloth', '#1F2E4A')
def _(p, r):
    sv = '#C9C8C0'
    for k, (x, y, q, c) in enumerate(((.33, .66, .155, GILT), (.68, .60, .115, sv), (.70, .88, .150, GILT), (.38, .985, .125, sv),
            (.62, 1.16, .085, GILT))):
        p.disc(x + .008, y + .012, q, '#121B2D')
        p.disc(x, y, q, c)
        p.ring(x, y, q * .93, '#1F2E4A', .0025)
        [p.disc(*polar(x, y, q * .965, a), .0028, '#1F2E4A') for a in range(0, 360, 12)]
        s = p.layer()
        silhouette(s, WOMAN if k in (0, 3) else MAN, x - q * .62, y - q * .74, q * 1.20, 255, k in (1, 4))
        m = p.layer()
        m.disc(x, y, q * .74, 255)
        p.stamp(s, blend(c, '#1F2E4A', .55), inside=m)
        p.arc_text(('VICTORIA DEI GRATIA', 'GEORGIVS III REX', 'CAROLVS II D G', 'ELIZABETH R', 'ANNO 1821')[k], x, y, q * .82, -90, q * .19,
                'Cinzel', '#1F2E4A', .002)
    p.block('COINS OF\nENGLAND', .5, .115, .80, .145, 'LibreBaskervilleB', GILT, 1.02)
    p.text('A COLLECTOR’S GUIDE', .5, 1.385, .046, 'LibreBaskerville', sv, track=.008)


@cover('Orders, Medals & Ribbons', 'Of the British Empire', 'jacket', '#2B2F33')
def _(p, r):
    p.im.paste((40, 44, 48), (0, 0) + p.im.size)
    rb = [['#7A1F2B', '#24386B', '#7A1F2B'], ['#1E3F2C', '#E9E2CC', '#1E3F2C'], ['#24386B', '#C9A24A', '#24386B', '#C9A24A', '#24386B'],
            ['#A8281E', '#E9E2CC', '#24386B', '#E9E2CC', '#A8281E'], ['#6B4A86', '#6B4A86'], ['#C9792C', '#2B2F33', '#C9792C'],
            ['#24386B', '#E9E2CC', '#A8281E'], ['#E9E2CC', '#7A1F2B', '#E9E2CC'], ['#3E6E8E', '#E3C15A', '#3E6E8E']]
    for i, c in enumerate(rb):
        x, y = .115 + (i % 3) * .262, .47 + (i // 3) * .105
        [p.rect(x + .246 * k / len(c), y, x + .246 * (k + 1) / len(c), y + .085, q) for k, q in enumerate(c)]
    [p.rect(.40 + .20 * k / 5, .83, .40 + .20 * (k + 1) / 5, 1.02, q) for k, q in enumerate(['#A8281E', '#24386B', '#A8281E', '#24386B', '#A8281E'])]
    p.rect(.385, 1.015, .615, 1.033, '#C9C8C0')
    p.disc(.5, 1.165, .125, '#8F8E88')
    p.disc(.497, 1.162, .120, '#D5D3C9')
    s = p.layer()
    silhouette(s, WOMAN, .415, 1.075, .155, 255)
    m = p.layer()
    m.disc(.5, 1.165, .10, 255)
    p.stamp(s, '#8F8E88', inside=m)
    p.arc_text('FOR SERVICE', .497, 1.162, .102, 90, .022, 'Cinzel', '#6B6A64', .004, True)
    p.block('ORDERS, MEDALS\n& RIBBONS', .5, .13, .84, .125, 'Oswald', '#F1E6CB', 1.08)
    p.text('OF THE BRITISH EMPIRE', .5, 1.40, .046, 'Oswald', '#C9A24A', track=.016)


@cover('Rubáiyát of Omar Khayyám', 'Edward FitzGerald', 'cloth', '#174A4B')
def _(p, r):
    p.frame(.040, GILT, .008); p.frame(.060, GILT, .003)
    [p.disc(.085, .085 + i * .0555, .008, '#B5405A' if i % 2 else GILT) for i in range(25)]
    [p.disc(.915, .085 + i * .0555, .008, '#B5405A' if i % 2 else GILT) for i in range(25)]
    arch = lambda k: [(.5 - .33 * k, 1.36), (.5 - .33 * k, .72)] + spline([(.5 - .33 * k, .72), (.5 - .29 * k, .56 + .04 * (1 - k)),
            (.5 - .13 * k, .46 + .05 * (1 - k)), (.5, .355 + .09 * (1 - k)), (.5 + .13 * k, .46 + .05 * (1 - k)), (.5 + .29 * k, .56 + .04 * (1 - k)),
            (.5 + .33 * k, .72)], 8) + [(.5 + .33 * k, 1.36)]
    p.poly(arch(1.0), GILT); p.poly(arch(.965), '#123B3E'); p.line(arch(.90), GILT, .003)
    s = mirror(p, lambda q: [q.line(spline([(.5, 1.32), (.38, 1.24), (.30, 1.08), (.40, .96), (.33, .82), (.42, .70), (.5, .66)], 12), 255,
            .006)] + [q.leaf(*spline([(.5, 1.32), (.38, 1.24), (.30, 1.08), (.40, .96), (.33, .82), (.42, .70), (.5, .66)], 12)[k], .085, .036, a,
            255) for k, a in ((8, -160), (16, -20), (24, -170), (32, -10), (40, 200), (48, -30), (56, 190), (64, -60))])
    p.stamp(s, GILT)
    for x, y in ((.40, 1.08), (.60, 1.08), (.42, .86), (.58, .86), (.5, .97), (.5, 1.19)):
        [p.disc(x + (i - (2 - j) / 2) * .026, y + j * .024, .0145, '#7A4A93') for j in range(3) for i in range(3 - j)]
    p.disc(.5, .60, .046, GILT)
    [p.brush([polar(.5, .60, .055, k * 30), polar(.5, .60, .085, k * 30)], .014, .001, GILT, curved=False) for k in range(12)]
    p.block('RUBÁIYÁT', .5, .125, .76, .13, 'Metamorphous', GILT, 1.0)
    p.text('OF OMAR KHAYYÁM', .5, .285, .050, 'Metamorphous', GILT, track=.006)
    p.text('RENDERED BY E. FITZGERALD', .5, 1.41, .033, 'MarcellusSC', GILT, track=.006)


@cover('The Night Before Christmas', 'Clement C. Moore', 'jacket', '#1E3354')
def _(p, r):
    p.grad([(0, '#132240'), (.7, '#3F628C'), (1, '#8FA8BC')]); stars(p, r, 130, 1.0, '#F7EFCB', .002, .007); p.star(.80, .47, .030, '#F7EFCB', 4, .22)
    p.disc(.42, .72, .150, '#F7EFCB'); K = '#152036'
    p.poly([(.36, .725), (.37, .695), (.385, .70), (.39, .715), (.445, .712), (.455, .69), (.468, .69), (.462, .735), (.375, .737)], K)
    p.line([(.36, .748), (.475, .745)], K, .004)
    p.disc(.415, .690, .012, K)
    p.disc(.415, .706, .017, K)
    for i in range(3):
        x = .335 - i * .055
        y = .705 - i * .012
        p.disc(x, y, .016, K, .008)
        p.brush([(x - .012, y), (x - .024, y - .018)], .007, .006, K, curved=False)
        p.line([(x - .008, y + .005), (x - .020, y + .020)], K, .003)
        p.line([(x + .010, y + .005), (x + .014, y + .022)], K, .003)
        p.line([(x - .024, y - .018), (x - .028, y - .032)], K, .0022)
        p.line([(x + .015, y), (x + .055, y + .008)], K, .0018)
    for x0, x1, y, c in ((-.10, .52, 1.02, '#4A2E34'), (.38, 1.12, 1.12, '#3A2830')):
        m = (x0 + x1) / 2
        p.poly([(x0, y + .16), (m, y - .12), (x1, y + .16), (x1, 1.5), (x0, 1.5)], c)
        p.poly([(x0 - .02, y + .165), (m, y - .135), (x1 + .02, y + .165), (x1 + .02, y + .205), (m, y - .06), (x0 - .02, y + .205)], '#F4F6F2')
        for wx in (m - .11, m + .06):
            p.rect(wx, y + .20, wx + .055, y + .28, '#F6C667')
            p.line([(wx + .0275, y + .20), (wx + .0275, y + .28)], c, .004)
            p.line([(wx, y + .24), (wx + .055, y + .24)], c, .004)
            p.rect(wx - .006, y + .278, wx + .061, y + .292, '#F4F6F2')
    p.rect(.60, .90, .69, 1.10, '#5E3A3A')
    p.rect(.588, .885, .702, .91, '#F4F6F2')
    s = p.layer()
    [s.disc(.645 + .02 * math.sin(i), .86 - i * .035, .018 + i * .006, 170 - i * 22) for i in range(7)]
    p.stamp(s, '#C9D3DC', .7, .008)
    snow(p, r, 130)
    p.poly([(0, 1.5), (0, 1.40)] + spline([(0, 1.40), (.3, 1.37), (.6, 1.40), (1, 1.375)], 8) + [(1, 1.5)], '#F4F6F2')
    p.block('The Night Before', .5, .085, .84, .145, 'GreatVibes', '#F7EFCB', 1.0)
    p.block('Christmas', .5, .225, .70, .175, 'GreatVibes', '#F7EFCB', 1.0)
    p.text('CLEMENT C. MOORE', .5, 1.452, .040, 'Goudy1911', '#A8281E', track=.012)


# --------------------------------------------------------------------------
# age and handling
# --------------------------------------------------------------------------
def aged(a, kind, seed):
    """Cloth grain, rubbed corners, the hinge groove, toned and chipped paper."""
    r = np.random.default_rng(seed)
    x = (np.arange(W) + .5) / W; y = (np.arange(H) + .5) / W; X, Y = np.meshgrid(x, y)
    edge = np.minimum(np.minimum(X, 1 - X), np.minimum(Y, H / W - Y))
    corner = np.minimum(np.hypot(np.minimum(X, 1 - X), np.minimum(Y, H / W - Y)), 1)
    big, fine = noise(H, W, 130, seed + 1, 3), noise(H, W, 7, seed + 2, 2)
    grain = r.normal(0, 1, (H, W))
    if kind in ('cloth', 'leather'):
        weave = .5 * grain + .8 * np.repeat(r.normal(0, 1, (H, 1)), W, 1) + .8 * np.repeat(r.normal(0, 1, (1, W)), H, 0)
        if kind == 'leather': weave = (noise(H, W, 26, seed + 5, 4) - .5) * 7 + grain * .5
        a = a * (1 + weave[..., None] * .022) * (.90 + .18 * big[..., None])
        rub = np.clip(smooth(.022 - edge + (fine - .5) * .020, 0, .02) * .45 + smooth(.055 - corner + (fine - .5) * .03, 0, .03) * .6, 0, .7)[...,
                None]
        a = a * (1 - rub) + (a * .55 + .30) * rub
        groove = np.exp(-((X - .062) / .011) ** 2) * .42; ridge = np.exp(-((X - .040) / .010) ** 2) * .10
        a = a * (1 - groove[..., None]) + ridge[..., None] * .5
    else:
        tone = np.array([.93, .84, .66]); m = (smooth(.09 - edge, 0, .10) * .30 + big * .10 + (.10 if kind == 'paper' else 0))[..., None]
        a = a * (1 - m) + a * tone * m; a = a * (1 + grain[..., None] * .010)
        chip = smooth(.005 - edge + (fine - .5) * .010, 0, .005) * .45
        spots = [(cx, cy, r.uniform(.004, .024)) for cx in (0, 1) for cy in (0, H / W)]
        spots += [(r.random(), r.choice([0, H / W]), r.uniform(.004, .016)) for _ in range(4)] + [(r.choice([0, 1]), r.random() * 1.5,
                r.uniform(.004, .013)) for _ in range(3)]
        for cx, cy, cr in spots:
            chip += smooth(cr * (.55 + .9 * fine) - np.hypot(X - cx, Y - cy), 0, .005)
        chip = np.clip(chip, 0, 1)[..., None] * .75; a = a * (1 - chip) + np.array([.90, .86, .76]) * chip
        crease = np.exp(-((X - .030 - .003 * np.sin(Y * 9 + seed)) / .004) ** 2)[..., None] * .12; a = a + (1 - a) * crease
        if kind == 'paper':
            for _ in range(26):
                fx, fy, fr = r.random(), r.random() * 1.5, r.uniform(.004, .013)
                a -= (np.exp(-((X - fx) ** 2 + (Y - fy) ** 2) / fr ** 2) * .16)[..., None] * np.array([.4, .8, 1.2])
    return np.clip(a, 0, 1)


def main():
    sheet = np.zeros((ROWS * H, COLS * W, 3), np.float32); index = []
    for i, c in enumerate(COVERS):
        p = Page(W, H, c['board']); c['draw'](p, stream('cover', i))
        a = aged(p.final(), c['kind'], i * 17 + 3); y, x = (i // COLS) * H, (i % COLS) * W
        sheet[y:y + H, x:x + W] = a
        index.append({k: c[k] for k in ('title', 'author', 'kind', 'board')})
    save_sheet('covers.jpg', sheet, 91)
    save_index('covers.json', dict(columns=COLS, rows=ROWS, aspect=W / H, covers=index))


if __name__ == '__main__':
    main()
