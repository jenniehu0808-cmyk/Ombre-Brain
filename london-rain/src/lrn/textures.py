"""Tileable data textures computed with numpy (no downloads, no scans).

    noise    1024^2  R soft fbm, G crisp fbm, B vertical streaks, A cell noise
    beads    2048^2  water beads and runnels on upright surfaces: slopes + mask
    ripples  6x4 atlas of 512^2 frames: one-second loop of rain rings (slopes)
    agg      1536^2  asphalt aggregate: slopes + height

Slopes are companded into ordinary 8-bit images (square-root law, so small
slopes keep their precision) and packed into the .blend; `mats` expands them.
"""
import math
import os

import bpy
import numpy as np

CACHE = os.environ.get('LRN_CACHE', '/tmp/lrn_cache')
VERSION = 4


# --------------------------------------------------------------------------
def _fbm(n, beta, seed, ax=1.0, ay=1.0, lo=1.0, hi=None):
    """Tileable noise by spectral synthesis, normalised to 0..1 (robust)."""
    r = np.random.default_rng(seed)
    fy = np.fft.fftfreq(n) * n
    fx = np.fft.rfftfreq(n) * n
    k = np.sqrt((fx[None, :] * ax) ** 2 + (fy[:, None] * ay) ** 2)
    k[0, 0] = 1
    amp = k ** (-beta)
    amp[k < lo] = 0
    if hi: amp *= np.exp(-(k / hi) ** 2)
    amp[0, 0] = 0
    ph = r.uniform(0, 2 * np.pi, k.shape)
    f = np.fft.irfft2(amp * np.exp(1j * ph), s=(n, n))
    a, b = np.percentile(f, (1.0, 99.0))
    return np.clip((f - a) / (b - a), 0, 1).astype(np.float32)


def _worley(n, cells, seed):
    """Tileable F1 distance and cell id noise."""
    r = np.random.default_rng(seed)
    px = r.random((cells, cells)); py = r.random((cells, cells)); idn = r.random((cells, cells)).astype(np.float32)
    g = (np.arange(n) + .5) / n * cells
    X, Y = np.meshgrid(g, g)
    cx, cy = np.floor(X).astype(int), np.floor(Y).astype(int)
    best = np.full((n, n), 9.0, np.float32); bid = np.zeros((n, n), np.float32); sec = best.copy()
    for dy in (-1, 0, 1):
        for dx in (-1, 0, 1):
            ix, iy = (cx + dx) % cells, (cy + dy) % cells
            d = np.hypot(cx + dx + px[iy, ix] - X, cy + dy + py[iy, ix] - Y).astype(np.float32)
            m = d < best
            sec = np.where(m, best, np.minimum(sec, d)); bid = np.where(m, idn[iy, ix], bid); best = np.where(m, d, best)
    return best, sec, bid


def _splat(buf, cx, cy, rad_px, fn):
    """Add/max fn(dx, dy) in a wrapped window around (cx, cy)."""
    n = buf[0].shape[0]
    R = int(math.ceil(rad_px)) + 1
    ys = np.arange(int(cy) - R, int(cy) + R + 1); xs = np.arange(int(cx) - R, int(cx) + R + 1)
    DX, DY = np.meshgrid(xs + .5 - cx, ys + .5 - cy)
    fn(np.ix_(ys % n, xs % n), DX.astype(np.float32), DY.astype(np.float32))


def make_noise(n=1024):
    a = np.empty((n, n, 4), np.float32)
    a[..., 0] = _fbm(n, 1.55, 11)
    a[..., 1] = _fbm(n, 1.05, 12, lo=6)
    a[..., 2] = _fbm(n, 1.1, 13, ax=1.0, ay=9.0, lo=2)       # long in v: runs of dirt
    a[..., 3] = _worley(n, 48, 14)[2]
    return a


def make_beads(n=2048, tile=.5):
    r = np.random.default_rng(5)
    px = n / tile
    H = np.zeros((n, n), np.float32)
    # runnels first
    for _ in range(7):
        x0 = r.random() * n; y0 = r.random() * n; L = int(n * r.uniform(.25, .8)); w = r.uniform(.0010, .0019) * px
        ph = r.random(3) * 6.28; am = r.uniform(.002, .007) * px
        for i in range(0, L, 2):
            t = i / n * 2 * np.pi
            x = x0 + am * (math.sin(t * 3 + ph[0]) + .5 * math.sin(t * 7 + ph[1]))
            ww = w * (.75 + .25 * math.sin(t * 11 + ph[2])) * (1.0 if i > 30 else .4 + .6 * i / 30)

            def f(ix, dx, dy, ww=ww):
                d2 = (dx / ww) ** 2 + (dy / (ww * 1.3)) ** 2
                H[ix] = np.maximum(H[ix], np.sqrt(np.maximum(0, 1 - d2)) * ww * .42)
            _splat((H,), x % n, (y0 - i) % n, ww * 1.4, f)
    # beads, small to large
    for cnt, lo, hi in ((5200, .0006, .0011), (1300, .0011, .0021), (240, .0021, .0036)):
        for _ in range(cnt):
            x, y = r.random(2) * n; rr = r.uniform(lo, hi) * px; e = r.uniform(1.0, 1.3); sk = r.uniform(-.15, .15)

            def f(ix, dx, dy, rr=rr, e=e, sk=sk):
                d2 = ((dx + dy * sk) / rr) ** 2 + (dy / (rr * e)) ** 2
                H[ix] = np.maximum(H[ix], np.sqrt(np.maximum(0, 1 - d2)) * rr * .5)
            _splat((H,), x, y, rr * 1.5, f)
    H /= px
    dx = (np.roll(H, -1, 1) - np.roll(H, 1, 1)) * px * .5
    dy = (np.roll(H, -1, 0) - np.roll(H, 1, 0)) * px * .5
    out = np.zeros((n, n, 4), np.float32)
    out[..., 0] = np.clip(dx, -1.6, 1.6); out[..., 1] = np.clip(dy, -1.6, 1.6)
    out[..., 2] = np.clip(H * 9000, 0, 1); out[..., 3] = 1
    return out


def make_ripples(n=512, tile=1.28, cols=6, rows=4, rate=130.0):
    """One-second loop, 24 frames. Row 0 of the atlas is the bottom."""
    F = cols * rows
    r = np.random.default_rng(21)
    px = n / tile
    drops = int(rate * tile * tile)
    X = r.random(drops) * n; Y = r.random(drops) * n; T0 = r.random(drops); A = r.uniform(.45, 1.25, drops)
    atlas = np.zeros((rows * n, cols * n, 4), np.float32); atlas[..., 3] = 1
    # breeze: tiny travelling waves that also loop in one second
    base = [_fbm(n, 1.4, 31, lo=5, hi=26) - .5, _fbm(n, 1.4, 32, lo=5, hi=26) - .5]
    for fr in range(F):
        t = fr / F
        sx = np.zeros((n, n), np.float32); sy = np.zeros((n, n), np.float32)
        w = math.cos(2 * math.pi * t), math.sin(2 * math.pi * t)
        b = base[0] * w[0] + base[1] * w[1]
        sx += (np.roll(b, -1, 1) - np.roll(b, 1, 1)) * .055
        sy += (np.roll(b, -1, 0) - np.roll(b, 1, 0)) * .055
        for i in range(drops):
            age = (t - T0[i]) % 1.0
            if age > .78: continue
            rad = .235 * age                                    # metres, capillary wave speed
            amp = A[i] * .34 * math.exp(-age / .20) / math.sqrt(1 + rad / .012) * min(1, age / .02 + .25)
            if amp < .0035: continue
            lam = .0095 + .010 * age; wd = .0068 + .020 * age
            R = (rad + wd * 2.0) * px

            def f(ix, dx, dy):
                d = np.hypot(dx, dy) / px + 1e-6
                q = d - rad
                s = amp * np.sin(q * (2 * np.pi / lam)) * np.exp(-(q / wd) ** 2)
                if age < .07:                                   # the dimple itself
                    s = s + A[i] * .75 * (1 - age / .07) * np.exp(-(d / .0045) ** 2) * (d / .0045)
                sx[ix] += s * (dx / px) / d; sy[ix] += s * (dy / px) / d
            _splat((sx,), X[i], Y[i], min(R, n * .49), f)
        c, ro = fr % cols, fr // cols
        atlas[ro * n:(ro + 1) * n, c * n:(c + 1) * n, 0] = np.clip(sx, -.8, .8)
        atlas[ro * n:(ro + 1) * n, c * n:(c + 1) * n, 1] = np.clip(sy, -.8, .8)
    return atlas


def make_agg(n=1536, tile=.62):
    px = n / tile
    d1, s1, i1 = _worley(n, 92, 41)            # ~6.7 mm stones
    d2, s2, i2 = _worley(n, 210, 42)           # ~3 mm grit
    # rounded stones of mixed size half sunk in binder; about a quarter have worn away
    f = lambda q, k: np.mod(q * k, 1.0)
    dome = lambda d, i: np.sqrt(np.clip(1 - (d / (.27 + .27 * f(i, 7.13))) ** 2, 0, 1)) * (f(i, 13.7) > .24)
    st = dome(d1, i1) * (.45 + .55 * f(i1, 3.31)); gr = dome(d2, i2) * (.35 + .65 * i2)
    lo = _fbm(n, 1.3, 43, lo=3, hi=90)
    H = np.maximum(st * .0021, gr * .0013) + lo * .0016
    dx = (np.roll(H, -1, 1) - np.roll(H, 1, 1)) * px * .5
    dy = (np.roll(H, -1, 0) - np.roll(H, 1, 0)) * px * .5
    out = np.zeros((n, n, 4), np.float32)
    out[..., 0] = np.clip(dx, -1.2, 1.2); out[..., 1] = np.clip(dy, -1.2, 1.2)
    out[..., 2] = H * 250.0                    # 0..~1, 1 = 4 mm
    out[..., 3] = np.where(st > .05, i1, .30)     # colour goes with the stone; binder is dark
    return out


VERSIONS = dict(agg=6)                    # textures that have moved on since the rest
MAKERS = dict(noise=make_noise, beads=make_beads, ripples=make_ripples, agg=make_agg)


def array(name):
    os.makedirs(CACHE, exist_ok=True)
    f = os.path.join(CACHE, f'{name}_v{VERSIONS.get(name, VERSION)}.npy')
    if os.path.exists(f):
        return np.load(f)
    a = MAKERS[name]().astype(np.float16)
    np.save(f, a)
    return a


# full-scale slope of the companded channels, per texture
SLOPE = dict(beads=1.6, ripples=.8, agg=1.2)
DEPTH0, DEPTH1 = -.004, .014            # metres covered by the water-depth image


def compand(a, full):
    x = np.clip(a / full, -1, 1)
    return .5 + .5 * np.sign(x) * np.sqrt(np.abs(x))


def image_from_array(name, a, pack=True):
    """0..1 float array -> packed 8-bit data image."""
    h, w = a.shape[:2]
    im = bpy.data.images.new(name, w, h, alpha=True, float_buffer=False, is_data=True)
    im.alpha_mode = 'CHANNEL_PACKED'
    im.pixels.foreach_set(np.clip(np.ascontiguousarray(a, dtype=np.float32), 0, 1).reshape(-1))
    im.update()
    if pack:
        im.pack()
    return im


def tex(name):
    key = 'lrn_' + name
    im = bpy.data.images.get(key)
    if im is None:
        a = array(name).astype(np.float32)
        if name in SLOPE:
            a[..., :2] = compand(a[..., :2], SLOPE[name])
        im = image_from_array(key, a)
    return im


if __name__ == '__main__':
    import time
    for k in MAKERS:
        t = time.time(); a = array(k); print(k, a.shape, round(time.time() - t, 1), 's')
