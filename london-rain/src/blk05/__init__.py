"""Block 05 of the walk: Golden Jubilee Bridge, 21:14. Scope, facts and house rules are in BLOCKS.md."""

ORDER = []                                  # module names in this package, in building order; each has build()
BOX = (330, -600, 660, -385)                 # the ground this block owns: x0, y0, x1, y1 in the court frame (metres)
MOON = (-4.4, 28.5)                          # degrees from the court's axis (minus = south) and altitude at this time

# Backdrop buildings to take away once this block models them. GONE: boxes (x0, y0, x1, y1) in which
# whole buildings go; BEYOND: ((box), x, +1 or -1) keeps only the part of a building beyond the line x.
GONE = []
BEYOND = []

RAIN = [((420, 520, -520, -440, 0, 26), 60000)]      # (x0, x1, y0, y1, z0, z1), streaks

# name: (position, target, lens mm, (width, height), exposure, f-stop, focus point or None). A starting point: compose your own.
CAMERAS = {
    '01 The middle of the river': ((478.0, -486.0, 10.4), (700.0, -600.0, 16.0), 26, (1440, 1800), 0.0, 5.6, (520, -508, 11)),
}
