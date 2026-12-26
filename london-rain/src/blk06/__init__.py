"""Block 06 of the walk: Royal Festival Hall, 21:22. Scope, facts and house rules are in BLOCKS.md."""

ORDER = []                                  # module names in this package, in building order; each has build()
BOX = (640, -680, 860, -480)                 # the ground this block owns: x0, y0, x1, y1 in the court frame (metres)
MOON = (-6.0, 29.7)                          # degrees from the court's axis (minus = south) and altitude at this time

# Backdrop buildings to take away once this block models them. GONE: boxes (x0, y0, x1, y1) in which
# whole buildings go; BEYOND: ((box), x, +1 or -1) keeps only the part of a building beyond the line x.
GONE = []
BEYOND = []

RAIN = [((650, 740, -600, -500, 0, 26), 60000)]      # (x0, x1, y0, y1, z0, z1), streaks

# name: (position, target, lens mm, (width, height), exposure, f-stop, focus point or None). A starting point: compose your own.
CAMERAS = {
    '01 The river front': ((664.0, -520.0, 1.6), (712.0, -560.0, 9.0), 26, (1440, 1800), 0.0, 5.6, (700, -548, 5)),
}
