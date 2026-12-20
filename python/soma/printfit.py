"""Printed parts that slide, turn or screw on each other: the clearance a fit needs in a filament, and the filament
pairs that bind and wear when they rub on themselves (carbon-fiber nylon such as PAHT-CF above all).

In model.py: `GAP = fit_clearance("thread", "PAHT-CF", mate="PAHT-CF", nozzle=0.6)` gives the clearance per side in mm.
The Bambu export (`soma export --all --format 3mf --bambu --plate`) knows the filament of every part: it looks for
parts in such a pair that run on each other in the model (a bolt in its nut, a pin in its bore) and says what they
need. The background and the sources are in docs/printed-fits-fiber-nylon.md.

The numbers are starting points for a calibrated printer, from the clearances the 3D printing skill uses for PLA and
PETG and from what is known about the materials, not measurements of every filament: a fit that matters deserves a
test print of the two mating features.
"""
import re

FITS = ("press", "sliding", "loose", "thread")

# Per family: clearance per side in mm with a 0.4 mm nozzle for a sliding or turning fit (pin in a bore, hinge) and
# for a thread (radial: half the difference of the diameters of the two threads), and how the family wears against
# itself. The PLA and PETG values are the 3D printing skill's (0.3 mm, PETG 0.1 mm more).
FAMILIES = {
    "pla": dict(label="PLA", sliding=0.30, thread=0.20),
    "petg": dict(label="PETG", sliding=0.40, thread=0.25),
    "abs": dict(label="ABS/ASA", sliding=0.30, thread=0.20),
    "pc": dict(label="PC", sliding=0.30, thread=0.20),
    "tpu": dict(label="TPU", sliding=0.40, thread=0.30),
    # Unfilled nylon: tough, but nylon on nylon has high friction and adhesive wear, it squeaks and sticks
    "nylon": dict(label="nylon", sliding=0.35, thread=0.25),
    # PLA-CF, PETG-CF, ASA-CF, PET-CF, PPS-CF ...: rough surface with fiber ends in it, the fibers abrade
    "fiber": dict(label="fiber-filled", sliding=0.35, thread=0.25),
    # PAHT-CF, PA6-CF, PA6-GF, PPA-CF ...: both of the above, and printed with the coarser 0.6 mm nozzle
    "fiber_nylon": dict(label="fiber-filled nylon", sliding=0.35, thread=0.25),
}
# Extra clearance per side for a pair that wears on itself: rubbing roughens the faces and the dust stays in the gap
PAIR_EXTRA = {"poor": 0.10, "fair": 0.05}
# Extra clearance per side for nylon based on PA6 or PA66: it takes up several times the water of PA12-based nylon
# (PAHT-CF: 0.88 % at 55 % RH, Bambu's data sheet) and swells with it after printing
WET_EXTRA = 0.05
# Extra clearance per mm of nozzle above 0.4 mm: wider lines, coarser steps on curved and slanted faces
NOZZLE_EXTRA = 0.25
# A loose fit gets this much more than a sliding one; a press fit has this much
LOOSE_EXTRA = 0.10
PRESS = 0.05

_NYLON = re.compile(r"(PAHT|PPA|PA\d*|NYLON)(?:-(CF|GF))?")
_FIBER = re.compile(r"(PLA|PETG|PET|PCTG|ABS|ASA|PC|PPS|PP|PE|TPU)-(CF|GF)")
_PLAIN = {"PLA": "pla", "PETG": "petg", "PET": "petg", "PCTG": "petg", "ABS": "abs", "ASA": "abs", "PC": "pc",
          "TPU": "tpu", "TPE": "tpu"}


def classify(name):
    """The family of a filament from its name or type ("Bambu PAHT-CF", "PA6-GF", "PETG HF", "PLA Basic @BBL P2S"):
    dict(family, label, wet), or None for a filament this module does not know (it is then treated like PLA)."""
    for tok in re.split(r"[\s_/@()]+", str(name or "").upper()):
        tok = tok.strip("-")
        m = _NYLON.fullmatch(tok)
        if m:
            fam = "fiber_nylon" if m.group(2) else "nylon"
            wet = m.group(1) in ("PA6", "PA66")
            return dict(family=fam, label=FAMILIES[fam]["label"], wet=wet)
        if _FIBER.fullmatch(tok):
            return dict(family="fiber", label=FAMILIES["fiber"]["label"], wet=False)
        if tok in _PLAIN:
            fam = _PLAIN[tok]
            return dict(family=fam, label=FAMILIES[fam]["label"], wet=False)
    return None


def pair_rating(a, b):
    """How two filaments wear on each other where they slide, turn or screw: ("poor" | "fair" | None, why). None
    means nothing beyond the usual clearance. a and b: filament names or types, or classify() results."""
    ca = a if isinstance(a, dict) or a is None else classify(a)
    cb = b if isinstance(b, dict) or b is None else classify(b)
    fa, fb = (ca or {}).get("family"), (cb or {}).get("family")
    pair = {fa, fb}
    if pair == {"fiber_nylon"}:
        return "poor", ("fiber-filled nylon on itself binds and wears (nylon sticks to nylon, the fiber ends in both "
                        "faces abrade each other, the black dust stays in the gap)")
    if pair <= {"fiber_nylon", "fiber"} and fa and fb:
        return "fair", "fiber-filled faces abrade each other (the fiber ends in both faces grind)"
    if pair <= {"fiber_nylon", "nylon"} and fa and fb:
        return "fair", "nylon on nylon has high friction and sticks (adhesive wear): it squeaks and binds"
    return None, ""


def fit_clearance(fit="sliding", material="PLA", mate=None, nozzle=0.4):
    """Clearance per side in mm for a printed fit between a part in `material` and one in `mate` (default: the same
    filament), printed with this nozzle (mm).

    fit: "sliding" (sliding or turning: a pin in a bore, a hinge, a lid that slides), "loose" (sliding with play),
    "thread" (radial: the outer thread's diameters are 2 x this smaller than the inner thread's), or "press".
    material, mate: filament names or types ("PAHT-CF", "Bambu PETG HF", "PLA"); unknown ones count as PLA.

    Fiber-filled nylon on itself (PAHT-CF on PAHT-CF) gets the most: `fit_clearance("thread", "PAHT-CF", nozzle=0.6)`
    is 0.40 mm, against 0.20 mm for PLA. Starting points for a calibrated printer: print the two mating features as a
    test when the fit matters."""
    if fit in ("turning", "rotating", "slide"):
        fit = "sliding"
    if fit not in FITS:
        raise ValueError(f"fit_clearance: fit {fit!r} is not one of: {', '.join(FITS)}")
    ca, cb = classify(material), classify(mate if mate is not None else material)
    try:
        nz = float(nozzle) if nozzle is not None else 0.4
    except (TypeError, ValueError):
        raise ValueError(f"fit_clearance: nozzle {nozzle!r} is not a number (mm)") from None
    if not 0.1 <= nz <= 1.2:
        raise ValueError(f"fit_clearance: nozzle {nz:g} mm is outside 0.1 to 1.2 mm")
    if fit == "press":
        return PRESS
    key = "thread" if fit == "thread" else "sliding"
    base = max(FAMILIES[(c or {}).get("family") or "pla"][key] for c in (ca, cb))
    rating, _ = pair_rating(ca, cb)
    extra = PAIR_EXTRA.get(rating, 0.0)
    if any((c or {}).get("wet") for c in (ca, cb)):
        extra += WET_EXTRA
    extra += max(0.0, nz - 0.4) * NOZZLE_EXTRA
    if fit == "loose":
        extra += LOOSE_EXTRA
    return round(base + extra, 2)


# --- Parts that run on each other in the model --------------------------------------------------------------------

# Faces closer than this count as running on each other, mm
NEAR = 1.0
# Less area than this at such a distance is an edge passing by, not a fit, mm²
MIN_AREA = 5.0
# Mesh deflection for the check, mm: fine enough for the flanks of a thread, the gap is measured to about twice this
MESH_TOL = 0.02
# At most this many pairs in the notes
MAX_PAIRS = 8
# Sample spacing on the faces, mm, and the most sample points per pair
SAMPLE = 0.5
MAX_SAMPLES = 150000


def _bbox(pos):
    return pos.min(axis=0), pos.max(axis=0)


def _near_stats(ma, mb, contact):
    """Gaps from the faces of mesh ma to mesh mb (along the outward normal, analysis.py's clearance), within NEAR:
    dict(gap, touch, overlap areas in mm², min_gap, at) or None when they do not come that close."""
    import numpy as np
    from . import analysis
    pa, ia = ma["positions"].astype(float), ma["indices"].astype(np.int64)
    pb, ib = mb["positions"].astype(float), mb["indices"].astype(np.int64)
    if not ia.size or not ib.size:
        return None
    lo, hi = _bbox(pb)
    lo, hi = lo - NEAR, hi + NEAR
    tri = pa[ia]
    keep = np.all((tri.max(axis=1) >= lo) & (tri.min(axis=1) <= hi), axis=1)
    if not keep.any():
        return None
    used = np.unique(ia[keep])
    remap = np.full(len(pa), -1, dtype=np.int64)
    remap[used] = np.arange(len(used))
    nrm = ma["normals"].astype(float)
    pos2, _, idx2 = analysis._subdivide(pa[used], nrm[used], remap[ia[keep]], SAMPLE, MAX_SAMPLES)
    t = pos2[idx2]
    fn = np.cross(t[:, 1] - t[:, 0], t[:, 2] - t[:, 0])
    area = np.linalg.norm(fn, axis=1) / 2
    fn = fn / np.maximum(np.linalg.norm(fn, axis=1, keepdims=True), 1e-12)
    vals = analysis._clearance(t, fn, analysis._polydata(pb, ib), NEAR, contact)
    overlap = vals < -contact
    touch = np.abs(vals) <= contact
    gap = (vals > contact) & (vals < NEAR)
    near = overlap | touch | gap
    if float(area[near].sum()) < MIN_AREA:
        return None
    # Faces that only rest flush on each other (brackets screwed together) are no fit: a thread or a bore leaves a gap
    if float(area[gap].sum()) < MIN_AREA and float(area[overlap].sum()) < 1.0:
        return None
    out = dict(gap=float(area[gap].sum()), touch=float(area[touch].sum()), overlap=float(area[overlap].sum()),
               min_gap=None, at=None)
    if gap.any():
        # The smallest gap over a little area, not a single sliver triangle
        order = np.argsort(vals[gap])
        g_vals, g_area, g_tri = vals[gap][order], area[gap][order], t[gap][order]
        k = int(min(np.searchsorted(np.cumsum(g_area), 1.0), len(g_vals) - 1))
        out["min_gap"] = float(g_vals[k])
        out["at"] = [round(float(x), 1) for x in g_tri[k].mean(axis=0)]
    return out


def _short(name):
    """A filament preset name without its printer part: "Bambu PAHT-CF @BBL P2S 0.6 nozzle" -> "Bambu PAHT-CF"."""
    return str(name).split(" @")[0]


def _fmt_area(a):
    return f"{a / 100:.2f} cm²" if a >= 10 else f"{a:.1f} mm²"


def rubbing_notes(parts, filament_of, nozzle=0.4):
    """Notes for the Bambu export: parts whose filaments wear on each other (pair_rating) and that come within NEAR
    of each other in the model, with what they need. parts: registry entries (assembled pose); filament_of: part name
    -> filament name. Lines that start with "note: " are advice, the others warnings (no clearance at all, or less
    than even a thread needs)."""
    cands = []
    for p in parts:
        c = classify(filament_of.get(p["name"]))
        if c and c["family"] in ("fiber_nylon", "fiber", "nylon"):
            cands.append((p, c))
    pairs = []
    for i in range(len(cands)):
        for j in range(i + 1, len(cands)):
            rating, why = pair_rating(cands[i][1], cands[j][1])
            if rating:
                pairs.append((cands[i], cands[j], rating, why))
    if not pairs:
        return []
    # The bounding boxes first: most pairs are far apart and need no mesh
    boxes = {}
    for (p, _), (q, _), _, _ in pairs:
        for r in (p, q):
            if r["name"] not in boxes:
                bb = r["shape"].BoundingBox()
                boxes[r["name"]] = ((bb.xmin, bb.ymin, bb.zmin), (bb.xmax, bb.ymax, bb.zmax))
    close = lambda a, b: all(boxes[a][0][k] - NEAR <= boxes[b][1][k] and boxes[b][0][k] - NEAR <= boxes[a][1][k]
                             for k in range(3))
    pairs = [x for x in pairs if close(x[0][0]["name"], x[1][0]["name"])]
    if not pairs:
        return []
    from . import mesher
    meshes = {}

    def mesh(p):
        if p["name"] not in meshes:
            meshes[p["name"]] = mesher.mesh_shape(p["shape"], MESH_TOL, 0.2)
        return meshes[p["name"]]

    contact = 2 * MESH_TOL
    notes = []
    for (p, ca), (q, cb), rating, why in pairs:
        if len(notes) >= MAX_PAIRS:
            notes.append(f"note: more parts in {', '.join(sorted({ca['label'], cb['label']}))} run on each other, "
                         f"only the first {MAX_PAIRS} pairs are listed")
            break
        # Sample the part with less surface (the pin, the bolt): its faces see the other one
        a, b = (p, q) if p["shape"].Area() <= q["shape"].Area() else (q, p)
        try:
            st = _near_stats(mesh(a), mesh(b), contact)
        except Exception as e:  # the check must not break the export
            notes.append(f"note: could not check whether {a['name']!r} and {b['name']!r} rub on each other "
                         f"({type(e).__name__}: {e})")
            continue
        if not st:
            continue
        fa, fb = filament_of.get(p["name"]), filament_of.get(q["name"])
        slide = fit_clearance("sliding", fa, fb, nozzle)
        thread = fit_clearance("thread", fa, fb, nozzle)
        mats = f"both print in {_short(fa)}" if fa == fb else f"print in {_short(fa)} and {_short(fb)}"
        where = []
        if st["min_gap"] is not None:
            where.append(f"gaps down to {st['min_gap']:.2f} mm at ({', '.join(f'{x:g}' for x in st['at'])}) "
                         f"over {_fmt_area(st['gap'])}")
        if st["touch"] >= MIN_AREA:
            where.append(f"{_fmt_area(st['touch'])} touching")
        if st["overlap"] >= 1.0:
            where.append(f"{_fmt_area(st['overlap'])} overlapping")
        if not where:
            where.append(f"{_fmt_area(st['touch'] + st['overlap'])} touching")
        # A 60-degree thread with radial clearance c shows a gap of about c/2 between its flanks: below that even a
        # thread is too tight. Faces that overlap have no clearance at all (both modeled to the nominal size).
        tight = st["overlap"] >= 1.0 or (st["min_gap"] is not None and st["min_gap"] < thread / 2 - contact)
        text = (f"{'' if tight else 'note: '}{p['name']!r} and {q['name']!r} {mats} and run close together: "
                f"{', '.join(where)}. {why[0].upper() + why[1:]}. Where they slide, turn or screw: {slide:.2f} mm per "
                f"side for sliding or turning, {thread:.2f} mm radial for a thread (about {thread / 2:.2f} mm between "
                "the flanks of a 60° thread; soma's fit_clearance)")
        if rating == "poor":
            text += (", coarse threads (pitch 2 mm or more), better one of the two in PETG or PLA or a metal insert, "
                     "and grease (PTFE or silicone)")
        else:
            text += ", and grease where they move"
        text += ". Fixed or resting faces are fine."
        if tight:
            text += " Too tight for any moving fit" + (": the parts overlap." if st["overlap"] >= 1.0 else ".")
        notes.append(text)
    return notes
