"""A dark street, rain, and then the lamps come on, one to a note.

Everything is composed from a single layered still (see darkroom.py): the
lights are faded up group by group, the rain, splashes and ripples are
computed for every frame. The tune is the nursery rhyme "Rain, rain, go away,
come again another day": twenty-four notes, twenty-four lights.

    python lighting_of_the_lamps.py shot01 --out film.mp4 [--size 1080x1350] [--jobs 4] [--preview]
"""
import argparse
import json
import math
import multiprocessing
import os
import subprocess
import wave
from concurrent.futures import ProcessPoolExecutor

import cv2
import numpy as np

import darkroom as D

FPS = 24
BEAT = 60 / 63.0
INTRO, OUTRO = 4.2, 9.5
Q, E = 1.0, .5
# scale steps in E flat major: sol = B flat 4, mi = G4, la = C5
SOL, MI, LA = 466.16, 392.00, 523.25
TUNE = [(SOL, Q), (MI, Q), (SOL, E), (SOL, E), (MI, Q),
        (SOL, E), (SOL, E), (MI, E), (LA, E), (SOL, E), (SOL, E), (MI, Q),
        (SOL, E), (SOL, E), (MI, E), (LA, E), (SOL, E), (SOL, E), (MI, Q),
        (SOL, Q), (MI, Q), (SOL, E), (SOL, E), (MI, Q)]
SR = 48000


def schedule(order):
    """[(time, frequency, light groups)] for the twenty-four notes."""
    t = INTRO; out = []
    for i, ((f, d), g) in enumerate(zip(TUNE, order)):
        out.append((t, f, g)); t += d * BEAT * (1 + .055 * max(0, i - 18))   # slowing into the last lamp
    return out, t


def envelope(kind, dt, seed=0):
    """How a light comes on, dt seconds after its note."""
    if dt < 0: return 0.0
    if kind == 'gas':                       # pop, dip, then the mantles warm through
        return min(1.0, .55 * math.exp(-dt / .05) + (1 - math.exp(-dt / .9))) * (1 + .03 * math.sin(dt * 23 + seed) * math.exp(-dt / 4)) * (1 + .012 * math.sin(dt * 7.1 + seed))
    if kind == 'tube':                      # fluorescent stutter
        for a, b in ((0, .05), (.16, .20), (.33, .36)):
            if a <= dt < b: return .7
        return 0.0 if dt < .46 else min(1.0, .7 + (dt - .46) * 1.2)
    if kind == 'swag':
        return (1 - math.exp(-dt / .45)) * (1 + .04 * math.sin(dt * 5 + seed) * math.exp(-dt / 3))
    if kind == 'flat': return min(1.0, dt / .12)
    return (1 - math.exp(-dt / .10)) * (1 + .12 * math.exp(-dt / .25))


def kind_of(g):
    return 'gas' if g.startswith('gas') else 'swag' if g.startswith('swag') else 'flat' if g in ('flats', 'east end', 'west end') else 'tube' if g == 'shop 20' else 'shop'


class Film:
    def __init__(self, base, order, levels, look, size=None):
        self.s = D.Shot(base); self.v = D.View()
        if size: self.s.resize(*size)
        self.notes, self.end = schedule(order); self.levels = levels; self.look = look
        self.total = self.end + OUTRO
        a = np.load(look['ripples']).astype(np.float32)
        self.atlas = a[..., :2]
        # lights that come on together never part again: one layer per note, and the sky
        g = self.s.g; lv = lambda k: np.float32(levels.get(k, levels.get('*', 1.0)))
        self.base = g['sky'] * lv('sky'); self.sum = [sum(g[k] * lv(k) for k in gs if k in g) for _, _, gs in self.notes]
        self.s.g = {}

    def level(self, t):
        L = {'*': 0.0, 'sky': self.levels.get('sky', 1.0)}
        for i, (t0, _, gs) in enumerate(self.notes):
            for g in gs: L[g] = self.levels.get(g, self.levels.get('*', 1.0)) * envelope(kind_of(g), t - t0, i)
        return L

    def frame(self, n):
        t = n / FPS
        L = self.level(t); s = self.s; k = self.look
        on = np.clip((t - INTRO) / (self.end - INTRO), 0, 1)
        ex = k['exposure'] + k['dark_boost'] * (1 - on) ** 1.6            # eyes adapting
        a = self.base.copy()
        for i, ((t0, _, gs), layer) in enumerate(zip(self.notes, self.sum)):
            e = envelope(kind_of(gs[0]), t - t0, i)
            if e and not np.isscalar(layer): a += layer * np.float32(e)
        a = s.dodge(a, k.get('ground', 1.0)); a = s.ripple(a, self.atlas, t, k.get('rings', 1.0))
        a = a + s.mist(L) * k['mist'] + s.rain(L, t + 20, k['rain'], sky=k['rain_sky']) + s.splashes(L, t + 20)
        a = D.bloom(a, k['glow'])
        im = D.finish(a, self.v, exposure=ex, kelvin=k['kelvin'], tint=k.get('tint', -6), saturation=k.get('saturation', 1.12), seed=n, vignette=k.get('vignette', .28), grain=k.get('grain', .012))
        f = min(1.0, t / 1.6) * min(1.0, (self.total - t) / 1.8)
        return (im * np.clip(f, 0, 1)).astype(np.uint8)


_film = None


def _init():
    cv2.setNumThreads(0)                                                  # the film itself is inherited from the parent process


def _work(job):
    n0, n1, path, size = job
    w, h = size
    p = subprocess.Popen(['ffmpeg', '-y', '-loglevel', 'error', '-f', 'rawvideo', '-pix_fmt', 'rgb24', '-s', f'{w}x{h}', '-r', str(FPS), '-i', '-', '-c:v', 'libx264', '-crf', '15', '-preset', 'medium', '-pix_fmt', 'yuv420p', path], stdin=subprocess.PIPE)
    for n in range(n0, n1):
        im = _film.frame(n)
        if im.shape[1] != w: im = cv2.resize(im, (w, h), interpolation=cv2.INTER_AREA)
        p.stdin.write(im.tobytes())
    p.stdin.close(); p.wait()
    return path


# --------------------------------------------------------------------------
# sound: rain, an umbrella overhead, and the bells
# --------------------------------------------------------------------------
def _band(x, lo, hi, order=2):
    F = np.fft.rfft(x); f = np.fft.rfftfreq(len(x), 1 / SR)
    g = 1 / np.sqrt(1 + (lo / np.maximum(f, 1e-3)) ** (2 * order)) / np.sqrt(1 + (f / hi) ** (2 * order))
    return np.fft.irfft(F * g, len(x))


def _slow(n, r, rate=.25):
    k = max(4, int(n / SR * rate) + 3)
    return np.interp(np.arange(n), np.linspace(0, n, k), r.uniform(.75, 1.15, k))


def soundtrack(notes, end, total, pans, seed=3):
    r = np.random.default_rng(seed); n = int(total * SR); out = np.zeros((n, 2)); T = np.arange(n) / SR
    mid = r.normal(0, 1, n)
    for ch in (0, 1):                                                     # the body of the rain
        w = r.normal(0, 1, n) * .85 + mid * .5
        out[:, ch] += _band(w, 900, 6800, 1) * .031 * _slow(n, r) + _band(r.normal(0, 1, n), 140, 900, 1) * .026 * _slow(n, r, .15)

    def put(t, sig, pan, g):
        i = int(t * SR)
        if i >= n: return
        m = min(len(sig), n - i); a = (pan + 1) * math.pi / 4
        out[i:i + m, 0] += sig[:m] * g * math.cos(a); out[i:i + m, 1] += sig[:m] * g * math.sin(a)
    for t in np.sort(r.uniform(0, total, int(95 * total))):               # drops on the paving
        f = r.uniform(1800, 6800); d = r.uniform(.0025, .010); m = int(d * 7 * SR); q = np.arange(m) / SR
        put(t, np.sin(2 * np.pi * (f + 9000 * q) * q) * np.exp(-q / d), r.uniform(-1, 1), .013 * r.random() ** 2 + .002)
    for t in np.sort(r.uniform(0, total, int(17 * total))):               # drops on umbrella silk
        m = int(.05 * SR); q = np.arange(m) / SR; f = r.uniform(170, 420)
        put(t, (np.sin(2 * np.pi * f * q) * .8 + r.normal(0, .35, m)) * np.exp(-q / .009), r.uniform(-.5, .5), .034 * r.random() ** 1.5 + .004)
    for t in np.sort(r.uniform(0, total, int(2.6 * total))):              # drips off the cornice
        m = int(.16 * SR); q = np.arange(m) / SR; f = r.uniform(620, 1350)
        put(t, np.sin(2 * np.pi * (f * q + 2600 * q * q)) * np.exp(-q / .022), r.uniform(-.9, .9), .022 * r.random() + .006)
    # bells
    wet = np.zeros((n + SR * 4, 2))
    for i, (t, f, gs) in enumerate(notes):
        m = int(3.8 * SR); q = np.arange(m) / SR; sig = np.zeros(m)
        for h, a, d in ((1, 1.0, 1.35), (2.003, .30, .8), (3.98, .26, .33), (6.8, .07, .12), (.5, .16, 1.6)):
            sig += a * np.sin(2 * np.pi * f * h * q + .3 * h) * np.exp(-q / d)
        nxt = notes[i + 1][0] - t if i + 1 < len(notes) else 9.0
        if nxt < 1.2: sig *= np.exp(-np.maximum(0, q - nxt - .02) / (.16 if notes[i + 1][1] != f else .10))   # the hand damps each bell as the next one rings
        sig *= np.minimum(1, q / .0035); pan = float(np.clip(pans[i], -.8, .8)); g = .070 * (.84 + .16 * math.sin(math.pi * min(1, i / 23 * 1.15)) + .10 * (i in (0, 5, 12, 19)))
        put(t, sig, pan, g * .62)
        k = int(t * SR); a = (pan + 1) * math.pi / 4; e = min(m, len(wet) - k)
        wet[k:k + e, 0] += sig[:e] * g * math.cos(a); wet[k:k + e, 1] += sig[:e] * g * math.sin(a)
        if gs and gs[0].startswith('gas'):                                # the soft whump of gas
            mm = int(.5 * SR); qq = np.arange(mm) / SR
            put(t, _band(r.normal(0, 1, mm), 90, 700, 1) * np.exp(-qq / .06) * np.minimum(1, qq / .004), pan, .22)
    # warm chords under the tune, two to a bar
    Eb, F_, G, Ab, Bb, C_, D_ = 155.56, 174.61, 196.00, 207.65, 233.08, 261.63, 293.66
    chords = [(0, 2, (Eb, Bb, D_, G * 2)), (2, 2, (C_ / 2, G, Bb, Eb * 2)), (4, 2, (Ab / 2, Eb, C_, G * 2)), (6, 2, (Bb / 2, F_, Ab, D_)), (8, 2, (C_ / 2, G, Bb, Eb * 2)), (10, 2, (Ab / 2, Eb, G, C_)),
              (12, 2, (F_ / 2, C_, Ab, Eb * 2)), (14, 1, (Bb / 2, Ab, C_, F_ * 2)), (15, 9.5, (Eb / 2, Bb, F_ * 2, G * 2))]
    for b, d, fs in chords:
        t0 = INTRO + b * BEAT; m = int((d * BEAT + 2.4) * SR); q = np.arange(m) / SR; sig = np.zeros((m, 2))
        env = np.minimum(1, q / .9) * np.clip((m / SR - q) / 2.2, 0, 1)
        for j, f in enumerate(fs):
            for det, ch in ((-.0016, 0), (.0016, 1)):
                sig[:, ch] += sum(np.sin(2 * np.pi * f * (1 + det) * h * q + j * 1.7 + h) / h ** 2.1 for h in (1, 2, 3, 4)) * (1 if j else .8)
        k = int(t0 * SR); e = min(m, n - k)
        if e > 0: out[k:k + e] += sig[:e] * env[:e, None] * .0125; wet[k:k + e] += sig[:e] * env[:e, None] * .010
    # the court as a room: walls six metres apart, open to the sky
    m = int(2.6 * SR); q = np.arange(m) / SR
    for ch in (0, 1):
        ir = _band(r.normal(0, 1, m), 180, 4200, 1) * np.exp(-q / .55) * .0066
        for k in range(1, 9): ir[int((.0185 * k + r.uniform(-.0022, .0022)) * SR)] += .11 * .66 ** k * r.choice((-1, 1))   # flutter between the shopfronts
        N = 1 << int(math.ceil(math.log2(len(wet) + m)))
        out[:, ch] += np.fft.irfft(np.fft.rfft(wet[:, ch], N) * np.fft.rfft(ir, N), N)[:n] * .9
    f = np.minimum(1, T / 2.0) * np.clip((total - T) / 2.6, 0, 1)
    out *= f[:, None]
    body = out[int(INTRO * SR):int(end * SR)]                             # level by the music, then round off the few peaks
    out *= .070 / max(1e-6, np.sqrt((_band(body.mean(1), 150, 9000, 1) ** 2).mean()))
    a = np.abs(out); k = .60
    return np.where(a > k, np.sign(out) * (k + (1 - k) * .72 * np.tanh((a - k) / ((1 - k) * .72))), out)


def write_wav(path, a):
    with wave.open(path, 'wb') as w:
        w.setnchannels(2); w.setsampwidth(2); w.setframerate(SR)
        w.writeframes((np.clip(a, -1, 1) * 32767).astype('<i2').tobytes())


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('base'); ap.add_argument('--out', required=True); ap.add_argument('--score', required=True, help='json: order, levels, look')
    ap.add_argument('--size'); ap.add_argument('--jobs', type=int, default=4); ap.add_argument('--stills', help='comma separated times: write PNGs instead of a film')
    o = ap.parse_args()
    sc = json.load(open(o.score)); order = sc['order']
    assert len(order) == len(TUNE), f'{len(order)} lights for {len(TUNE)} notes'
    args = (o.base, order, sc['levels'], sc['look'])
    if o.stills:
        f = Film(*args, size=[int(v) for v in o.size.split('x')] if o.size else None)
        for t in o.stills.split(','):
            cv2.imwrite(f'{o.out}_{float(t):05.1f}.png', f.frame(int(float(t) * FPS))[..., ::-1])
        print('total', round(f.total, 1), 's'); return
    m = json.load(open(o.base.split('+')[0] + '.json')); w, h = [int(v) for v in o.size.split('x')] if o.size else m['res']; w, h = w // 2 * 2, h // 2 * 2
    notes, end = schedule(order); total = end + OUTRO; N = int(total * FPS)
    global _film
    cv2.setNumThreads(0)                                                  # OpenCV's threads do not survive a fork
    _film = Film(*args, size=(w, h) if [w, h] != m['res'] else None)
    tmp = o.out + '.parts'; os.makedirs(tmp, exist_ok=True)
    cut = [N * i // (o.jobs * 3) for i in range(o.jobs * 3 + 1)]
    jobs = [(a, b, f'{tmp}/{i:03d}.mp4', (w, h)) for i, (a, b) in enumerate(zip(cut, cut[1:]))]
    with ProcessPoolExecutor(o.jobs, mp_context=multiprocessing.get_context('fork'), initializer=_init) as ex:
        for p in ex.map(_work, jobs): print('part', os.path.basename(p), flush=True)
    write_wav(f'{tmp}/sound.wav', soundtrack(notes, end, total, sc.get('pans', [0] * len(order))))
    open(f'{tmp}/list.txt', 'w').write(''.join(f"file '{os.path.basename(j[2])}'\n" for j in jobs))
    subprocess.run(['ffmpeg', '-y', '-loglevel', 'error', '-f', 'concat', '-safe', '0', '-i', f'{tmp}/list.txt', '-i', f'{tmp}/sound.wav', '-c:v', 'copy', '-c:a', 'aac', '-b:a', '192k', '-movflags', '+faststart', '-shortest', o.out], check=True)
    print('film', o.out, round(total, 1), 's', os.path.getsize(o.out) // 1024 // 1024, 'MB')


if __name__ == '__main__':
    main()
