"""Where everything is. One source of truth for dimensions (metres).

COURT frame: x = along the court, Charing Cross Road (-) to St Martin's Lane
(+); y = across it, north (+); z = up from the paving at the centre line.
"""
import json
import math
import os

from mathutils import Matrix, Vector

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.normpath(os.path.join(HERE, '..', '..'))
DATA = os.path.join(ROOT, 'data')
FONTS = os.path.join(ROOT, 'fonts')

# --- court frame -> walk/world frame (east, north about BNG 530030, 180747)
BNG_ORIGIN = (530030.0, 180747.0)
COURT_ORIGIN = (0.0, 3.0)
COURT_ANGLE = 3.4                       # degrees, counter-clockwise from east
COURT_TO_WORLD = Matrix.Translation((*COURT_ORIGIN, 0)) @ Matrix.Rotation(math.radians(COURT_ANGLE), 4, 'Z')
WORLD_TO_COURT = COURT_TO_WORLD.inverted()

# --- plan (survey: Street View July 2026 and dated photographs, 2005 to 2026)
FACE = 3.17                             # |y| of the pilaster faces: 6.34 m between fronts
WALL = 3.29                             # |y| of the upper brick wall face
BASE = {'N': .085, 'S': .035}           # paving height at the foot of each front (the court is a shallow V)
N_BAYS, S_BAYS = 12, 14                 # even numbers north, odd numbers south, both counted from the east
_N = (24.02, 4.275)                     # east pier and pitch of the evenly spaced north side
PIERS = {                               # pier centres, east to west
    'N': [round(_N[0] - _N[1] * i, 3) for i in range(N_BAYS + 1)],
    # the south side is irregular: nos. 19 and 21 are half as wide again
    'S': [26.62, 23.10, 18.93, 15.07, 11.49, 7.62, 3.70, .35, -3.20, -7.01, -12.34, -17.94, -21.23, -24.60, -27.98],
}
N_BLOCK = (PIERS['N'][-1] - .28, PIERS['N'][0] + .28)
S_BLOCK = (PIERS['S'][-1] - .30, PIERS['S'][0] + .30)
EAST_END = {'N': 36.0, 'S': 37.8}       # where the corner buildings reach St Martin's Lane
WEST_END = {'N': -40.45, 'S': -39.75}   # ... and Charing Cross Road


def from_map(x, y):
    """Local map metres (BNG minus origin) -> court frame."""
    v = WORLD_TO_COURT @ Vector((x, y, 0))
    return v.x, v.y


# --- shopfront heights
Z = dict(
    plinth=.52,                         # top of the pilaster base block
    band=2.55,                          # thin moulding part-way up the pilaster
    cap0=3.26, cap1=3.48,               # pilaster capital
    fascia0=3.56, fascia1=4.20,         # sloping name board
    cornice0=4.20, cornice1=4.52,       # shop cornice
    hood=4.98,                          # top of the round console cap
    sill=.78,                           # shop window sill
    transom=2.62,                       # transom bar
    head=3.40,                          # top of the shop window
)
PILASTER_W = .40
RECESS = 1.05                           # depth of the doorway recess
ROOM = 3.2                              # depth of the modelled shop interior


def _bays():
    out = []
    for side, first in (('N', 2), ('S', 1)):
        P = PIERS[side]
        for i in range(len(P) - 1):     # east to west
            out.append(dict(side=side, i=i, no=first + 2 * i, x0=P[i + 1], x1=P[i]))
    for b in out:
        b['cx'] = .5 * (b['x0'] + b['x1']); b['w'] = b['x1'] - b['x0']
        b['key'] = f"{b['side']}{b['no']}"
    return out


BAYS = _bays()
BAY = {b['no']: b for b in BAYS}


def side_matrix(side, x=0.0, y=FACE, z=0.0):
    """Local shop frame -> court frame.

    Local frame, standing in the court and facing the shop: +X to the right,
    +Y into the building, +Z up from the paving, origin on the pilaster face.
    """
    z += BASE[side]
    if side == 'N':                     # facing north: right is east
        return Matrix.Translation((x, y, z))
    return Matrix.Translation((x, -y, z)) @ Matrix.Rotation(math.pi, 4, 'Z')


def bay_matrix(no):
    """Local frame at the centre of a bay (x from -w/2 to w/2, left to right)."""
    b = BAY[no]
    return side_matrix(b['side'], b['cx'])


def load(name):
    with open(os.path.join(DATA, name), encoding='utf-8') as f:
        return json.load(f)


def shops():
    """Survey table: {number: {...}}."""
    return {int(k): v for k, v in load('shops.json').items()}
