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
WALL = 3.27                             # |y| of the cream brick wall face
BASE = {'N': .085, 'S': .035}           # paving height at the foot of each front (the court is a shallow V)
N_BAYS, S_BAYS = 12, 14                 # even numbers north, odd numbers south, both counted from the east
_N = (24.02, 4.275)                     # east pier and pitch of the evenly spaced north side
PIERS = {                               # pier centres, east to west
    'N': [round(_N[0] - _N[1] * i, 3) for i in range(N_BAYS + 1)],
    # the south side is irregular: nos. 19 and 21 are half as wide again
    'S': [27.28, 23.76, 19.59, 15.73, 12.15, 8.28, 4.36, 1.01, -2.54, -6.35, -11.68, -17.28, -20.57, -23.94, -27.32],
}
N_BLOCK = (PIERS['N'][-1] - .28, PIERS['N'][0] + .28)
S_BLOCK = (PIERS['S'][-1] - .30, PIERS['S'][0] + .30)
EAST_END = {'N': 36.0, 'S': 37.8}       # where the corner buildings reach St Martin's Lane
WEST_END = {'N': -40.45, 'S': -39.75}   # ... and Charing Cross Road


def from_map(x, y):
    """Local map metres (BNG minus origin) -> court frame."""
    v = WORLD_TO_COURT @ Vector((x, y, 0))
    return v.x, v.y


# --- shopfront heights above the paving. The two sides are different designs:
# the north fronts are taller, with one fluted console per pier; the south
# ones are lower, with paired scrolls and a deep cornice.
DIM = {
    'N': dict(sill=.76, head=3.56, plinth=.67, shaft=.50, foot=.56, top=3.46, board=((.070, 3.86), (-.016, 4.19)), cornice=4.539, hood=5.20),
    'S': dict(sill=.68, head=3.03, plinth=.484, shaft=.56, foot=.62, top=3.16, board=((.024, 3.345), (-.171, 3.745)), cornice=3.971, hood=4.40),
}


def dim(no):
    """Heights and profile of the side a shop stands on."""
    return DIM[BAY[no]['side']]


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
