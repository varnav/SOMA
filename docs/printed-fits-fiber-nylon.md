# Printed parts that rub on each other: PAHT-CF and other fiber-filled nylon

Threads, pins in bores, hinges and slides printed in PAHT-CF that run on parts printed in PAHT-CF go stiff, squeak,
shed black dust and can seize after a few turns. This document collects what is known about it, what it means for a
model, and what SOMA does about it (`soma.fit_clearance` and the check in the Bambu export).

## What is known

**The material.** Bambu PAHT-CF is "PA 12 and other long-chain PA, carbon fiber" (Bambu's technical data sheet,
V3.0). It takes up 0.88 % water when saturated at 25 °C and 55 % RH, and is "resistant to most kinds of oil and
grease". Bambu recommends the 0.6 mm nozzle (0.4 and 0.8 also work). The data sheet suggests annealing at 80 to 130 °C
for 6 to 12 hours, and warns that "some prints may deform and warp after annealing".

**The same polymer on itself rubs worst.** Plastic gear design has known this for a long time. Acetal paired with
nylon 6/6 or PBT has a much lower coefficient of friction than any of these materials running against itself
(Celanese, cited in Machine Design). The advice there is to pick the pair from thrust-washer wear data for
plastic-on-plastic pairs, then test the real parts. Nylon on nylon also sticks: nylon threads gall and seize, worse
when dirty or unlubricated (Albany County Fasteners).

**Carbon fiber helps against steel, not against itself.** Short carbon fibers lower friction and wear of polyamide
sliding on steel. One laser-sintered PA12 study found about 25 % less friction and 15 to 40 % more wear resistance with
carbon fiber, and its worn faces showed both adhesive and abrasive wear, where plain PA12 showed mainly adhesive wear.
Studies of fiber-reinforced PA66 found the same against steel. On a printed part the fiber ends sit in the surface.
When two such faces slide on each other, the fibers of each face abrade the other, and the dust (fiber pieces and
nylon) stays in the gap as a third body. No study was found that measures fiber-filled nylon against itself directly.
The rules below therefore follow from the mechanisms and from practice, not from one test. A review of CFRP under
boundary lubrication notes that the friction of polymers sliding on themselves rises or falls with load, speed,
roughness, humidity and lubrication, so tests disagree.

**Printed threads are tight to begin with.** The extruded line is wider than the nozzle, and the squish closes small
gaps, so threads modeled to the nominal size seize. Even generous threads need breaking in, because the seam leaves a
ridge on the flanks. Sources agree on coarse pitches (pitch 1 mm and up, better 2 mm), on trapezoid profiles rather
than sharp 60° crests, and on M5 to M6 as the smallest printed thread with a 0.4 mm nozzle. Typical clearances are
0.1 to 0.4 mm per side, depending on printer, nozzle and material. One vendor advises against tapped or printed
structural threads in PA12-CF that are assembled more than twice, and recommends brass heat-set inserts: the carbon
grit speeds up galling.

**Moisture.** Nylon swells as it takes up water, and tight plastic gears jam when it does (Machine Design). PA12 takes
up far less water than PA6. PAHT-CF, with 0.88 %, is one of the drier nylons. PA6-based grades (PA6-CF, PA6-GF) swell
more after printing.

**Lubricants.** Silicone grease is rated compatible with polyamide in the compatibility charts of Super Lube and
WEICON. PTFE is chemically inert and works with most plastics. Greases made for plastics carry PTFE in a PAO or
silicone base. Avoid solvent-based sprays, and metallic anti-seize on carbon fiber.

## What this means for a model

1. **Do not let PAHT-CF move against PAHT-CF where you can avoid it.** Make one of the two parts from something else:
   - a printed part in PETG or PLA: the fiber part wears the softer one slowly, which is fine for occasional adjustments;
   - a metal part (heat-set brass insert, steel screw or pin, bronze bushing, ball bearing) for frequent or continuous
     motion.

   Fixed joints (press fits, faces that only rest on each other, parts that are screwed down once) are fine.
2. **If both must be PAHT-CF, give them more room.** See the clearance table below: 0.40 mm radial for a thread and
   0.50 mm per side for a sliding or turning fit with the 0.6 mm nozzle, against 0.20 and 0.30 mm for PLA.
3. **Threads:** coarse pitch (2 mm or more), a trapezoid or rounded profile instead of sharp 60° crests, crests and
   roots flattened, a chamfer at the start of both threads. With the 0.6 mm nozzle, keep printed threads at M10 and
   up (M6 for a 0.4 mm nozzle, scaled to the wider lines). Smaller threads get a heat-set insert or a metal nut.
4. **Lubricate** moving faces with PTFE or silicone grease, after breaking them in: screw the thread in and out a few
   times, blow or wash the dust out, then grease it.
5. **Annealing changes the fit.** Anneal both mating parts together, or neither, and check the fit afterwards.
6. **Moisture:** check the fit after the parts have been in room air for a few days. PA6-based grades need more
   clearance than PAHT-CF.
7. **Test print** the two mating features (a short piece of the thread, a slice of the bore) before the whole part.

## Clearances SOMA uses

`fit_clearance(fit, material, mate=None, nozzle=0.4)` in `soma` (`python/soma/printfit.py`) returns the clearance per
side in mm. For a thread the clearance is radial: the outer thread's diameters are twice this smaller than the inner
thread's. A 60° thread with radial clearance c has about c/2 between its flanks.

| Filament | Sliding or turning | Thread (radial) | On itself |
|---|---|---|---|
| PLA | 0.30 | 0.20 | |
| PETG | 0.40 | 0.25 | |
| ABS, ASA, PC | 0.30 | 0.20 | |
| TPU | 0.40 | 0.30 | |
| Nylon (PA, unfilled) | 0.35 | 0.25 | "fair": +0.05 |
| Fiber-filled (PLA-CF, PETG-CF, PET-CF, ...) | 0.35 | 0.25 | "fair": +0.05 |
| Fiber-filled nylon (PAHT-CF, PA6-CF, PA6-GF, PPA-CF) | 0.35 | 0.25 | "poor": +0.10 |

On top of these:

- +0.05 for PA6 or PA66 based nylon, which swells more;
- +0.25 per mm of nozzle above 0.4 (+0.05 with the 0.6 mm nozzle);
- a "loose" fit adds 0.10;
- a "press" fit is 0.05.

The PLA and PETG values are those of the 3D printing skill. The others are starting points derived from the sources
above, not measurements. Print a test of the mating features when the fit matters.

## What SOMA does

- `fit_clearance` gives the agent, and the model, the clearance for the pair of filaments, so it can be a constant at
  the top of `model.py` that follows the material.
- `soma export --all --format 3mf --bambu --plate` knows each part's filament from `print-settings.json`. For pairs
  that wear on each other ("poor" or "fair" above), it measures the gap between their faces in the assembled model:
  a ray along each face's normal to the other part, on a 0.02 mm mesh, the same method as `soma analyze clearance`.
  Parts that come within 1 mm of each other over at least 5 mm² get a note with the gap, the clearance the pair
  needs, and the advice above. It is a warning when the faces overlap (both modeled to the nominal size) or when the
  smallest gap is below what even a thread needs between its flanks.
- The 3D printing skill tells the agent the rules above.

Limits: the check cannot tell a moving fit from a fixed one, so it states both cases. It only compares parts exported
together in one Bambu project. It does not look inside a single part (print-in-place hinges). It knows the filament
only from `print-settings.json`.

## Sources

- Bambu Lab, [PAHT-CF technical data sheet V3.0](https://uwaterloo.ca/rapid-prototyping-centre/sites/default/files/uploads/documents/bambu_paht-cf_technical_data_sheet_v2.pdf)
- Machine Design, [Considerations when using plastic gears](https://www.machinedesign.com/materials/plastics-and-composites/article/21832109/considerations-when-using-plastic-gears)
  and [Getting more life from plastic gears](https://www.machinedesign.com/technologies/getting-more-life-plastic-gears)
- [Effect of reinforcement with short carbon fibers on the friction and wear resistance of additively manufactured PA12](https://www.ncbi.nlm.nih.gov/pmc/articles/PMC10421030/)
- [The effect of fibre reinforcement on the friction and wear of polyamide 66 under dry rolling-sliding contact](https://www.sciencedirect.com/science/article/abs/pii/S0301679X99000171)
- [Experimental investigation of the tribological behaviors of carbon fiber reinforced polymer composites under boundary lubrication](https://pmc.ncbi.nlm.nih.gov/articles/PMC9505286/)
- [Carbon fiber vs. glass fiber reinforced PA12 under protic ionic liquid lubrication (FFF)](https://www.mdpi.com/2073-4360/18/18/2239)
- Albany County Fasteners, [Thread galling](https://www.albanycountyfasteners.com/Thread-Galling-and-Fastener-Seizing-s/1248.htm)
- [Guide to designing and 3D printing threads](https://blog.snapmaker.com/blog/3d-printing-threads/);
  [Modified metric threads for 3D printing](https://forums.autodesk.com/t5/fusion-design-validate-document/modified-metric-threads-for-3d-printing/m-p/13022271);
  [3D printing threads and screws](https://all3dp.com/2/3d-printing-threads-and-screws-all-you-need-to-know/)
- [Threaded holes in printed parts: heat-set inserts vs. tapped vs. printed threads](https://3dprintingroom.com/3d-printing-blog/threaded-holes-in-printed-parts-heat-set-inserts-vs-tapped-vs-printed-threads-decision-table/);
  [Carbon fiber 3D printing](https://anebonmetal.com/carbon-fiber-3d-printing-how-to-3d-print-strong-parts-2/)
- Lubricant compatibility: [Super Lube chart](https://www.super-lube.com/Content/Images/uploaded/documents/Compatability%20Charts/Super%20Lube%20Compatability%20Chart%20for%20both%20Polymers%20and%20Elastomers.pdf),
  [WEICON](https://media.weicon.de/fmds/471284/dld:inline),
  [Machine Design, Lubricating plastic gears and bearings](https://machinedesign.com/materials/article/21831576/lubricating-plastic-gears-and-bearings)
- [Polyamide moisture absorption (UL Prospector)](https://ulprospector.ul.com/1390/polyamide-moisture-absorption/)
