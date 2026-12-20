---
title: 3D printing (FDM)
name: 3D printing (FDM)
summary: Printable wall thicknesses, overhangs up to {{overhang}}°, clearance for fits, orientation on the print bed, threads with heat-set inserts.
order: 10
category: Manufacturing
default: on-demand
when: the parts will be 3D printed on a filament printer (FDM)
topics: Printer and material; Walls and small features; Overhangs and bridges; Orientation and build volume; Clearances and fits; Parts that move on each other; Screws and threads; Checks and export
var material: PLA | | Material | PLA, PETG, ABS, ASA, TPU
var nozzle: 0.4 | mm | Nozzle | 0.1..1.2
var layer: 0.2 | mm | Layer height | 0.04..0.8
var bed_x: 220 | mm | Build volume X | 30..2000
var bed_y: 220 | mm | Build volume Y | 30..2000
var bed_z: 250 | mm | Build volume Z | 30..2000
var overhang: 45 | ° | Max. overhang angle | 10..85
var bridge: 10 | mm | Max. bridge without support | 0..200
var min_wall: 1.2 | mm | Minimum wall | 0.2..20
var clearance: 0.3 | mm | Clearance per side (sliding fit) | 0..3
---
# Skill: 3D printing (FDM)

The parts are printed on a filament printer (FDM). Settings from the app, they apply unless the user says otherwise
in the chat or in `NOTES.md`:

| Setting | Value |
|---|---|
| Material | {{material}} |
| Nozzle | {{nozzle}} mm |
| Layer height | {{layer}} mm |
| Build volume | {{bed_x}} × {{bed_y}} × {{bed_z}} mm |
| Max. overhang without support | {{overhang}}° from vertical |
| Max. bridge without support | {{bridge}} mm |
| Minimum wall | {{min_wall}} mm |
| Clearance per side for sliding fits | {{clearance}} mm |

Constants at the top of `model.py` (or in `parts/params.py`): `NOZZLE = {{nozzle}}`, `CLEARANCE = {{clearance}}`, `MAX_OVERHANG = {{overhang}}`,
`BED = ({{bed_x}}, {{bed_y}}, {{bed_z}})`.

## Walls and small features

- Walls at least {{min_wall}} mm, more where the part carries load or holds screws. Prefer multiples of the nozzle width.
- No feature thinner than two nozzle widths, no gap narrower than 0.5 mm, no pin thinner than 2 mm.
- Text: at least three layers high or deep, letters at least 5 mm tall.

## Overhangs and bridges

- Overhangs up to {{overhang}}° from vertical (0° is a vertical wall, 90° a flat ceiling) print without support. Avoid
  shapes that need support, or say where they do.
- Bridges (flat ceilings between two walls) up to {{bridge}} mm are fine.
- Horizontal holes: pointed (teardrop) or flat top instead of round when the top would overhang too much.
- Edges on the bed: chamfer 0.5 to 1 mm, no fillet. A fillet there is an overhang, the chamfer also hides the
  squashed first layer.

## Orientation and size

- Largest flat face on the bed. Say which orientation you assume.
- Model every part in its assembled pose and give it its print orientation separately:
  `add_part("Left side", side, print_rotate=(0, -90, 0))` (degrees about X, then Y, then Z). The viewer and STEP keep
  the assembly, exports for printing (STL, 3MF, AMF, the Bambu project) lay the part down that way. Do not build a
  "print layout" parameter or a second arrangement of the parts for printing. Parts of a component print as the
  component's own model says. The export warns when a part does not lie on its largest flat face and names the
  `print_rotate` that puts it there: take it, or say why the part prints another way.
- Layers are the weak direction (about half the strength). Loads run along the layers, snap hooks and clips lie flat.
- Parts larger than the build volume: split them (alignment pins or a lap joint), each piece its own `add_part`.
- One `add_part` per printed body.

## Material

PLA: stiff, soft above about 55 °C. PETG: tougher, add 0.1 mm to sliding clearances. ABS and ASA: shrink and warp,
round the corners of large flat parts. TPU: flexible, thicker walls, no press fits.

## Fits and clearances

- Sliding or turning: {{clearance}} mm per side. Loose: add 0.1 mm. Press fit: 0.1 mm or less, suggest a test print.
- Printed holes come out 0.1 to 0.2 mm small: model screw holes 0.2 mm larger than the nominal clearance hole.
- Mating faces never touch with zero gap.
- The clearance depends on the filaments of both parts: `from soma import fit_clearance`, then
  `fit_clearance("sliding", "PETG")`, `fit_clearance("thread", "PAHT-CF", mate="PAHT-CF", nozzle=0.6)` (mm per side;
  fits "press", "sliding", "loose", "thread"). Use it for the clearance constants when the filament is not PLA.

## Parts that move on each other

Threads, pins in bores, hinges and slides wear where they run, and some filaments wear badly on themselves:

- **Fiber-filled nylon on itself** (PAHT-CF, PA6-CF, PA6-GF, PPA-CF on the same): binds, squeaks and seizes. Nylon
  sticks to nylon, the fiber ends in both faces abrade each other, and the black dust stays in the gap. Avoid it on
  faces that move: make one of the two parts in PETG or PLA (the fiber part wears it slowly, fine for occasional
  use), or use metal (heat-set insert, steel screw or pin, bronze bushing, bearing) for frequent motion. If both
  must be the same: `fit_clearance` (0.40 mm radial for a thread, 0.50 mm per side for sliding with the 0.6 mm
  nozzle), threads M10 and up with pitch 2 mm or more and a trapezoid or flattened profile, chamfered thread starts.
- Other fiber-filled filaments on each other, and unfilled nylon on nylon: a little more clearance (`fit_clearance`).
- Fixed joints (press fits, faces that only rest on each other, parts screwed down once) are fine in any pairing.

Tell the user, for such a pair: break the fit in (in and out a few times), blow the dust out, then grease it (PTFE or
silicone grease); anneal both mating parts together or neither, and check the fit afterwards (annealing changes size);
print a short test piece of the mating features first when the fit matters. Background and sources:
docs/printed-fits-fiber-nylon.md in the SOMA repository.

## Screws and threads

- No printed metric threads below M6 (M10 with the 0.6 mm nozzle): heat-set inserts or self-tapping screws.
- Two printed threads: the outer one 2 × `fit_clearance("thread", ...)` smaller in diameter than the inner one, coarse
  pitch, chamfered starts. See "Parts that move on each other" for the filament pairing.
- Heat-set inserts (short ones), hole Ø: M2 3.2, M2.5 3.6, M3 4.0, M4 5.6, M5 6.4 mm, depth insert length + 1 mm.
  Makers differ: note your assumption in `NOTES.md`.
- Self-tapping screws for plastic (about 3 mm): hole Ø 2.5 mm.
- Screw bosses: outer Ø at least 2.5 × the hole, joined to a wall or ribs.

## Checks before you finish

Rotate a copy of each part into print orientation (bed at Z = 0), then:

```python
import math
bb = part.val().BoundingBox()
assert bb.xlen <= BED[0] and bb.ylen <= BED[1] and bb.zlen <= BED[2]

def overhang_faces(part):
    """Flat faces pointing down more than MAX_OVERHANG, not on the bed: bridges or support."""
    s = part.val()
    zmin, lim = s.BoundingBox().zmin, -math.sin(math.radians(MAX_OVERHANG))
    return [f for f in s.Faces() if f.geomType() == "PLANE" and f.normalAt().z < lim and f.Center().z > zmin + 0.01]
```

Curved faces (holes, fillets underneath) are not covered here. `soma analyze overhang --threshold {{overhang}}` and
`soma analyze thickness --threshold {{min_wall}}` check every spot, curved faces too (skill for analysis). Export the
printable parts as STL or 3MF. For a Bambu Lab printer put them all into one 3MF file (see below), otherwise one file
per part: `soma export "Lid" --format 3mf`. References are not printed.

## Bambu Lab printers: a ready-to-slice project

The model is only half of the job: the print settings decide whether it comes out well. Before you start the
design, run `soma bambu-settings --where`. If Bambu Studio is installed (or the user says they print on a Bambu Lab
printer), plan the print settings together with the model, as part of the task:

1. While designing, note what the part needs: strength (walls, infill), look (layer height, seam), overhangs (support,
   orientation), material (filament), bed adhesion (brim).
2. When the model is final, write `print-settings.json` with those choices and export with
   `soma export --all --format 3mf --bambu --plate`: **one 3MF file with everything on one plate** (on several plates
   when the parts do not fit one), not one file per part, so the user opens one file and prints. Use the printer from `--where` (not its selected filament:
   that is only what the user printed last) unless the user said otherwise. The filament is Bambu PLA Basic, the
   default when `filament` is left out. Take another one only when the part needs it: PETG or ASA for heat,
   outdoor use or toughness, TPU for flexible parts, or what the user asks for.
3. Tell the user in the answer what you chose and why, in a short list, and that the 3MF opens in Bambu Studio with
   these settings. Do not make them click through the settings.

If Bambu Studio is not installed and the user has not named a printer, skip this and export STL or 3MF as before.

Write the print settings you recommend into `print-settings.json` in the project, then run
`soma export --all --format 3mf --bambu --plate`. The 3MF opens in Bambu Studio with those settings applied, all
parts on one plate (or as many plates as they need), so the user does not click through them. Put the same values in `NOTES.md`.

A good start for a functional part in PLA (the 0.20mm Standard preset, 15 % infill, plus three walls and gyroid);
change only what the part needs:

```json
{
  "printer": "Bambu Lab P2S 0.4 nozzle",
  "filament": "Bambu PLA Basic",
  "settings": {"wall_loops": 3, "sparse_infill_pattern": "gyroid"},
  "objects": {"Lid": {"brim_type": "outer_only", "brim_width": 5},
              "Hook": {"enable_support": 1}},
  "rotate": [0, 0, 0],
  "bed_type": "Textured PEI Plate"
}
```

Infill (`sparse_infill_pattern`, `sparse_infill_density`): walls before infill, the outer shell carries most of the
load. Choose the pattern and density for what the part does:

| The part is ... | Pattern | Density |
|---|---|---|
| On display, no load | `lightning` (only holds up the top), or `adaptivecubic` | 5-10 % |
| A normal functional part | `gyroid` (with 3 walls, the default above), or `grid` (the presets', faster) | 15 % |
| Under load (brackets, hooks, mounts) | `gyroid` or `cubic`, and more `wall_loops` first (Bambu's Strength preset: 6 walls, 25 %) | 20-40 % |
| Pressed or hit (feet, clamps, handles) | `gyroid` or `cubic`, not `grid` (its crossings) | 40-60 % |
| Loaded only in the layer plane (flat plates) | `triangles` or `grid` | 15-30 % |
| Large and bulky | `adaptivecubic` (dense near the surface, sparse inside) | 10-15 % |
| TPU | `gyroid` (or `concentric`); the density sets the softness | 5-20 % soft, more for stiffer |

- Above about 60 % strength hardly grows: add walls instead. Small parts come out solid by themselves.
- Screw holes and heat-set inserts get their strength from walls (they follow the hole), not from infill.
- Do not use Line, Aligned Rectilinear, Support Cubic (Lightning does it better), 3D Honeycomb, Locked Zag, Hilbert
  Curve, Archimedean Chords or Octagram Spiral: another pattern does their job better. Honeycomb (twice the print
  time), Concentric, Cross Zag and 2D Lattice only for their one job. Lightning and Concentric add no strength.
- `soma bambu-settings sparse_infill_pattern` lists every pattern with its strength, time and use. The export writes a
  `note: infill of ...` when a part's pattern or density does not fit it: a pattern to avoid, a weak pattern on a part set up for strength,
  grid or triangles at 40 % and more (the nozzle hits the crossings), more than 60 %, a stiff pattern for TPU. Change
  the setting, or tell the user why it is meant that way.

- `printer`, `filament`, `process` are optional Bambu Studio preset names; short names are looked up for the
  printer (`"PETG HF"`, `"High Quality"`). Without `printer` the one selected in Bambu Studio is used, without
  `filament` Bambu PLA Basic, without `process` the Standard preset for the layer height (without one, half the
  nozzle: 0.20 mm on 0.4, 0.30 mm on 0.6).
- `nozzle` (0.2, 0.4, 0.6, 0.8) is optional. Without it the export keeps the printer's nozzle, except where the
  filament needs another: fiber-filled engineering filaments (PAHT-CF, PA6-CF, PA6-GF, PPA-CF, PPA-GF, PPS-CF,
  PET-CF) get the 0.6 mm nozzle, as Bambu recommends, and a filament without a preset for the nozzle gets the next one
  it has (TPU 85A: 0.6 mm). The export then prints a warning: tell the user to fit that nozzle (hardened steel for
  fiber) before printing. Set `nozzle` only when the user says which nozzle they have.
- `settings` uses Bambu Studio's own names (see "Choosing the settings" below for which ones to use and when).
  Numbers, `"25%"` and 0/1 are all fine. Do not guess names or values:
  `soma bambu-settings infill pattern` (or a name, `soma bambu-settings sparse_infill_pattern`) lists the matching
  settings with their meaning, allowed values, range and default. The export warns about unknown names and values
  that are out of range or not one of the choices.
- `objects` overrides settings for one part (key = part name); `rotate` turns every part (after its own
  `print_rotate`) before it goes on the bed. Orient parts with `print_rotate` in `model.py`, it also applies to STL.
- Several filaments (colours from the AMS, or a second material): `"filament": ["PLA Basic", "PLA Matte"]` lists
  filament 1, 2, ..., `"filament_color": ["#FFFFFF", "#000000"]` their colours (without it Bambu Studio's colours), and
  a part prints with filament n by `"filament": n` under `objects` (default 1). Every filament needs a preset for the
  printer and nozzle, filament 1 chooses the nozzle. A part has one filament, so a second colour must be a part of its
  own in `model.py` (lettering, an inlay, a stripe as separate bodies). Each change of filament costs time and purged
  filament on every layer where both print: only do this when the user wants it. A setting Bambu Studio keeps per
  filament (temperatures) applies to all of them, or give one value per filament (`"nozzle_temperature": [220, 250]`).
  Never add a filament by editing the 3MF: the export writes every per-filament setting, a hand-added filament with one
  list too short crashes Bambu Studio.
- Needs Bambu Studio installed (found automatically; its presets fill in every other setting). Check the warnings
  the command prints. `soma export --all --format 3mf --bambu --plate` puts every part on one plate in one file.
  When they do not fit one plate, it fills as many plates as they need, in the same file, names each plate after its
  parts ("Lid, Hook", or "Lid, Hook +3" when there are many) and lists the names: tell the user how many plates it is
  and what is on each (Bambu Studio's "Slice all" slices every plate). A part larger than the bed gets a plate of its
  own with a warning: Bambu Studio will not slice that plate. Make it fit (a diagonal or upright orientation in the
  model, `print_rotate` turns one part for printing) or tell the user it needs splitting. Export the parts one by one (`--plate` left out,
  or `soma export "Lid" ...`) only when the user wants separate files. Per-part settings go under `objects` in `print-settings.json`, the one file takes them along.

### Choosing the settings

Do not build a profile yourself: Bambu's process presets are tuned for each printer (speeds, accelerations, overhang
handling, support gaps). Choose the preset for the kind of print with `"process"`, then override only what a preset
cannot know about this part, and say why. `soma bambu-settings --where` lists the presets of the printer; short
names work (`"High Quality"`, `"0.12mm High Quality"`, `"Strength"`), the layer height in `settings` picks among them.
Orientation decides strength more than any setting (layers split apart under load across them, see "Orientation and
size"), so settle it first.

| The part is ... | `process` | Overrides |
|---|---|---|
| A normal functional part (the default) | leave out (0.20mm Standard) | `wall_loops` 3, `sparse_infill_pattern` "gyroid" |
| Under load (brackets, hooks, mounts) | `"Strength"` where the printer has one | Without it (P1S, P2S): Bambu's Strength values, `wall_loops` 6, `sparse_infill_density` "25%" |
| On display, looks first | `"0.12mm High Quality"` or `"0.16mm High Quality"` | `ironing_type` "topmost" for a flat top that is seen (flat tops only, it slows the print) |
| A quick test of size or fit | `"0.24mm Standard"` | none |
| Overhangs past the limit | | Change the design or orientation first. Else `enable_support` 1 on that part only (`objects`); the preset's tree supports fit |
| Small footprint, tall, or warps | | `brim_type` "outer_only", `brim_width` 5 on that part; "brim_ears" for the corners of large flat parts |

- **Supports:** leave `support_threshold_angle` to the preset. It counts from the horizontal, not from the vertical
  like the overhang limit above (overhang 45° from vertical = threshold 45). `support_on_build_plate_only` 1 keeps
  supports off the part itself where they would be hard to remove.
- **Fits:** model clearances in the CAD (see "Fits and clearances"), not with `xy_hole_compensation` or
  `xy_contour_compensation`: those depend on the user's calibration. Bambu's `elefant_foot_compensation` is already on;
  the chamfer on bed edges still helps.
- **Temperatures, fans, speeds, flow:** do not set them. The filament preset carries Bambu's tuned values for this
  printer and nozzle; choose the right filament instead. Only change them when the user asks.

Filament (a short name is enough, `"filament": "PETG HF"`):

| Filament | When | Notes |
|---|---|---|
| Bambu PLA Basic | Default: stiff, accurate, easy | Soft above about 55 °C: not in a car, near heat or outdoors |
| Bambu PLA Matte | Looks: hides layer lines | Slightly weaker than PLA Basic |
| Bambu PETG HF | Tougher, warm places (to about 70 °C), moisture, light outdoor use | Sticks hard to textured PEI (glue stick as release helps), never the Cool Plate |
| Bambu ASA | Outdoor, UV, heat to about 95 °C | Needs an enclosed printer (P1S, P2S, X1, H2D, not the A1). Warps: brim, rounded corners |
| Bambu TPU for AMS | Flexible parts (grips, bumpers, seals) | Works from the AMS. Other TPU must run from the external spool: tell the user |
| Carbon or glass fiber (PLA-CF, PETG-CF, PA-CF ...) | Stiff, light, matte | Needs a hardened steel nozzle: ask the user before you choose one. PA, PPA and PET with fiber print with the 0.6 mm nozzle (the export picks it). Fiber nylon on itself binds where parts move: see "Parts that move on each other" |

Plate: `bed_type` "Textured PEI Plate" (the default) works with all of these. The export warns when the filament is not
made for the chosen plate and names the plates that work.

Clumping detection: with a high-temperature filament (ABS, ASA, PC, PA, PET-CF, PPS and their fiber variants) on a
printer that probes for it (P2S, H2D, H2S, H2C), the export turns on `enable_wrapping_detection` and the prime tower it
needs, as Bambu Studio recommends: the printer probes the nozzle every few layers for filament buildup and stops before
the clump damages the print. The export prints a `note:` line; tell the user, the prime tower costs some filament and
time. Leave it on. Set `"enable_wrapping_detection": 0` under `settings` only when the user asks. It is not possible
with `print_sequence` "by object" or spiral vase mode; the export then leaves it off and says so.

Parts that rub: when two parts in the file print in filaments that wear on each other (PAHT-CF on PAHT-CF above all)
and come within 1 mm of each other in the model, the export names them with the smallest gap and what the pair needs.
A `note:` when the gap is fine for a thread, a warning when the faces overlap or the gap is too small even for one.
Fix the clearance or the pairing (see "Parts that move on each other"), or tell the user why the faces do not move.
