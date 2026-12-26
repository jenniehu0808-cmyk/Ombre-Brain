"""Block 02 of the walk: St Martin's Lane, 21:01. Scope, facts and house rules are in BLOCKS.md."""

ORDER = []                                  # module names in this package, in building order; each has build()
BOX = (44, -150, 62, 50)                 # the ground this block owns: x0, y0, x1, y1 in the court frame (metres)
MOON = (-2.0, 26.5)                          # degrees from the court's axis (minus = south) and altitude at this time

# Backdrop buildings to take away once this block models them. GONE: boxes (x0, y0, x1, y1) in which
# whole buildings go; BEYOND: ((box), x, +1 or -1) keeps only the part of a building beyond the line x.
GONE = []
BEYOND = []

RAIN = [((44, 62, -150, 50, 0, 18), 60000)]      # (x0, x1, y0, y1, z0, z1), streaks

# name: (position, target, lens mm, (width, height), exposure, f-stop, focus point or None). A starting point: compose your own.
CAMERAS = {
    '01 South, from the mouth of the court': ((49.5, 8.0, 1.55), (49.0, -90.0, 7.5), 28, (1440, 1800), 0.0, 5.6, (49, -20, 2)),
}
