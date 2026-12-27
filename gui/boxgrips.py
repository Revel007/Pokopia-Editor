"""The grips on the sides of an exact box in 3D, without a window (see gui/boxsel.py)."""

COLORS = ((232, 84, 84), (96, 200, 110), (92, 150, 245))       # X red, Y green, Z blue, as in most 3D programs


def handles(box, size):
    """{(axis, end): (x, y, z, w, h, d)}: a small cube in front of the middle of each side of a box."""
    lo, hi = box[:3], [v + 1 for v in box[3:]]
    mid = [(a + b) / 2 for a, b in zip(lo, hi)]
    out = {}
    for a in range(3):
        for end in (0, 1):
            c = list(mid)
            c[a] = lo[a] - size * 0.75 if end == 0 else hi[a] + size * 0.75
            out[a, end] = (c[0] - size / 2, c[1] - size / 2, c[2] - size / 2, size, size, size)
    return out


def handle_size(cam_dist):
    """Handles keep about the same size on screen."""
    return max(0.35, min(6.0, cam_dist * 0.02))


def pick_handle(ray, hs):
    """Key of the nearest handle a ray (origin, unit direction) meets, or None. A handle is a bit easier to hit than it
    looks."""
    from gui.mesh3d import _ray_box
    best = None
    for k, (x, y, z, w, h, d) in hs.items():
        g = w * 0.25
        t = _ray_box(ray[0], ray[1], (x - g, y - g, z - g), (x + w + g, y + h + g, z + d + g))
        if t is not None and (best is None or t < best[0]):
            best = (t, k)
    return best[1] if best else None


def along(ray, p, axis):
    """Where on the line through p along an axis a ray comes closest: the coordinate on that axis, None if the ray
    runs along the line."""
    o, d = ray
    w = [o[i] - p[i] for i in range(3)]
    b = d[axis]
    den = 1 - b * b
    if den < 1e-3:
        return None
    return p[axis] + (w[axis] - b * sum(d[i] * w[i] for i in range(3))) / den


class Drag:
    """A handle being dragged: moved(ray) gives the new box."""

    def __init__(self, box, key, ray, size, limits):
        self.box, self.key, self.limits = tuple(box), key, limits
        x, y, z, w, h, d = handles(box, size)[key]
        self.p = (x + w / 2, y + h / 2, z + d / 2)
        self.start = along(ray, self.p, key[0])

    def moved(self, ray):
        axis, end = self.key
        at = along(ray, self.p, axis) if ray else None
        if at is None or self.start is None:
            return None
        i = axis + 3 * end
        v = self.box[i] + round(at - self.start)
        b = list(self.box)
        b[i] = min(max(v, self.limits[axis]), b[axis + 3]) if end == 0 else max(min(v, self.limits[axis + 3]), b[axis])
        return tuple(b)


def handle_previews(box, size, hot, add):
    """Draw the handles with the previews' add(x0, y0, z0, x1, y1, z1, colour, fill alpha, edge alpha)."""
    for k, (x, y, z, w, h, d) in handles(box, size).items():
        c = COLORS[k[0]]
        if k == hot:
            c = tuple(min(255, int(v + (255 - v) * 0.5)) for v in c)
        add(x, y, z, x + w, y + h, z + d, c, 235, 255)


def inside(part, box, whole):
    """True if part (x0, y0, z0, x1, y1, z1) is in the box: all of it (whole), or any of it."""
    if whole:
        return all(box[i] <= part[i] and part[i + 3] <= box[i + 3] for i in range(3))
    return all(part[i] <= box[i + 3] and box[i] <= part[i + 3] for i in range(3))
