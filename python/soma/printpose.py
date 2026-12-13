"""Print orientation of a part, separate from its pose in the model: add_part(..., print_rotate=(rx, ry, rz)).

The viewer, the STEP files and the drawings keep the assembled pose. Exports for printing (STL, 3MF, AMF and the Bambu
Studio project) turn each part by its print rotation first, so a shelf can stand assembled in the model and still
print with every board flat on the bed.

A rotation is kept as a 3x3 matrix (rows), so the rotation of a component's instance can be taken out again: a part of
a component keeps the print orientation its own model gave it, however the instance is turned in this model.
Angles are degrees about X, then Y, then Z (fixed axes, R = Rz Ry Rx), the same as "rotate" in print-settings.json.
"""
import math

# Formats for slicers: they get the print orientation. OBJ, glTF and GLB (rendering, game engines) keep the model's pose
PRINT_FORMATS = ("3mf", "stl", "amf")
# A part counts as lying flat when the planar faces on the bed cover at least this share of its largest planar face
FLAT_SHARE = 0.5
# Smallest planar face worth a note, mm²: tiny parts (pins, washers) are left alone
MIN_FACE_AREA = 25.0
# A face lies on the bed when all of it is this close to it, mm: well within the squashed first layer
ON_BED = 0.1

IDENTITY = ((1.0, 0.0, 0.0), (0.0, 1.0, 0.0), (0.0, 0.0, 1.0))


def matrix(deg):
    """Rotation matrix for (rx, ry, rz) in degrees, R = Rz Ry Rx."""
    ax, ay, az = (math.radians(a) for a in deg)
    cx, sx, cy, sy, cz, sz = math.cos(ax), math.sin(ax), math.cos(ay), math.sin(ay), math.cos(az), math.sin(az)
    rx = ((1, 0, 0), (0, cx, -sx), (0, sx, cx))
    ry = ((cy, 0, sy), (0, 1, 0), (-sy, 0, cy))
    rz = ((cz, -sz, 0), (sz, cz, 0), (0, 0, 1))
    return mul(rz, mul(ry, rx))


def mul(a, b):
    return tuple(tuple(sum(a[i][k] * b[k][j] for k in range(3)) for j in range(3)) for i in range(3))


def transpose(a):
    return tuple(tuple(a[j][i] for j in range(3)) for i in range(3))


def apply(m, v):
    return tuple(sum(m[i][k] * v[k] for k in range(3)) for i in range(3))


def angles(m):
    """(rx, ry, rz) in degrees for a rotation matrix, rounded to 0.01 degree (a 400 mm face then lies within ON_BED),
    without -0.0."""
    ry = math.degrees(math.asin(max(-1.0, min(1.0, -m[2][0]))))
    if abs(m[2][0]) < 1 - 1e-9:
        rx = math.degrees(math.atan2(m[2][1], m[2][2]))
        rz = math.degrees(math.atan2(m[1][0], m[0][0]))
    else:  # gimbal lock: X and Z turn about the same axis, put all of it into X
        rx = math.degrees(math.atan2(-m[1][2], m[1][1]))
        rz = 0.0
    return tuple(round(a, 2) + 0.0 for a in (rx, ry, rz))


def parse(value):
    """The print_rotate argument of add_part: None or three numbers (degrees). Returns the matrix or None."""
    if value is None:
        return None
    try:
        deg = tuple(float(a) for a in value)
    except (TypeError, ValueError):
        deg = ()
    if len(deg) != 3 or not all(math.isfinite(a) for a in deg):
        raise ValueError(f"print_rotate must be three angles in degrees about X, Y and Z, e.g. (90, 0, 0), not {value!r}")
    return matrix(deg)


def location_rotation(loc):
    """The rotation part of a cq.Location as a matrix."""
    t = loc.wrapped.Transformation()
    return tuple(tuple(t.Value(i, j) for j in (1, 2, 3)) for i in (1, 2, 3))


def is_identity(m):
    return m is None or all(abs(m[i][j] - IDENTITY[i][j]) < 1e-9 for i in range(3) for j in range(3))


def turned(shape, m):
    """The shape turned by m about the center of its bounding box (it stays where it was, only turned)."""
    if is_identity(m):
        return shape
    from OCP.gp import gp_Trsf
    import cadquery as cq
    c = shape.BoundingBox().center
    rc = apply(m, (c.x, c.y, c.z))
    t = gp_Trsf()
    t.SetValues(m[0][0], m[0][1], m[0][2], c.x - rc[0],
                m[1][0], m[1][1], m[1][2], c.y - rc[1],
                m[2][0], m[2][1], m[2][2], c.z - rc[2])
    return shape.moved(cq.Location(t))


def for_print(part):
    """The part's shape in its print orientation (registry entry with shape and print_rotation)."""
    return turned(part["shape"], part.get("print_rotation"))


def note_for(part, after=None):
    """flat_note for a registry entry."""
    owner = (part.get("component") or {}).get("name") if part.get("print_frame") is not None else None
    return flat_note(part["name"], part["shape"], part.get("print_rotation"), after, part.get("print_frame"), owner)


def _rotate_down(n):
    """A rotation that turns the direction n to -Z (first about X, then about Y)."""
    nx, ny, nz = n
    r = math.hypot(ny, nz)
    a = math.atan2(ny, nz) if r > 1e-12 else 0.0
    b = math.atan2(nx, -r)
    return mul(matrix((0, math.degrees(b), 0)), matrix((math.degrees(a), 0, 0)))


def flat_note(name, shape, current=None, after=None, frame=None, component=None):
    """A note when a part in its print orientation does not lie on its largest flat face: the planar faces on the bed
    cover less than FLAT_SHARE of it. Names the print_rotate that puts that face down. shape is the part in its model
    pose, current its print rotation (matrix or None), after a rotation that follows it for every part (the "rotate"
    of print-settings.json) or None. A part of a component: frame turns the component's own frame into this model,
    component is its folder in components/, the note then names the print_rotate for the component's model.
    Report only (E28): the export does not turn the part itself."""
    current = current or IDENTITY
    total = mul(after, current) if after else current
    faces = []
    for f in shape.Faces():
        if f.geomType() != "PLANE":
            continue
        try:
            n = f.normalAt()
        except Exception:  # a face OCCT cannot evaluate: leave it out of the check
            continue
        faces.append((f.Area(), apply(total, (n.x, n.y, n.z)), f))
    if not faces:
        return None
    # Only a face with nothing of the part beyond it can lie on the bed (the underside of a screw head cannot, the
    # shank is in the way): along its outward normal no vertex lies further out. Vertices only, as below
    verts = [v.toTuple() for v in shape.Vertices()]
    pts = [apply(total, v) for v in verts]
    outer = lambda n, f: f.Vertices() and (max(sum(a * b for a, b in zip(p, n)) for p in pts)
                                           - sum(a * b for a, b in zip(apply(total, f.Vertices()[0].toTuple()), n)) < 0.01)
    candidates = [x for x in faces if outer(x[1], x[2])]
    if not candidates:
        return None
    largest = max(candidates, key=lambda x: x[0])
    if largest[0] < MIN_FACE_AREA:
        return None
    # Heights in the print orientation (turned about the center, as turned() does). The lowest vertex stands for the
    # bed: a flat face lying down has its vertices there. A curved bump below it without a vertex at its lowest point
    # goes unseen, then the check stays silent (no note is better than a wrong one)
    c = shape.BoundingBox().center
    height = lambda v: apply(total, (v[0] - c.x, v[1] - c.y, v[2] - c.z))[2]
    zmin = min(height(v.toTuple()) for v in shape.Vertices()) if shape.Vertices() else 0.0
    on_bed = 0.0
    for area, n, f in faces:
        vs = f.Vertices()
        if n[2] < -0.99 and vs and max(height(v.toTuple()) for v in vs) - zmin < ON_BED:
            on_bed += area
    if on_bed >= FLAT_SHARE * largest[0]:
        return None
    # The fix as a new print_rotate: the rotation that turns the largest face down, put in front of everything after it
    down = _rotate_down(largest[1])
    after_t = transpose(after) if after else IDENTITY
    # A turn about Z afterwards keeps the face down: of those, the angles that are simplest to read ((180, 0, 0)
    # instead of (180, 0, 180))
    options = [angles(mul(mul(after_t, mul(matrix((0, 0, z)), mul(down, total))), frame or IDENTITY)) for z in (0, 90, 180, -90)]
    suggestion = min(options, key=lambda a: (sum(1 for x in a if x), sum(abs(x) for x in a)))
    rot = f"print_rotate=({', '.join('%g' % a for a in suggestion)})"
    where = (f"{rot} for this part in the component's own model (components/{component}/model.py)" if component
             else f"add_part(..., {rot})")
    return (f"{name!r} does not lie flat for printing: it stands on {on_bed:.0f} mm² of flat faces, its largest flat face "
            f"has {largest[0]:.0f} mm². If that is not on purpose, {where} puts that face on the bed (the model keeps its pose)")
