"""Draw the printed parts of the street furniture: two traffic roundels and the
labels of the litter bins.

Runs outside Blender (Pillow and numpy) and is only needed again when a design
changes; src/lrn/lamps.py reads the finished pictures next to this file.

    python draw_furniture.py
"""
import math
import os
import random

import numpy as np
from PIL import Image, ImageChops, ImageDraw, ImageFilter, ImageFont

HERE = os.path.dirname(os.path.abspath(__file__))
FONTS = os.path.join(HERE, '..', 'fonts')
SIZE, SS = 1024, 3              # finished pixels, supersampling
RED, WHITE, BLACK = (176, 26, 32), (222, 222, 216), (17, 17, 18)

# The bicycle of the UK 'no cycling' sign, traced from a square-on view.
# Unit = radius of the plate, x right, y up. Strokes are (points, width).
WHEELS = ((-.443, -.143), (.466, -.135))
TYRE = (.250, .184)
CRANK, CHAINRING = (.094, -.137), (.099, .070)
STROKES = [
    ([(-.302, .418), (-.155, .418)], .047),                                       # handlebar
    ([(-.325, .402), (-.316, .378), (-.268, .325), (-.262, .262)], .062),         # stem
    ([(-.262, .270), (-.290, .100), (-.345, -.040), (-.440, -.148)], .064),       # head and fork
    ([(-.262, .228), (.215, .228)], .046),                                        # top tube
    ([(-.285, .115), (.060, -.105)], .056),                                       # down tube
    ([(.252, .260), (.142, -.085)], .056),                                        # seat tube
    ([(.250, .230), (.475, -.130)], .052),                                        # seat stay
    ([(.160, -.137), (.478, -.137)], .044),                                       # chain stay
    ([(.288, .345), (.250, .240)], .062),                                         # saddle post
    ([(.068, -.055), (.030, .012)], .020), ([(-.020, .020), (.076, .022)], .024),  # one pedal
    ([(.128, -.230), (.152, -.285)], .020), ([(.108, -.290), (.208, -.292)], .026),  # the other
]
SADDLE = [(.125, .394), (.363, .394), (.350, .352), (.300, .322), (.262, .310), (.215, .335), (.160, .352)]


class Plate:
    """Square canvas in plate units: the circle of radius 1 just fits."""

    def __init__(self, ground=BLACK):
        self.n = SIZE * SS
        self.im = Image.new('RGB', (self.n, self.n), ground)
        self.d = ImageDraw.Draw(self.im)

    def p(self, x, y):
        return (x + 1) * self.n / 2, (1 - y) * self.n / 2

    def disc(self, c, r, fill):
        x, y = self.p(*c); r *= self.n / 2
        self.d.ellipse((x - r, y - r, x + r, y + r), fill=fill)

    def stroke(self, pts, w, fill, ends=False):
        q = [self.p(*a) for a in pts]
        self.d.line(q, fill=fill, width=int(w * self.n / 2), joint='curve')
        if ends:
            for a in (pts[0], pts[-1]):
                self.disc(a, w / 2, fill)

    def film(self, pts, colour, alpha, ragged=0.0, seed=0, streak=0.0):
        """Something translucent stuck on: a sticker, or the glue it left."""
        m = Image.new('L', self.im.size, 0)
        ImageDraw.Draw(m).polygon([self.p(*a) for a in pts], fill=255)
        if ragged:
            m = Image.fromarray((np.asarray(m.filter(ImageFilter.GaussianBlur(ragged * self.n / 2))).astype(np.float32)
                                 * (.35 + noise(self.n, 60, seed)) > 105).astype(np.uint8) * 255)
        a = np.full((self.n, self.n), alpha, np.float32)
        if streak:
            a *= 1 - streak * noise(self.n, 26, seed + 1, stretch=6)
        m = ImageChops.multiply(m, Image.fromarray((a * 255).astype(np.uint8)))
        self.im.paste(colour, (0, 0) + self.im.size, m)


def noise(n, cell, seed, stretch=1):
    """Smooth random field in 0..1; stretch > 1 draws it out downwards."""
    r = np.random.default_rng(seed)
    out = np.zeros((n, n), np.float32); amp = 1.0; tot = 0.0
    for _ in range(4):
        w, h = max(2, n // cell), max(2, n // (cell * stretch))
        g = Image.fromarray((r.random((h + 1, w + 1)) * 255).astype(np.uint8)).resize((n, n), Image.BICUBIC)
        out += amp * np.asarray(g, np.float32) / 255; tot += amp; amp *= .55; cell = max(2, cell // 2)
    return out / tot


def bicycle(b):
    for c in WHEELS:
        b.disc(c, TYRE[0], BLACK); b.disc(c, TYRE[1], WHITE)
    for pts, w in STROKES:
        b.stroke(pts, w, BLACK)
    b.disc(STROKES[1][0][0], .034, BLACK); b.disc(STROKES[2][0][-1], .033, BLACK); b.disc(WHEELS[1], .036, BLACK)
    b.d.polygon([b.p(*a) for a in SADDLE], fill=BLACK)
    b.disc(CRANK, CHAINRING[0], BLACK); b.disc(CRANK, CHAINRING[1], WHITE)


def scribble(b, x, y, size, r, colour, w=.006):
    """A marker-pen tag: a few quick joined strokes."""
    px, py = x, y
    for _ in range(r.randint(3, 5)):
        pts = [(px, py)]
        for _ in range(r.randint(3, 6)):
            px += r.uniform(-.5, .8) * size; py += r.choice((-1, 1)) * r.uniform(.3, 1.0) * size
            px = min(max(px, x - size), x + size * 1.6); py = min(max(py, y - size), y + size)
            pts.append((px, py))
        b.stroke(pts, w * r.uniform(.7, 1.3), colour)


def scratches(b, n, r, colours, box=(-.75, .75, -.72, .62)):
    for _ in range(n):
        x, y = r.uniform(*box[:2]), r.uniform(*box[2:])
        if math.hypot(x, y) > .95:
            continue
        a, ln = math.radians(r.gauss(68, 24)), .015 + .10 * r.random() ** 2.2
        bow = r.uniform(-.12, .12) * ln
        mid = (x + ln * .5 * math.cos(a) - bow * math.sin(a), y + ln * .5 * math.sin(a) + bow * math.cos(a))
        b.stroke([(x, y), mid, (x + ln * math.cos(a), y + ln * math.sin(a))], r.uniform(.0015, .0042), r.choice(colours))


def weather(b, seed, grime=.30):
    """Traffic film, drips from the bolts, fading at the rim."""
    a = np.asarray(b.im, np.float32) / 255
    g = noise(b.n, 420, seed) * .6 + noise(b.n, 90, seed + 1, stretch=7) * .4
    a *= (1 - grime * np.clip((g - .35) * 1.9, 0, 1))[..., None]
    speck = noise(b.n, 14, seed + 2)
    a = np.where((speck > .80)[..., None], a * .72 + .06, a)
    b.im = Image.fromarray((np.clip(a, 0, 1) * 255).astype(np.uint8)); b.d = ImageDraw.Draw(b.im)


def roundel(which):
    r = random.Random('roundel ' + which)
    b = Plate()
    b.disc((0, 0), 1.0, RED); b.disc((0, 0), .797, WHITE)
    bicycle(b)
    if which == 'east':
        # a blank sticker over the front wheel, tags and scratches below it
        b.film([(-.385, -.330), (-.265, -.115), (.085, -.235), (-.035, -.455)], (226, 226, 221), .93)
        b.film([(-.350, -.300), (-.255, -.135), (-.080, -.190), (-.170, -.365)], (206, 207, 203), .55, .010, 5)
        scribble(b, -.41, -.55, .10, r, (52, 52, 56), .008)
        scribble(b, .36, -.47, .07, r, (120, 122, 126), .005)
        scribble(b, -.52, -.715, .06, r, (92, 14, 18), .006)
        scratches(b, 46, r, [(96, 98, 102), (128, 130, 132), (70, 70, 74)], (-.30, .62, -.60, .15))
    else:
        # ghosts of old posters, half scraped off
        b.film([(-.53, -.30), (-.53, .365), (.41, .385), (.405, -.32)], (142, 132, 112), .62, .012, 8, .75)
        b.film([(.15, -.36), (.15, -.70), (.38, -.72), (.40, -.35)], (112, 108, 98), .72, .010, 11, .5)
        b.film([(.40, -.34), (.47, -.22), (.58, -.66), (.39, -.69)], (150, 146, 134), .55, .012, 13, .6)
        b.film([(.12, -.86), (.17, -.70), (.29, -.72), (.26, -.91)], (170, 164, 154), .7, .010, 17, .4)
        b.film([(-.115, .775), (-.10, .845), (.09, .845), (.10, .765)], (20, 20, 22), .95, .004, 19)
        scratches(b, 90, r, [(84, 30, 28), (60, 56, 52), (190, 186, 176), (110, 104, 96)])
        scratches(b, 26, r, [(176, 172, 160), (52, 48, 46)], (-.45, -.1, -.66, -.46))
    weather(b, 40 if which == 'east' else 60, .26 if which == 'east' else .42)
    b.im.resize((SIZE, SIZE), Image.LANCZOS).save(os.path.join(HERE, f'roundel_{which}.jpg'), quality=93)


# --------------------------------------------------------------------------
# litter bin labels: one sheet, 1000 x 640 units, cut up by lamps.LABELS
# --------------------------------------------------------------------------
def face(name, px):
    return ImageFont.truetype(os.path.join(FONTS, name + '.ttf'), px)


def tidyman(d, x, y, h, fill):
    """Figure dropping something into a bin."""
    u = h / 10
    d.ellipse((x - u * .9, y, x + u * .9, y + u * 1.8), fill=fill)
    d.polygon([(x - u * 1.2, y + u * 2.1), (x + u * 1.1, y + u * 2.1), (x + u * 1.0, y + u * 5.6), (x - u * 1.1, y + u * 5.6)], fill=fill)
    d.line([(x + u * .8, y + u * 2.6), (x + u * 2.9, y + u * 4.0)], fill=fill, width=int(u * .75))
    for s in (-.7, .6):
        d.line([(x + s * u, y + u * 5.4), (x + s * u * 1.4, y + u * 10)], fill=fill, width=int(u * .85))
    d.polygon([(x + u * 2.2, y + u * 5.4), (x + u * 4.6, y + u * 5.4), (x + u * 4.2, y + u * 10), (x + u * 2.6, y + u * 10)], fill=fill)


def loop_arrow(d, x, y, r, fill):
    d.arc((x - r, y - r, x + r, y + r), 30, 330, fill=fill, width=int(r * .30))
    a = math.radians(330)
    px, py = x + r * .85 * math.cos(a), y + r * .85 * math.sin(a)
    d.polygon([(px - r * .42, py - r * .18), (px + r * .38, py - r * .30), (px + r * .10, py + r * .45)], fill=fill)


def labels():
    k = 3
    im = Image.new('RGB', (1000 * k, 640 * k), (24, 25, 26)); d = ImageDraw.Draw(im)
    W, G = (206, 208, 206), (62, 65, 68)

    def box(x, y, w, h, col):
        d.rectangle((x * k, y * k, (x + w) * k, (y + h) * k), fill=col)

    def text(s, x, y, px, font='ArimoB', fill=W, anchor='mm'):
        d.text((x * k, y * k), s, font=face(font, px * k), fill=fill, anchor=anchor)
    # general litter, 560 x 200
    box(0, 0, 560, 200, G)
    for x in (62, 486):
        tidyman(d, x * k, 42 * k, 112 * k, W)
    text('General', 280, 72, 62); text('litter', 280, 136, 62)
    # stub plate notice, 170 x 200
    box(580, 0, 170, 200, (138, 120, 62))
    d.rounded_rectangle((604 * k, 60 * k, 690 * k, 78 * k), 5 * k, fill=(30, 28, 20)); box(692, 60, 14, 18, (30, 28, 20))
    text('Stub it', 665, 118, 38, fill=(30, 28, 20)); text('out first', 665, 156, 32, fill=(30, 28, 20))
    # small stickers: a torn pink square, a gig sticker, a plain white label
    box(770, 0, 100, 90, (178, 66, 128)); text('THURS', 820, 30, 24); text('LATE', 820, 60, 24)
    box(770, 110, 180, 90, (20, 20, 22)); text('LOUD', 860, 140, 46, 'Limelight'); text('AND SLOW', 860, 178, 20)
    box(890, 0, 100, 90, (196, 194, 184))
    # four recycling labels, 480 x 210 each
    for i, (col, a, b) in enumerate((((42, 112, 102), 'Mixed', 'glass'), ((42, 70, 134), 'Paper', '& card'), ((150, 58, 50), 'Plastic', 'bottles'), ((86, 92, 100), 'Cans', '& tins'))):
        x, y = (i % 2) * 500, 220 + (i // 2) * 215
        box(x, y, 480, 205, col)
        loop_arrow(d, (x + 92) * k, (y + 102) * k, 58 * k, W)
        text(a, x + 178, y + 66, 66, anchor='lm'); text(b, x + 178, y + 138, 66, anchor='lm')
    # a year of weather: scrapes, greying, dirt washed downwards
    a = np.asarray(im, np.float32) / 255; h, w = a.shape[:2]
    n1 = noise(w, 700, 3)[:h]; n2 = noise(w, 40, 4, stretch=8)[:h]; n3 = noise(w, 18, 5)[:h]
    grey = a.mean(-1, keepdims=True)
    a = a * .80 + grey * .10 + .03
    a *= (1 - .45 * np.clip((n1 * .5 + n2 * .5 - .38) * 2.2, 0, 1))[..., None]
    a = np.where((n3 > .765)[..., None], a * .45 + .05, a)
    im = Image.fromarray((np.clip(a, 0, 1) * 255).astype(np.uint8)); d = ImageDraw.Draw(im)
    r = random.Random('bin scratches')
    for _ in range(170):
        x, y = r.random() * w, r.random() * h; an, ln = math.radians(r.gauss(80, 30)), r.uniform(6, 60) * k
        c = r.choice([(150, 150, 146), (40, 40, 40), (110, 110, 108)])
        d.line([(x, y), (x + ln * math.cos(an), y + ln * math.sin(an))], fill=c, width=r.choice([1, 1, 2]))
    im.resize((1000, 640), Image.LANCZOS).save(os.path.join(HERE, 'bin_labels.jpg'), quality=92)


if __name__ == '__main__':
    roundel('east'); roundel('west'); labels()
