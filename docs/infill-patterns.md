# Infill: patterns, densities, and when to use which

What the infill patterns of Bambu Studio are good for, which density fits which part, and what SOMA does with it:
the export checks each part's infill, `soma bambu-settings sparse_infill_pattern` shows the table, and the 3D printing
skill tells the agent how to choose. The table and the checks are in `python/soma/infill.py`.

## What decides strength

- **Walls first.** A part's strength comes mostly from its walls, not its infill. Prusa's knowledge base says strength
  is "mostly defined by its perimeters". OrcaSlicer lists wall loops as improving layer adhesion, strength and
  rigidity. Snapmaker's guide calls more walls "a much better way to add strength" than more infill. Add walls before
  infill.
- **Orientation** decides more than either: layers are the weak direction.
- **Density** raises strength, weight and print time, but not linearly, and patterns interpret density differently
  (OrcaSlicer). Above about 50 % the gain is small: guides reserve such densities for unusual compression or
  stiffness needs.
- **No pattern is strongest at everything.** In tension, grid had the highest strength of the patterns tested (PLA,
  21.9 MPa against 18.4 MPa for honeycomb), and honeycomb the highest stiffness. In bending, honeycomb was stronger at
  50 to 60 % and gyroid caught up above 60 %; grid deflected up to 3.9 times as far as hexagonal at the same material
  volume. In compression, grid and triangles were stiffer and stronger but less ductile, and honeycomb absorbed the
  most energy. So: a 3D pattern (gyroid, cubic) when the load comes from several directions, a 2D one (grid,
  triangles, honeycomb) when it is known to lie in the layer plane.

## The patterns

Ratings for strength (X-Y / Z), print time and material use are from OrcaSlicer's test of its patterns (a 100 mm
cube, a Benchy and a bunny at 5, 15, 30 and 50 %). OrcaSlicer shares the pattern code with Bambu Studio. The notes are
from Prusa's description of the patterns, Bambu's release notes and the other sources below. "Crossing": the lines of
one layer cross each other, so the nozzle runs over material it has just laid down.

| Pattern (value) | Strength X-Y / Z | Time | Material | Crossing | Use |
|---|---|---|---|---|---|
| Grid (`grid`) | high / high | normal-low | normal | yes | General parts, fast. Below 40 %: at higher densities the nozzle hits the crossings ("may even lead to a failed print", Prusa) |
| Gyroid (`gyroid`) | high / high | normal | normal | no | Strength in every direction, a good strength-to-weight ratio, high densities, TPU. Slower to slice |
| Cubic (`cubic`) | high / high | normal-low | normal | yes | Strength in every direction, a little faster than gyroid |
| Adaptive Cubic (`adaptivecubic`) | normal-high | low | low | yes | Large parts: dense near walls and tops, sparse inside, about a quarter less material than rectilinear |
| Triangles (`triangles`) | high / normal | normal-low | normal | yes (triple) | Stiff in the layer plane |
| Tri-hexagon (`tri-hexagon`) | high / normal-high | low | normal | yes | Stiff in the layer plane, fast |
| Honeycomb (`honeycomb`) | high / high | ultra-high | normal-high | no | Stiff in bending, but up to twice the print time and about 25 % more material |
| 3D Honeycomb (`3dhoneycomb`) | normal-high | ultra-high | normal-low | no | Slow; small pinholes in tops |
| Rectilinear (`zig-zag`) | normal-low / low | normal-low | normal | no | Fastest; the pattern Prusa recommends for 100 % infill |
| Zig Zag (`zigzag`) | normal-low / low | normal-low | normal | no | Rectilinear as one continuous line, fewer retractions |
| Aligned Rectilinear (`alignedrectilinear`) | normal-low / normal | normal-low | normal | no | Same direction on every layer: very weak along the lines |
| Line (`line`) | low / low | normal-low | normal | no | Weak: not for load |
| Cross Hatch (`crosshatch`) | normal-high | normal | normal | no | Like gyroid with straight lines; weak points at internal corners |
| Cross Zag (`crosszag`) | normal / low | normal-low | low | no | Looks: an even side texture; light |
| Locked Zag (`lockedzag`) | normal-low | extra-high | ultra-high | no | Bambu's Cross Zag skin around a Zig Zag skeleton, "balances appearance and strength"; slow and heavy |
| 2D Lattice (`2dlattice`) | not rated | | | | Light structures such as RC wings. Small lattice angles stand upright (crush resistance), large ones lie flatter (side-to-side strength) |
| Lightning (`lightning`) | low | extra-low | ultra-low | no | Only holds up the top surfaces: display pieces and prototypes, no load |
| Support Cubic (`supportcubic`) | low | low | low | yes | The same: "doesn't improve any mechanical qualities" (Prusa) |
| Concentric (`concentric`) | low | normal-high | normal | no | Flexible parts (TPU, RC tires), translucent parts |
| Hilbert Curve (`hilbertcurve`) | low | normal-high | normal | no | Looks |
| Archimedean Chords (`archimedeanchords`) | low | normal | normal | no | Looks; some flexibility with TPU |
| Octagram Spiral (`octagramspiral`) | low | normal | normal | no | Looks; some flexibility, top-layer support |

### Which to use, which to avoid

Half of the patterns are worth choosing. The others do one job, or another pattern does their job better:

- **Recommended:** Gyroid, Cubic, Grid, Adaptive Cubic, Triangles, Tri-hexagon, and Lightning for display pieces.
- **Niche**, right for one job: Rectilinear (100 % infill), Zig Zag, Honeycomb (stiff in bending, at twice the time),
  Concentric (TPU, translucent parts), Cross Hatch, Cross Zag (side texture), 2D Lattice (light wings).
- **Avoid:**
  - Line: weak in every direction, where grid is as fast and much stronger.
  - Aligned Rectilinear: very weak along its lines.
  - Support Cubic: Lightning does the same with less time and material.
  - 3D Honeycomb: very slow, pinholes, no gain over gyroid.
  - Locked Zag: extra-high print time and ultra-high material for normal-low strength.
  - Hilbert Curve, Archimedean Chords, Octagram Spiral: looks only.

The export notes every "avoid" pattern, whatever the part's walls and density. `soma bambu-settings
sparse_infill_pattern` lists the patterns in this order.

Hilbert Curve, Archimedean Chords and Octagram Spiral are rated "low" by SOMA from Prusa's description (looks,
flexibility): OrcaSlicer's test does not rate them.

## Density

| Part | Pattern | Density |
|---|---|---|
| Display piece, no load | Lightning, Support Cubic, Adaptive Cubic | 5-10 % |
| Normal functional part | Grid or gyroid (gyroid with 3 walls is the skill's default) | 15 % (the presets'), 10-20 % |
| Under load (brackets, hooks, mounts) | Gyroid or cubic, **more walls first** (Bambu's Strength preset: 6 walls, 25 %) | 20-40 % |
| Compression or impact (feet, hammers, clamps) | Gyroid or cubic, not grid (crossings) | 40-60 % |
| Small parts | | Often solid by themselves: areas below `minimum_sparse_infill_area` (15 mm²) become solid infill |
| TPU, soft | Gyroid or concentric | 5-20 %. More is stiffer: a soft robot used 16 % for a soft leg and 20 % for a stiffer body |

- More than about 60 % gains little: add `wall_loops` instead, or print small parts solid.
- Screw holes and heat-set inserts get their strength from walls: the walls follow the hole, so more wall loops
  thicken the boss. Raising the global infill does not do that.
- 100 % infill: Prusa recommends rectilinear.

## What SOMA does

- **The export checks each part's infill.** `soma export ... --bambu` looks at each part's pattern, density and walls
  (its own settings under `objects` over the project's) and writes a `note:`:
  - for every pattern to avoid (see above);
  - for Lightning or Concentric on a part set up for strength (4 or more walls, 25 % or more, or a Strength process);
  - for grid and triangles at 40 % or more (the collisions the sources report; cubic crosses too, but nobody reports trouble with it);
  - for density above 60 %;
  - for TPU with a pattern other than gyroid, concentric and the other flexible ones, or above 40 %.

  Parts with the same problem share one note.
- `soma bambu-settings sparse_infill_pattern` prints the table above in short form.
- The 3D printing skill has the decision table, so the agent chooses with it.

The thresholds (40 % for crossings, 60 % for density, 4 walls or 25 % as "set up for strength") are SOMA's reading of
the sources, not measured limits.

## Sources

- OrcaSlicer wiki: [infill](https://github.com/SoftFever/OrcaSlicer/wiki/strength_settings_infill),
  [patterns](https://github.com/SoftFever/OrcaSlicer/wiki/strength_settings_patterns),
  [walls](https://github.com/SoftFever/OrcaSlicer/wiki/strength_settings_walls),
  [advanced](https://github.com/SoftFever/OrcaSlicer/wiki/strength_settings_advanced)
- Prusa knowledge base, [Infill patterns](https://help.prusa3d.com/article/infill-patterns_177130)
- Bambu Studio [release 2.1.0](https://github.com/bambulab/BambuStudio/releases/tag/v02.01.00.59) (Locked Zag);
  [Fill pattern introduction](https://wiki.bambulab.com/en/software/bambu-studio/fill-patterns) (2D Lattice angles);
  [2D Lattice pull request](https://github.com/OrcaSlicer/OrcaSlicer/pull/8293)
- Infill strength studies: [strength variations by infill pattern (Polymers)](https://www.mdpi.com/2073-4360/18/13/1619),
  [compressive performance of PLA infill patterns](https://pmc.ncbi.nlm.nih.gov/articles/PMC13467805/),
  [honeycomb, grid and triangular PLA in bending](https://www.ncbi.nlm.nih.gov/pmc/articles/PMC9865300/),
  [infill geometry effects](https://www.ncbi.nlm.nih.gov/pmc/articles/PMC12788003/)
- Walls and density: [Snapmaker infill guide](https://www.snapmaker.com/blog/guide-to-3d-printing-infill/),
  [UltiMaker on infill density](https://ultimaker.com/learn/3d-printing-infill-density-optimizing-strength-and-apeed/),
  [printpal](https://printpal.io/wiki/infill-patterns-and-density),
  [Flashforge](https://www.flashforge.com/blogs/news/what-is-infill-in-3d-printing)
- Bambu Studio guides: [3dbro](https://3dbro.com.au/blogs/news/bambu-studio-infill-guide),
  [The Cold Pull](https://thecoldpull.com/guides/bambu-studio-strength-settings/)
- TPU: [soft legged robot (arXiv)](https://arxiv.org/pdf/2011.06749),
  [TPU infill study (Polymers)](https://www.mdpi.com/2073-4360/17/19/2716),
  [Wevolver](https://www.wevolver.com/article/3d-print-infill-percentage)
