"""Infill patterns of Bambu Studio: what each is good for, and checks of a print's pattern and density against what
the part is set up for. Used by the Bambu export (a note per problem) and by `soma bambu-settings sparse_infill_pattern`
(the table). Background and sources: docs/infill-patterns.md.

The ratings come from OrcaSlicer's test of its patterns (a cube, a Benchy and a bunny at 5 to 50 % density), which
shares the pattern code with Bambu Studio, and from Prusa's description of the patterns. Hilbert Curve, Archimedean
Chords and Octagram Spiral are rated low from Prusa's description (looks, flexibility); 2D Lattice is not rated.
"""
import re

# Bambu Studio's value (sparse_infill_pattern) -> label, strength in X-Y and Z, print time, material, whether lines
# cross within a layer (the nozzle runs over material it just laid down), and what the pattern is for
PATTERNS = {
    "grid": dict(label="Grid", xy="high", z="high", time="normal-low", material="normal", crossing=True,
                 use="general parts, fast; below 40 % (the nozzle hits the crossings above)"),
    "gyroid": dict(label="Gyroid", xy="high", z="high", time="normal", material="normal", crossing=False,
                   use="strength in every direction, high densities, TPU; no crossings"),
    "cubic": dict(label="Cubic", xy="high", z="high", time="normal-low", material="normal", crossing=True,
                  use="strength in every direction, a little faster than gyroid"),
    "adaptivecubic": dict(label="Adaptive Cubic", xy="normal-high", z="normal-high", time="low", material="low",
                          crossing=True, use="large parts: dense near the walls and the top, sparse inside"),
    "triangles": dict(label="Triangles", xy="high", z="normal", time="normal-low", material="normal", crossing=True,
                      use="stiff in the layer plane (flat parts loaded in their plane); triple crossings"),
    "tri-hexagon": dict(label="Tri-hexagon", xy="high", z="normal-high", time="low", material="normal",
                        crossing=True, use="stiff in the layer plane, fast"),
    "honeycomb": dict(label="Honeycomb", xy="high", z="high", time="ultra-high", material="normal-high",
                      crossing=False, use="stiff in bending, but about twice the print time and 25 % more material"),
    "3dhoneycomb": dict(label="3D Honeycomb", xy="normal-high", z="normal-high", time="ultra-high",
                        material="normal-low", crossing=False, use="slow; some flexibility; can leave pinholes in tops"),
    "zig-zag": dict(label="Rectilinear", xy="normal-low", z="low", time="normal-low", material="normal",
                    crossing=False, use="fastest; the pattern for 100 % (solid) infill; weak between layers"),
    "zigzag": dict(label="Zig Zag", xy="normal-low", z="low", time="normal-low", material="normal", crossing=False,
                   use="like Rectilinear as one continuous line, fewer retractions"),
    "alignedrectilinear": dict(label="Aligned Rectilinear", xy="normal-low", z="normal", time="normal-low",
                               material="normal", crossing=False,
                               use="same direction on every layer: very weak along the lines"),
    "line": dict(label="Line", xy="low", z="low", time="normal-low", material="normal", crossing=False,
                 use="weak in every direction: not for parts under load"),
    "crosshatch": dict(label="Cross Hatch", xy="normal-high", z="normal-high", time="normal", material="normal",
                       crossing=False, use="like gyroid with straight lines; weak points at internal corners"),
    "crosszag": dict(label="Cross Zag", xy="normal", z="low", time="normal-low", material="low", crossing=False,
                     use="looks: an even side texture, light; weak between layers"),
    "lockedzag": dict(label="Locked Zag", xy="normal-low", z="normal-low", time="extra-high", material="ultra-high",
                      crossing=False, use="Cross Zag look with a Zig Zag skeleton; slow and heavy"),
    "2dlattice": dict(label="2D Lattice", xy="not rated", z="not rated", time="low", material="low", crossing=False,
                      use="light structures such as RC wings; the lattice angles set crush against side strength"),
    "lightning": dict(label="Lightning", xy="low", z="low", time="extra-low", material="ultra-low", crossing=False,
                      use="only holds up the top surfaces: display pieces, no load"),
    "supportcubic": dict(label="Support Cubic", xy="low", z="low", time="low", material="low", crossing=True,
                         use="only holds up the top surfaces: display pieces, no load"),
    "concentric": dict(label="Concentric", xy="low", z="low", time="normal-high", material="normal", crossing=False,
                       use="flexible parts (TPU), translucent parts; little reinforcement"),
    "hilbertcurve": dict(label="Hilbert Curve", xy="low", z="low", time="normal-high", material="normal",
                         crossing=False, use="looks (visible through translucent filament)"),
    "archimedeanchords": dict(label="Archimedean Chords", xy="low", z="low", time="normal", material="normal",
                              crossing=False, use="looks; some flexibility with TPU"),
    "octagramspiral": dict(label="Octagram Spiral", xy="low", z="low", time="normal", material="normal",
                           crossing=False, use="looks; some flexibility with TPU"),
}
# How useful each pattern is. "recommended": the ones to choose from. "niche": right for one job only (its "use").
# "avoid": another pattern does the same job better (faster, lighter or stronger), so the export notes it whatever the
# part's walls and density; the text says what to take instead.
TIERS = ("recommended", "niche", "avoid")
TIER = {
    "gyroid": "recommended", "cubic": "recommended", "grid": "recommended", "adaptivecubic": "recommended",
    "triangles": "recommended", "tri-hexagon": "recommended", "lightning": "recommended",
    "zig-zag": "niche", "zigzag": "niche", "honeycomb": "niche", "concentric": "niche", "crosshatch": "niche",
    "crosszag": "niche", "2dlattice": "niche",
    "line": "avoid", "alignedrectilinear": "avoid", "supportcubic": "avoid", "3dhoneycomb": "avoid",
    "lockedzag": "avoid", "hilbertcurve": "avoid", "archimedeanchords": "avoid", "octagramspiral": "avoid",
}
INSTEAD = {
    "line": "weak in every direction: grid is as fast and much stronger",
    "alignedrectilinear": "very weak along its lines: grid or gyroid",
    "supportcubic": "Lightning holds up the top with less time and material",
    "3dhoneycomb": "very slow and leaves pinholes in tops, for no gain over gyroid",
    "lockedzag": "very slow and heavy for normal-low strength: gyroid for strength, Cross Zag for the side texture",
    "hilbertcurve": "only for looks (through translucent filament), weak and slow: gyroid, or concentric for looks",
    "archimedeanchords": "only for looks, weak: gyroid (or concentric for TPU)",
    "octagramspiral": "only for looks, weak: gyroid (or concentric for TPU)",
}
# Patterns that add next to no strength: the part is held by its walls alone
WEAK = {"lightning", "supportcubic", "line", "concentric", "hilbertcurve", "archimedeanchords", "octagramspiral"}
# Patterns that suit TPU: no crossings in a layer, they flex instead of buckling
FLEXIBLE = {"gyroid", "concentric", "archimedeanchords", "octagramspiral", "3dhoneycomb", "honeycomb", "lightning",
            "crosshatch"}
# From this density on the nozzle runs into the crossings of these patterns (noise, knocked-over infill, failed prints):
# grid (Prusa, OrcaSlicer) and the triple crossings of triangles. Cubic crosses too, but no source reports trouble with it
COLLIDING = {"grid", "triangles"}
CROSSING_LIMIT = 40.0
# Above this density strength grows slowly: walls add more per gram
HIGH_DENSITY = 60.0
# A part counts as set up for strength with this many walls, this density, or a Strength process
STRONG_WALLS = 4
STRONG_DENSITY = 25.0


def _num(v):
    v = v[0] if isinstance(v, list) and v else v
    try:
        return float(str(v).strip().rstrip("%"))
    except (TypeError, ValueError):
        return None


def _text(v):
    v = v[0] if isinstance(v, list) and v else v
    return str(v or "").strip()


def label(pattern):
    p = PATTERNS.get(pattern)
    return p["label"] if p else pattern


def guide():
    """The table of patterns as text, for `soma bambu-settings sparse_infill_pattern`."""
    lines = ["  Patterns (value: label; strength X-Y / Z; print time; material; use). Details: docs/infill-patterns.md"]
    for tier in TIERS:
        lines.append(f"  {tier.capitalize()}:")
        for k, p in PATTERNS.items():
            if TIER[k] == tier:
                use = f"avoid: {INSTEAD[k]}" if tier == "avoid" else p["use"]
                lines.append(f"    {k}: {p['label']}; {p['xy']} / {p['z']}; time {p['time']}; material {p['material']}; "
                             f"{use}" + ("; lines cross in each layer" if p["crossing"] else ""))
    lines.append("  Density: 10-20 % normal parts (the presets have 15 %), 20-40 % with more walls for load, 40-60 % "
                 "gyroid or cubic for compression and impact, little gain above 60 %: add wall_loops first. "
                 "TPU: gyroid, 5-20 % soft, more for stiffer.")
    return "\n".join(lines)


def _is_tpu(filament):
    return bool(re.search(r"\b(TPU|TPE)\b", str(filament or "").upper()))


def problems(pattern, density, walls, filament=None, process=None):
    """What does not fit in one part's infill: a list of (key, text). pattern: Bambu Studio's value; density in %;
    walls: wall loops; filament: its name or type; process: the process preset's name."""
    out = []
    pattern = _text(pattern)
    d = _num(density)
    w = _num(walls)
    if pattern not in PATTERNS:
        return out
    lab = label(pattern)
    tpu = _is_tpu(filament)
    strong = [why for ok, why in ((w is not None and w >= STRONG_WALLS, f"{w:g} walls" if w is not None else ""),
                                   (d is not None and d >= STRONG_DENSITY, f"{d:g} % infill" if d is not None else ""),
                                   ("strength" in str(process or "").lower(), "the Strength process")) if ok]
    if TIER[pattern] == "avoid":
        out.append(("avoid", f"{lab} is a pattern to avoid ({INSTEAD[pattern]}; sparse_infill_pattern)"))
    elif pattern in WEAK and strong and not tpu:
        out.append(("weak", f"{lab} infill adds next to no strength ({PATTERNS[pattern]['use']}), but "
                            f"{' and '.join(strong)} say the part should be strong: use gyroid or cubic "
                            "(sparse_infill_pattern)"))
    if pattern in COLLIDING and d is not None and d >= CROSSING_LIMIT and not tpu:
        out.append(("crossing", f"{lab} lines cross within each layer, and at {d:g} % the nozzle runs into the "
                                "crossings (noise, knocked-loose infill, failed prints): gyroid has none, cubic "
                                "is the faster choice"))
    if d is not None and HIGH_DENSITY < d < 100:
        out.append(("dense", f"{d:g} % infill: strength grows slowly above about 50 %, while time and weight grow with "
                             "the density. More wall_loops add more strength per gram; small parts can be solid "
                             "(100 %)"))
    if tpu:
        if pattern not in FLEXIBLE:
            out.append(("tpu", f"TPU with {lab} infill: TPU parts usually take gyroid (no crossings, flexes evenly) "
                               "or concentric; the density sets how soft the part is (5-20 % soft, more for stiffer)"))
        elif d is not None and d > 40:
            out.append(("tpu-dense", f"TPU with {d:g} % infill is stiff; 5-20 % keeps it soft, if that is wanted"))
    return out


def check(parts):
    """Notes for the Bambu export: parts is a list of (name, settings) with the effective settings of each part
    (sparse_infill_pattern, sparse_infill_density, wall_loops, filament, process). Parts with the same problem share
    one note."""
    seen = {}
    for name, s in parts:
        for key, text in problems(s.get("sparse_infill_pattern"), s.get("sparse_infill_density"),
                                  s.get("wall_loops"), s.get("filament"), s.get("process")):
            seen.setdefault((key, text), []).append(name)
    notes = []
    total = len(parts)
    for (key, text), names in seen.items():
        who = ("all parts" if total > 1 and len(names) == total else
               ", ".join(names[:4]) + (f" and {len(names) - 4} more" if len(names) > 4 else ""))
        notes.append(f"note: infill of {who}: {text}")
    return notes
