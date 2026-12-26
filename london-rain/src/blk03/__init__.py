"""Block 03 of the walk: St Martin-in-the-Fields and Trafalgar Square, 21:04. Scope, facts and house rules are in BLOCKS.md."""

ORDER = []                                  # module names in this package, in building order; each has build()
BOX = (-75, -345, 112, -150)                 # the ground this block owns: x0, y0, x1, y1 in the court frame (metres)
MOON = (-2.5, 26.9)                          # degrees from the court's axis (minus = south) and altitude at this time

# Backdrop buildings to take away once this block models them. GONE: boxes (x0, y0, x1, y1) in which
# whole buildings go; BEYOND: ((box), x, +1 or -1) keeps only the part of a building beyond the line x.
GONE = []
BEYOND = []

RAIN = [((-10, 40, -330, -160, 0, 24), 60000)]      # (x0, x1, y0, y1, z0, z1), streaks

# name: (position, target, lens mm, (width, height), exposure, f-stop, focus point or None). A starting point: compose your own.
CAMERAS = {
    '01 The portico and the square': ((6.0, -176.0, 1.6), (26.0, -262.0, 14.0), 26, (1440, 1800), 0.0, 5.6, (20, -215, 4)),
}
