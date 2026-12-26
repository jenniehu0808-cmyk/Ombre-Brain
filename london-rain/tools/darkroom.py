"""The darkroom: turns a layered EXR into a finished night picture.

Every light group is denoised on its own, so lamps can be raised and lowered
here instead of re-rendering. Mist, falling rain and splashes are computed in
three dimensions from the camera, the depth and the same lamps, which means
rain only shows where something lights it.

    python darkroom.py shot01 [--out shot01.jpg] [--set 'gas 1=1.2,sky=.8'] [--rain 1] [--mist 1]

Needs numpy, scipy, opencv, OpenEXR, opencolorio and a Blender folder (for its
denoiser and AgX colour configuration): set BLENDER_DIR.
"""
import argparse
import ctypes as C
import glob
import json
import math
import os

import cv2
import numpy as np

BLENDER = os.environ.get('BLENDER_DIR', '/opt/blender')


# --------------------------------------------------------------------------
# denoising, through the library that ships with Blender
# --------------------------------------------------------------------------
class Denoiser:
    def __init__(self, threads=0):
        lib = sorted(glob.glob(os.path.join(BLENDER, 'lib', 'libOpenImageDenoise.so*')))[0]
        o = self.o = C.CDLL(lib)
        o.oidnNewDevice.restype = C.c_void_p; o.oidnNewFilter.restype = C.c_void_p
        o.oidnNewFilter.argtypes = [C.c_void_p, C.c_char_p]
        for f in ('oidnCommitDevice', 'oidnCommitFilter', 'oidnExecuteFilter', 'oidnReleaseFilter'):
            getattr(o, f).argtypes = [C.c_void_p]
        o.oidnSetSharedFilterImage.argtypes = [C.c_void_p, C.c_char_p, C.c_void_p, C.c_int] + [C.c_size_t] * 5
        o.oidnSetFilterBool.argtypes = [C.c_void_p, C.c_char_p, C.c_bool]
        o.oidnSetDeviceInt.argtypes = [C.c_void_p, C.c_char_p, C.c_int]
        o.oidnGetDeviceError.argtypes = [C.c_void_p, C.POINTER(C.c_char_p)]
        self.d = o.oidnNewDevice(1)
        if threads: o.oidnSetDeviceInt(self.d, b'numThreads', threads)
        o.oidnCommitDevice(self.d)

    def __call__(self, color, albedo=None, normal=None):
        o = self.o; h, w = color.shape[:2]
        out = np.empty((h, w, 3), np.float32)
        f = o.oidnNewFilter(self.d, b'RT')
        keep = []
        for nm, a in ((b'color', color), (b'albedo', albedo), (b'normal', normal), (b'output', out)):
            if a is None: continue
            a = np.ascontiguousarray(a, np.float32) if a is not out else out
            keep.append(a)
            o.oidnSetSharedFilterImage(f, nm, a.ctypes.data, 3, w, h, 0, 0, 0)
        o.oidnSetFilterBool(f, b'hdr', True)
        o.oidnCommitFilter(f); o.oidnExecuteFilter(f)
        m = C.c_char_p()
        if o.oidnGetDeviceError(self.d, C.byref(m)): raise RuntimeError(m.value)
        o.oidnReleaseFilter(f)
        return out


# --------------------------------------------------------------------------
# colour
# --------------------------------------------------------------------------
def white_balance(kelvin, tint=0.0):
    """Linear Rec.709 matrix that makes a `kelvin` light look neutral."""
    t = float(kelvin)
    x = (-4.6070e9 / t ** 3 + 2.9678e6 / t ** 2 + .09911e3 / t + .244063) if t >= 4000 else (-.2661239e9 / t ** 3 - .2343589e6 / t ** 2 + .8776956e3 / t + .179910)
    y = -3.0 * x * x + 2.870 * x - .275 if t >= 4000 else (-.9549476 * x ** 3 - 1.37418593 * x * x + 2.09137015 * x - .16748867)
    y += tint * .0006
    src = np.array([x / y, 1, (1 - x - y) / y]); d65 = np.array([.95047, 1, 1.08883])
    B = np.array([[.8951, .2664, -.1614], [-.7502, 1.7135, .0367], [.0389, -.0685, 1.0296]])
    A = np.linalg.inv(B) @ np.diag((B @ d65) / (B @ src)) @ B
    M = np.array([[.4123908, .3575843, .1804808], [.2126390, .7151687, .0721923], [.0193308, .1191948, .9505322]])
    return (np.linalg.inv(M) @ A @ M).astype(np.float32)


class View:
    """Blender's AgX view, applied outside Blender."""

    def __init__(self, look='AgX - High Contrast'):
        import PyOpenColorIO as ocio
        cfg = ocio.Config.CreateFromFile(os.path.join(sorted(glob.glob(os.path.join(BLENDER, '[0-9]*')))[0], 'datafiles', 'colormanagement', 'config.ocio'))
        g = ocio.GroupTransform()
        if look: g.appendTransform(ocio.LookTransform(src='scene_linear', dst='scene_linear', looks=look))
        g.appendTransform(ocio.DisplayViewTransform(src='scene_linear', display=cfg.getDefaultDisplay(), view='AgX'))
        self.p = cfg.getProcessor(g).getDefaultCPUProcessor()

    def __call__(self, a):
        b = np.ascontiguousarray(a, np.float32).copy()
        self.p.applyRGB(b)
        return np.clip(b, 0, 1)


# --------------------------------------------------------------------------
# the shot
# --------------------------------------------------------------------------
class Shot:
    def __init__(self, base, threads=0, cache=True):
        """base: file name without its ending. Several passes of one view, rendered with
        different seeds, may be given as 'a+b+c'; they are averaged before denoising."""
        bases = base.split('+'); base = bases[0]
        self.meta = json.load(open(base + '.json'))
        self.w, self.h = self.meta['res']
        z = '+'.join([base] + [os.path.basename(q) for q in bases[1:]]) + '.v4.npz'
        if cache and os.path.exists(z) and os.path.getmtime(z) > max(os.path.getmtime(q + '.exr') for q in bases):
            f = np.load(z)
            self.pos, self.puddle, self.nrm = f['pos'].astype(np.float32), f['puddle'].astype(np.float32), f['nrm'].astype(np.float32)
            self.g = {k[2:]: f[k].astype(np.float32) for k in f.files if k.startswith('g:')}
        else:
            import OpenEXR
            Ps = [{p.name().split('.', 1)[1]: p for p in OpenEXR.File(q + '.exr').parts} for q in bases]; P = Ps[0]
            one = lambda P, n: np.stack([np.asarray(c.pixels, np.float32) for c in P[n].channels.values()], -1) if len(P[n].channels) > 1 else np.asarray(next(iter(P[n].channels.values())).pixels, np.float32)
            get = lambda n: sum(np.nan_to_num(one(q, n), nan=0, posinf=0) for q in Ps) / len(Ps)
            self.pos = one(P, 'Position')[..., :3]; self.nrm = get('Normal')[..., :3]; self.puddle = get('puddle').reshape(self.h, self.w)
            alb = np.clip(get('Diffuse Color')[..., :3], 0, 1)
            dn = Denoiser(threads)
            self.g = {}
            for n in P:
                if n.startswith('Combined_'):
                    a = np.maximum(get(n)[..., :3], 0); d = np.maximum(dn(a, alb, self.nrm), 0); self.g[n[9:]] = self._keep(a, d, n[9:])
            if cache:
                np.savez(z, pos=self.pos.astype(np.float32), puddle=self.puddle.astype(np.float16), nrm=self.nrm.astype(np.float16), **{'g:' + k: np.minimum(v, 6e4).astype(np.float16) for k, v in self.g.items()})
        self.eye = np.array(self.meta['pos'], np.float32)
        d = self.pos - self.eye
        self.depth = np.linalg.norm(d, axis=-1)
        self.depth[(np.abs(self.pos).sum(-1) < 1e-6)] = 400.0
        self.V = np.array(self.meta['view'], np.float32); self.P = np.array(self.meta['proj'], np.float32)
        self._rays()
        self.sources = self._sources()

    def resize(self, w, h):
        """Take the whole layered negative to another size (smaller, for films and pages)."""
        sm = lambda a: cv2.resize(a, (w, h), interpolation=cv2.INTER_AREA)
        self.g = {k: sm(v) for k, v in self.g.items()}; self.puddle = sm(self.puddle)
        pick = lambda a: cv2.resize(a, (w, h), interpolation=cv2.INTER_NEAREST)
        self.pos, self.nrm, self.depth = pick(self.pos), pick(self.nrm), pick(self.depth); self.w, self.h = w, h; self._rays()

    def _keep(self, a, d, name):
        """Two things a denoiser wipes away and should not: pin lights smaller than a
        pixel, and the sparkle of wet grit close to the camera."""
        x, y, z = [self.pos[..., i] for i in range(3)]
        if name.startswith('swag'):                                          # the garlands, but not the heads of the piers beside them
            m = (np.abs(y) < np.where(z < 5.35, 2.78, 3.02)) & (z > 4.7) & (z < 6.7); la, ld = a.max(-1), d.max(-1)
            d = np.where((m & (la > 2.2 * ld + .02))[..., None], a, d)
        g = np.clip((self.nrm[..., 2] - .75) / .15, 0, 1) * (np.abs(z) < .3) * np.clip((16 - np.linalg.norm(self.pos - np.array(self.meta['pos'], np.float32), axis=-1)) / 8, 0, 1) * .22
        return d + (np.minimum(a, d * 4 + .01) - d) * g[..., None]

    def _rays(self):
        inv = np.linalg.inv(self.P @ self.V)
        u = (np.arange(self.w) + .5) / self.w * 2 - 1; v = 1 - (np.arange(self.h) + .5) / self.h * 2
        U, W = np.meshgrid(u, v)
        q = np.stack([U, W, np.ones_like(U), np.ones_like(U)], -1).astype(np.float32) @ inv.T
        r = q[..., :3] / q[..., 3:] - self.eye
        self.ray = (r / np.linalg.norm(r, axis=-1, keepdims=True)).astype(np.float32)

    def _sources(self):
        """Point sources that light the air: group -> [(position, rgb intensity)]."""
        out = {}
        for l in self.meta['lights']:
            p = np.array(l['at'], np.float32); I = np.array(l['color'], np.float32) * l['power'] / (4 * math.pi)
            if l['type'] == 'SPOT': I = I * .35
            if l['group'].startswith('shop') and abs(p[1]) > 3.45:        # seen through the glass: move to the window
                p = p.copy(); p[1] = math.copysign(3.42, p[1]); p[2] = min(p[2], 2.1); I = I * .30
            out.setdefault(l['group'], []).append((p, I))
        return out

    def project(self, X):
        q = np.concatenate([X, np.ones((*X.shape[:-1], 1), X.dtype)], -1) @ (self.P @ self.V).T
        w = np.maximum(q[..., 3], 1e-4)
        return (q[..., 0] / w * .5 + .5) * self.w, (.5 - q[..., 1] / w * .5) * self.h, q[..., 3]

    # ----------------------------------------------------------------------
    def mix(self, level):
        """Sum the light groups at the given levels (default 1)."""
        out = np.zeros((self.h, self.w, 3), np.float32)
        for k, a in self.g.items():
            s = level.get(k, level.get('*', 1.0))
            if np.any(np.asarray(s) != 0): out += a * np.asarray(s, np.float32)
        return out

    def dodge(self, a, ground):
        """Hold the wet road back a little less, as one would under an enlarger."""
        if ground == 1.0: return a
        if not hasattr(self, '_road'):
            road = (self.nrm[..., 2] > .7) & (np.abs(self.pos[..., 2]) < .12) & (self.depth < 399)
            self._road = cv2.GaussianBlur(road.astype(np.float32), (0, 0), max(1.0, self.h / 700))[..., None]
        return a * (1 + (ground - 1) * self._road)

    def ripple(self, img, atlas, t, strength=1.0):
        """Bend the reflections in standing water with the moving rain rings."""
        m = np.clip((self.puddle - .14) / .86, 0, 1) * (self.nrm[..., 2] > .8)
        film = (self.puddle > .05) * (self.nrm[..., 2] > .8)
        k = (m + .16 * film) * strength
        if k.max() <= 0: return img
        s = np.zeros((self.h, self.w, 2), np.float32)
        n = 512; tile = 1.28
        # The atlas is one second long. Four copies fade in and out in turn, and each comes
        # back at another place, so that no drop ever falls twice on the same spot.
        for sc, dt, sw in ((1.0, 0, 0), (1.0, .5, 0), (1.37, .23, 1), (1.37, .73, 1)):
            q0 = t + dt + 100.0; turn = math.floor(q0); ph = q0 - turn; amp = math.sin(math.pi * ph) ** 2
            ox, oy = np.random.default_rng([int(turn), int(dt * 100)]).random(2)
            fr = ph * 24.0; i0 = int(fr) % 24; f = fr - int(fr)
            x, y = (self.pos[..., 1], self.pos[..., 0]) if sw else (self.pos[..., 0], self.pos[..., 1])
            u = ((x * sc / tile + ox) % 1.0) * n; v = ((y * sc / tile + oy) % 1.0) * n
            for i, wt in ((i0, 1 - f), ((i0 + 1) % 24, f)):
                c, r = i % 6, i // 6
                a = atlas[r * n:(r + 1) * n, c * n:(c + 1) * n, :2]
                q = cv2.remap(a, u.astype(np.float32), v.astype(np.float32), cv2.INTER_LINEAR, borderMode=cv2.BORDER_WRAP)
                s += (q[..., ::-1] if sw else q) * np.float32(wt * amp)
        # a slope tilts the mirror ray by twice its angle; project that to pixels
        V = self.V[:3, :3]
        f_px = self.P[1, 1] * self.h * .5
        sx = (V[0, 0] * s[..., 0] + V[0, 1] * s[..., 1]) * 2 * f_px * .55
        sy = -(V[2, 0] * s[..., 0] + V[2, 1] * s[..., 1]) * 2 * f_px * .55
        lim = .10 * self.h
        U, W = np.meshgrid(np.arange(self.w, dtype=np.float32), np.arange(self.h, dtype=np.float32))
        foot = self.depth ** 2 / (max(self.eye[2], .05) * f_px)                       # metres of road under one pixel, looking along it
        fade = 1 / (1 + (foot / .0065) ** 2)                                         # rings finer than that can only blur, not bend
        sx, sy = cv2.GaussianBlur(sx, (0, 0), .7), cv2.GaussianBlur(sy, (0, 0), .7)
        mu = U + np.clip(sx * k * fade, -lim, lim); mv = W + np.clip(sy * k * fade, -lim, lim)
        w = cv2.remap(img, mu.astype(np.float32), mv.astype(np.float32), cv2.INTER_LINEAR, borderMode=cv2.BORDER_REPLICATE)
        ok = cv2.remap((self.nrm[..., 2] > .8).astype(np.float32), mu.astype(np.float32), mv.astype(np.float32), cv2.INTER_LINEAR)
        a = np.clip(k * 4, 0, 1) * np.clip(ok * 2 - 1, 0, 1)
        return img * (1 - a[..., None]) + w * a[..., None]

    def mist(self, level, density=.010, tail=1.0):
        """In-scattered light from every lamp along each view ray (closed form)."""
        s = 4                                              # quarter resolution is plenty
        ray = self.ray[::s, ::s]; z = cv2.resize(self.depth, (ray.shape[1], ray.shape[0]), interpolation=cv2.INTER_AREA)
        z = np.minimum(z, 90.0)
        out = np.zeros_like(ray)
        for g, L in self.sources.items():
            k = np.asarray(level.get(g, level.get('*', 1.0)), np.float32)
            if not np.any(k): continue
            for p, I in L:
                d = p - self.eye
                t0 = ray @ d
                h = np.sqrt(np.maximum(d @ d - t0 ** 2, .012 + (d @ d) * 9e-6))          # never finer than the coarse grid can hold
                a = (np.arctan((z - t0) / h) + np.arctan(t0 / h)) / h
                out += (a * density / (4 * math.pi))[..., None] * I * k * tail
        return np.maximum(cv2.resize(out, (self.w, self.h), interpolation=cv2.INTER_LINEAR), 0)

    def haze(self, a, length):
        """Rain in the air between here and the skyline: fade to the colour of the sky's foot."""
        sky = np.abs(self.pos).sum(-1) < 1e-6
        if not sky.any(): return a
        foot = np.zeros((self.w, 3), np.float32); W = np.zeros(self.w, np.float32)
        for x in range(self.w):
            y = np.flatnonzero(sky[:, x])
            if len(y) > 8: foot[x] = a[y[-14:-2], x].mean(0); W[x] = 1
        k = max(9, self.w // 12) | 1
        foot = cv2.GaussianBlur(foot[None], (k * 4 + 1, 1), k)[0] / np.maximum(cv2.GaussianBlur(W[None], (k * 4 + 1, 1), k)[0], 1e-3)[:, None]
        T = np.exp(-self.depth / length); T[sky] = 1.0
        return a * T[..., None] + foot[None] * (1 - T[..., None])

    def _light_at(self, X, level, floor=.12):
        """Colour of the light reaching points X, summed over lamps."""
        E = np.zeros_like(X)
        for g, L in self.sources.items():
            k = np.asarray(level.get(g, level.get('*', 1.0)), np.float32)
            if not np.any(k): continue
            for p, I in L:
                d = p - X; r2 = np.maximum((d * d).sum(-1), floor)
                e = X - self.eye; c = (d * e).sum(-1) / np.sqrt(r2 * np.maximum((e * e).sum(-1), 1e-6))
                ph = .35 + 1.9 * np.clip(c, 0, 1) ** 3                 # drops throw light forwards
                E += (ph / r2)[..., None] * I * k
        return E

    def rain(self, level, t, amount=1.0, seed=5, count=26000, far=26.0, shutter=1 / 40, wind=(.9, .25), sky=(.010, .013, .022)):
        """Streaks between the camera and the walls at time t (seconds)."""
        r = np.random.default_rng(seed); n = int(count * amount)
        fw = -self.V[2, :3]; c = self.eye + fw * far * .5
        x0, x1 = c[0] - far * .62, c[0] + far * .62
        H = 15.0
        u, v, w, sz = r.random((4, n)).astype(np.float32); sp = r.uniform(6.2, 9.4, n).astype(np.float32)
        fall = (w * H + sp * t) % H; z = H - fall
        x = x0 + (u * (x1 - x0) + wind[0] * fall / sp) % (x1 - x0); y = -3.15 + (v * 6.3 + wind[1] * fall / sp) % 6.3
        A = np.stack([x, y, z], -1).astype(np.float32)
        vel = np.stack([np.full(n, wind[0]), np.full(n, wind[1]), -sp], -1).astype(np.float32)
        B = A - vel * shutter
        E = self._light_at(A, level) + np.asarray(sky, np.float32) * np.asarray(level.get('sky', 1.0))
        ax, ay, az = self.project(A); bx, by, bz = self.project(B)
        ok = (az > .35) & (bz > .35)
        f_px = self.P[1, 1] * self.h * .5
        width = (.0009 + .0016 * sz ** 2)
        px = width * f_px / az                                             # apparent width in pixels
        ln = np.hypot(ax - bx, ay - by)
        # a streak of width px smeared over ln: keep energy, never thinner than a hair
        val = E * (np.clip(px, 0, 2.4) * .9)[:, None]
        blur = np.clip(np.abs(1 / az - 1 / 4.5) * .012 * f_px, .55, 14.0)     # out-of-focus near drops
        return self._splat(ax, ay, bx, by, az, val, blur, ok & (ln > .5) & (ln < 1.5 * self.h)) * .055

    def splashes(self, level, t, per_m2=30.0, reach=13.0, seed=9, life=.16):
        """Little crowns where drops land on the ground near the camera."""
        r = np.random.default_rng(seed)
        fw = -self.V[2, :3]; cx = self.eye[0]
        x0, x1 = (cx - 1.0, cx + reach) if fw[0] > 0 else (cx - reach, cx + 1.0)
        n = int((x1 - x0) * 6.4 * per_m2); k = 9
        ph = r.random(n); q = t / life + ph; cyc = np.floor(q).astype(int); age = (q - cyc)
        # new place every cycle
        h = np.stack([np.sin(cyc * 12.9898 + np.arange(n) * 78.233), np.sin(cyc * 39.346 + np.arange(n) * 11.135)], -1) * 43758.5453
        h = h - np.floor(h)
        base = np.stack([x0 + h[:, 0] * (x1 - x0), -3.2 + h[:, 1] * 6.4, np.full(n, .006)], -1)
        a = r.random((n, k)) * 2 * np.pi; sp = r.uniform(.12, .32, (n, k)); up = r.uniform(.45, 1.15, (n, k))
        T = (age * life)[:, None]
        X = base[:, None, :] + np.stack([np.cos(a) * sp * T, np.sin(a) * sp * T, np.maximum(up * T - 4.9 * T * T, 0)], -1)
        X = X.reshape(-1, 3).astype(np.float32)
        E = self._light_at(X, level, .3)
        px, py, pz = self.project(X)
        f_px = self.P[1, 1] * self.h * .5
        rad = r.uniform(.0006, .0017, n * k) * f_px / np.maximum(pz, .05)
        val = E * (np.clip(rad, 0, 5) ** 1.3 * (1 - np.repeat(age, k)))[:, None] * .9
        return self._splat(px, py, px, py - .6, pz, val, np.clip(rad * .7, .5, 6), pz > .15, step=1.0) * .20

    def _splat(self, ax, ay, bx, by, z, val, blur, ok, step=.8):
        """Additive soft lines with a depth test, grouped by blur radius."""
        out = np.zeros((self.h, self.w, 3), np.float32)
        idx = np.nonzero(ok)[0]
        edges = [0, .8, 1.6, 3.2, 6.4, 99]
        for lo, hi in zip(edges, edges[1:]):
            j = idx[(blur[idx] >= lo) & (blur[idx] < hi)]
            if not len(j): continue
            ln = np.hypot(ax[j] - bx[j], ay[j] - by[j]); m = np.maximum(1, (ln / step).astype(int)); m = np.minimum(m, 900)
            rep = np.repeat(np.arange(len(j)), m); off = np.arange(m.sum()) - np.repeat(np.cumsum(m) - m, m)
            f = ((off + .5) / np.repeat(m, m)).astype(np.float32)
            jj = j[rep]
            x = ax[jj] + (bx[jj] - ax[jj]) * f; y = ay[jj] + (by[jj] - ay[jj]) * f
            xi, yi = np.floor(x).astype(int), np.floor(y).astype(int)
            good = (xi >= 0) & (yi >= 0) & (xi < self.w - 1) & (yi < self.h - 1)
            xi, yi, x, y, jj, f = xi[good], yi[good], x[good], y[good], jj[good], f[good]
            vis = z[jj] < self.depth[yi, xi] + .02
            xi, yi, x, y, jj, f = xi[vis], yi[vis], x[vis], y[vis], jj[vis], f[vis]
            fx, fy = (x - xi).astype(np.float32), (y - yi).astype(np.float32)
            taper = np.sin(np.pi * np.clip(f, .02, .98)) ** .5
            layer = np.zeros((self.h * self.w, 3), np.float32)
            for dx, dy, w in ((0, 0, (1 - fx) * (1 - fy)), (1, 0, fx * (1 - fy)), (0, 1, (1 - fx) * fy), (1, 1, fx * fy)):
                k = (yi + dy) * self.w + xi + dx
                for c in range(3):
                    layer[:, c] += np.bincount(k, val[jj, c] * w * taper, self.h * self.w).astype(np.float32)
            layer = layer.reshape(self.h, self.w, 3)
            s = {0: 0, .8: .8, 1.6: 1.7, 3.2: 3.4, 6.4: 7.5}[lo]
            out += cv2.GaussianBlur(layer, (0, 0), s) if s else layer
        return out


# --------------------------------------------------------------------------
# lens and film
# --------------------------------------------------------------------------
def bloom(img, amount=.10, size=1.0):
    """Wet-air glow: a sum of wider and wider blurs, energy conserving."""
    h = img.shape[0]; out = np.zeros_like(img); tot = 0
    src = np.minimum(img, 60.0)
    for s, w in ((.0022, .34), (.007, .27), (.021, .20), (.06, .13), (.15, .06)):
        sig = s * h * size
        if sig > 6:
            q = max(1, int(sig / 4)); sm = cv2.resize(src, (max(8, img.shape[1] // q), max(8, h // q)), interpolation=cv2.INTER_AREA)
            b = cv2.resize(cv2.GaussianBlur(sm, (0, 0), sig / q), (img.shape[1], h), interpolation=cv2.INTER_CUBIC)
        else:
            b = cv2.GaussianBlur(src, (0, 0), sig)
        out += np.maximum(b, 0) * w; tot += w
    return img * (1 - amount) + out / tot * amount


def finish(img, view, exposure=.35, kelvin=3700, tint=-6, vignette=.28, grain=.012, seed=1, saturation=1.12):
    h, w = img.shape[:2]
    a = img @ white_balance(kelvin, tint).T
    a = np.maximum(a, 0) * 2.0 ** exposure
    yy, xx = np.mgrid[0:h, 0:w].astype(np.float32); r2 = ((xx / w - .5) ** 2 + (yy / h - .5) ** 2 * (h / w) ** .5) / .5
    a *= (1 - vignette * np.clip(r2, 0, 1) ** 1.2)[..., None]
    if saturation != 1.0:
        g = a @ np.array([.2126, .7152, .0722], np.float32); a = np.maximum(g[..., None] + (a - g[..., None]) * saturation, 0)
    b = view(a)
    if grain:
        n = np.random.default_rng(seed).normal(0, 1, (h, w)).astype(np.float32); n = cv2.GaussianBlur(n, (0, 0), .7) * 1.6
        lum = b.mean(-1); b = b + (n * grain * (.35 + .65 * np.sqrt(np.clip(lum, 0, 1)) * (1 - lum)))[..., None]
    return (np.clip(b, 0, 1) * 255 + np.random.default_rng(seed + 1).random((h, w, 1))).clip(0, 255).astype(np.uint8)


def picture(s, view, level, t=1.55, rain=1.0, mist=1.0, glow=.10, atlas=None, ripple=1.0, seed=1, haze=0.0, ground=1.0, **k):
    a = s.mix(level)
    a = s.dodge(a, ground)
    if haze: a = s.haze(a, haze)
    if atlas is not None and ripple: a = s.ripple(a, atlas, t, ripple)
    if mist: a = a + s.mist(level) * mist
    if rain: a = a + s.rain(level, t, rain) + s.splashes(level, t) * min(1.0, rain)
    a = bloom(a, glow)
    return finish(a, view, seed=seed, **k)


def parse_levels(txt):
    out = {}
    for p in filter(None, (txt or '').split(',')):
        k, v = p.split('='); out[k.strip().replace('_', ' ')] = float(v)
    return out


if __name__ == '__main__':
    ap = argparse.ArgumentParser()
    ap.add_argument('base'); ap.add_argument('--out'); ap.add_argument('--set', default=''); ap.add_argument('--rain', type=float, default=1.0); ap.add_argument('--mist', type=float, default=1.0)
    ap.add_argument('--exposure', type=float, default=.35); ap.add_argument('--kelvin', type=float, default=3700); ap.add_argument('--glow', type=float, default=.10); ap.add_argument('--threads', type=int, default=0)
    ap.add_argument('--t', type=float, default=1.55); ap.add_argument('--haze', type=float, default=0.0, help='metres; for views across the city')
    ap.add_argument('--rings', type=float, default=0.0, help='bend the reflections in standing water with rain rings of this strength; for shots rendered with still water (--ripples 0)')
    ap.add_argument('--ground', type=float, default=1.0, help='brighten or darken the road alone')
    ap.add_argument('--atlas', default=os.path.join(os.environ.get('LRN_CACHE', '.'), 'ripples_v4.npy'))
    ap.add_argument('--look', default='High Contrast', help='AgX look: High Contrast, Medium High Contrast, Base Contrast'); ap.add_argument('--tint', type=float, default=-6); ap.add_argument('--saturation', type=float, default=1.12)
    o = ap.parse_args()
    s = Shot(o.base, o.threads)
    print({k: round(float(v.mean()), 5) for k, v in s.g.items()})
    im = picture(s, View('AgX - ' + o.look), parse_levels(o.set), o.t, o.rain, o.mist, o.glow, np.load(o.atlas).astype(np.float32) if o.rings else None, o.rings, exposure=o.exposure, kelvin=o.kelvin, haze=o.haze, ground=o.ground, tint=o.tint, saturation=o.saturation)
    cv2.imwrite(o.out or o.base.split('+')[0] + '.jpg', im[..., ::-1], [cv2.IMWRITE_JPEG_QUALITY, 94])
