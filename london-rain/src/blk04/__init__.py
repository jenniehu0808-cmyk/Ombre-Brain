"""Block 04 of the walk: Villiers Street, 21:09. Scope, facts and house rules are in BLOCKS.md."""

ORDER = []                                  # module names in this package, in building order; each has build()
BOX = (105, -425, 330, -225)                 # the ground this block owns: x0, y0, x1, y1 in the court frame (metres)
MOON = (-3.5, 27.7)                          # degrees from the court's axis (minus = south) and altitude at this time

# Backdrop buildings to take away once this block models them. GONE: boxes (x0, y0, x1, y1) in which
# whole buildings go; BEYOND: ((box), x, +1 or -1) keeps only the part of a building beyond the line x.
GONE = []
BEYOND = []

RAIN = [((200, 310, -330, -240, 0, 20), 60000)]      # (x0, x1, y0, y1, z0, z1), streaks

# name: (position, target, lens mm, (width, height), exposure, f-stop, focus point or None). A starting point: compose your own.
CAMERAS = {
    '01 Down the hill': ((214.0, -262.0, 1.6), (292.0, -346.0, 1.0), 28, (1440, 1800), 0.0, 5.6, (240, -290, 2)),
}
