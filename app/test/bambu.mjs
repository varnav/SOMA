// Test for the Bambu Studio project export without the app: `soma export --all --format 3mf --bambu --plate` puts the
// parts on one plate when they fit and on as many plates as they need when they do not. An own reader (not bambu.py)
// checks the 3MF: one <plate> per plate in model_settings.config, every part on exactly one plate, each item inside the
// printable area of its plate (Bambu Studio's grid of plates), a part larger than the bed alone on its plate, several
// plates named after their parts (one plate stays unnamed). With Bambu Studio installed, its command line slices the
// files: one G-code per plate. Also the print orientation, add_part(print_rotate=...): exports for printing (3MF, STL)
// lay the parts flat while STEP keeps the assembled pose, parts of a turned component lie as their own model says, and a
// part that does not lie flat gets a note with the fix. And --out with a file name, the file name of a model not saved
// yet, clumping detection for high-temperature filaments, the nozzle for the filament, several filaments with a filament
// per part, and the note for parts whose filaments bind and wear on each other (PAHT-CF on PAHT-CF) with
// soma.fit_clearance, and the infill check (a pattern or density that does not fit the part) with the pattern table of
// soma bambu-settings. Call: npm run test:bambu.
import { spawnSync } from 'node:child_process';
import fs from 'node:fs';
import os from 'node:os';
import path from 'node:path';
import { checker, cleanup } from './harness.mjs';

const t = checker();
const { check } = t;

const PY = process.env.SOMA_PYTHON || path.join(process.env.LOCALAPPDATA ?? '', 'soma-dev', 'venv', 'Scripts', 'python.exe');
const ENV = { ...process.env, PYTHONUTF8: '1', PYTHONIOENCODING: 'utf-8' };
const run = (args, cwd) => spawnSync(PY, args, { encoding: 'utf8', env: ENV, cwd, windowsHide: true, timeout: 15 * 60 * 1000 });
const work = fs.mkdtempSync(path.join(os.tmpdir(), 'soma-bambu-'));

// A model from its files (model.py and others such as components/), built, then exported as one Bambu project
const modelProject = (name, files) => {
  const dir = path.join(work, name);
  for (const [rel, text] of Object.entries(files)) {
    fs.mkdirSync(path.dirname(path.join(dir, rel)), { recursive: true });
    fs.writeFileSync(path.join(dir, rel), text);
  }
  if (!('print-settings.json' in files)) fs.writeFileSync(path.join(dir, 'print-settings.json'), JSON.stringify({ printer: 'Bambu Lab P2S 0.4 nozzle', filament: 'Bambu PLA Basic' }));
  const b = run(['-m', 'soma', 'build', '--project', dir], dir);
  if (b.status !== 0) throw new Error(`build ${name}: ${b.stderr || b.stdout}`);
  return { dir, ...exportIn(dir, ['--all', '--format', '3mf', '--bambu', '--plate']) };
};
// soma export in a model folder: the file it wrote (absolute), its log and exit code
const exportIn = (dir, args) => {
  const e = run(['-m', 'soma', 'export', ...args, '--project', dir], dir);
  const rel = /^exported: (.+)$/m.exec(e.stdout)?.[1];
  const out = rel ? path.resolve(dir, rel) : '';
  return { out, code: e.status, ok: e.status === 0 && !!out && fs.existsSync(out), log: `${e.stdout}\n${e.stderr}` };
};
const project = (name, parts, more = {}) => modelProject(name, {
  'model.py': 'import cadquery as cq\nfrom soma import add_part\n'
    + parts.map(([n, w, d, h]) => `add_part(${JSON.stringify(n)}, cq.Workplane().box(${w}, ${d}, ${h}))\n`).join(''),
  ...more,
});
// The project settings of a Bambu 3MF (Metadata/project_settings.config)
const projectSettings = (file) => {
  const r = run(['-c', 'import json, sys, zipfile; print(zipfile.ZipFile(sys.argv[1]).read("Metadata/project_settings.config").decode())', file]);
  if (r.status !== 0) throw new Error(r.stderr);
  return JSON.parse(r.stdout);
};
const first = (v) => (Array.isArray(v) ? v[0] : v);

// Reads the 3MF itself: plates with their objects, item places, the printable area. One JSON object on stdout
const READ = String.raw`
import html, json, math, re, sys, zipfile
z = zipfile.ZipFile(sys.argv[1])
model = z.read("3D/3dmodel.model").decode()
ms = z.read("Metadata/model_settings.config").decode()
ps = json.loads(z.read("Metadata/project_settings.config"))
# Without Bambu Studio installed the file may carry no printable area: bambu.py then assumes a 256 mm square
area = [tuple(float(c) for c in p.split("x")) for p in ps.get("printable_area") or ["0x0", "256x0", "256x256", "0x256"]]
x0, x1 = min(p[0] for p in area), max(p[0] for p in area)
y0, y1 = min(p[1] for p in area), max(p[1] for p in area)
# Attribute values come in double quotes, or in single quotes when they contain a double quote (quoteattr)
names = {m.group(1): html.unescape(m.group(3)) for m in re.finditer(r'<object id="(\d+)">\s*<metadata key="name" value=(["\'])(.*?)\2', ms)}
plates = [re.findall(r'key="object_id" value="(\d+)"', p) for p in re.findall(r"<plate>(.*?)</plate>", ms, re.S)]
pnames = [html.unescape(m[1]) for m in re.findall(r'key="plater_name" value=(["\'])(.*?)\1', ms)]
items = {m.group(1): (float(m.group(2)), float(m.group(3)))
         for m in re.finditer(r'<item objectid="(\d+)"[^>]*transform="(?:\S+ ){9}(\S+) (\S+) \S+"', model)}
# Bambu Studio's grid of plates: about sqrt(n) columns, a fifth of the plate between plates, rows towards -Y
n = len(plates); v = math.sqrt(n); cols = round(v) + (1 if v > round(v) else 0)
out = []
for k, objs in enumerate(plates):
    row, col = divmod(k, cols)
    ox, oy = col * (x1 - x0) * 1.2, -row * (y1 - y0) * 1.2
    out.append([{"name": names.get(o), "x": items[o][0] - ox, "y": items[o][1] - oy} for o in objs])
# Height of every object as it lies on the bed (its mesh, z from the lowest to the highest vertex)
heights = {}
for oid, nm in names.items():
    f = f"3D/Objects/object_{int(oid) // 2}.model"
    if f in z.namelist():
        zs = [float(v) for v in re.findall(r' z="([^"]+)"', z.read(f).decode())]
        heights[nm] = round(max(zs) - min(zs), 2)
print(json.dumps({"plates": out, "names": pnames, "heights": heights, "bed": [x0, x1, y0, y1], "items": len(items)}))
`;
const read = (file) => {
  const r = run(['-c', READ, file]);
  if (r.status !== 0) throw new Error(r.stderr);
  return JSON.parse(r.stdout.trim().split('\n').pop());
};
const inside = (info, sizes) => info.plates.every((pl) => pl.every((it) => {
  const [w, d] = sizes[it.name];
  const [x0, x1, y0, y1] = info.bed;
  return it.x - w / 2 >= x0 - 1e-6 && it.x + w / 2 <= x1 + 1e-6 && it.y - d / 2 >= y0 - 1e-6 && it.y + d / 2 <= y1 + 1e-6;
}));
// A plate's name lists its parts in the order of the model, or the first ones and "+N" for the rest
const named = (info) => info.plates.every((pl, k) => {
  const name = info.names[k] ?? '';
  const all = pl.map((it) => it.name).join(', ');
  if (name === all) return all.length <= 40;
  const m = / \+(\d+)$/.exec(name);
  const shown = m ? name.slice(0, m.index).split(', ') : [];
  return !!m && name.length <= 40 && shown.length + Number(m[1]) === pl.length
    && shown.every((n, i) => n === pl[i].name);
});
const studio = run(['-c', 'from soma import bambu; print(bambu.studio_exe() or "")']).stdout.trim();
const slice = (file) => {
  const out = fs.mkdtempSync(path.join(work, 'slice-'));
  spawnSync(studio, ['--slice', '0', '--outputdir', out, file], { windowsHide: true, timeout: 15 * 60 * 1000 });
  const res = fs.existsSync(path.join(out, 'result.json')) ? JSON.parse(fs.readFileSync(path.join(out, 'result.json'), 'utf8')) : {};
  const gcodes = fs.readdirSync(out).filter((f) => /^plate_\d+\.gcode$/.test(f));
  // Grams of each filament on the first plate, from the G-code's header
  const head = gcodes.length ? fs.readFileSync(path.join(out, gcodes.sort()[0]), 'utf8').slice(0, 20000) : '';
  const grams = (/^; total filament weight \[g\] : (.*)$/m.exec(head)?.[1] ?? '').split(',').filter(Boolean).map(Number);
  return { code: res.return_code, error: res.error_string, gcodes: gcodes.length, grams };
};

try {
  // 1) Three small parts: one plate, as before
  const small = [['A', 60, 60, 10], ['B', 40, 40, 10], ['C', 30, 50, 10]];
  const one1 = project('one', small);
  const i1 = one1.ok ? read(one1.out) : null;
  const sizes1 = Object.fromEntries(small.map(([n, w, d]) => [n, [w, d]]));
  check('Parts that fit: one plate with all of them, no note about plates', one1.ok && i1.plates.length === 1 && i1.plates[0].length === 3
    && inside(i1, sizes1) && !/plates/.test(one1.log), one1.log.trim().slice(-300));
  check('One plate stays unnamed', JSON.stringify(i1?.names) === '[""]', JSON.stringify(i1?.names));

  // 2) Three large and six small parts: three plates, each part on exactly one, inside its plate
  const mixed = [...[0, 1, 2].map((i) => [`Big ${i}`, 150, 120, 10]), ...[0, 1, 2, 3, 4, 5].map((i) => [`Small ${i}`, 40, 40, 10])];
  const many = project('many', mixed);
  const i2 = many.ok ? read(many.out) : null;
  const sizes2 = Object.fromEntries(mixed.map(([n, w, d]) => [n, [w, d]]));
  const onPlates = i2 ? i2.plates.flat().map((it) => it.name).sort() : [];
  check('Parts that do not fit one plate: several plates, each part on exactly one, every one inside its plate',
    many.ok && i2.plates.length === 3 && i2.items === 9 && JSON.stringify(onPlates) === JSON.stringify(Object.keys(sizes2).sort())
    && inside(i2, sizes2), JSON.stringify(i2?.plates.map((p) => p.map((it) => it.name))));
  check('The export says the parts are on several plates', /do not fit on one plate: they are on 3 plates/.test(many.log), many.log.trim().slice(-300));
  check('Each of the plates is named after its parts, and the export names them',
    i2?.names.length === 3 && named(i2) && i2.names.every((n, k) => many.log.includes(`plate ${k + 1} "${n}"`)), JSON.stringify(i2?.names));

  // 3) Five plates (two rows of plates in Bambu Studio's grid)
  const five = project('five', [0, 1, 2, 3, 4].map((i) => [`P${i}`, 200, 200, 5]));
  const i3 = five.ok ? read(five.out) : null;
  check('Five parts the size of a plate: five plates, the second row of plates placed right',
    five.ok && i3.plates.length === 5 && i3.plates.every((p) => p.length === 1)
    && inside(i3, Object.fromEntries([0, 1, 2, 3, 4].map((i) => [`P${i}`, [200, 200]]))), JSON.stringify(i3?.plates));
  check('Five plates named after their one part each', JSON.stringify(i3?.names) === JSON.stringify(i3?.plates.map((p) => p[0].name)),
    JSON.stringify(i3?.names));

  // 4) A part larger than the bed: a plate of its own, the others stay printable
  const huge = project('huge', [['Huge', 300, 50, 5], ['Ok 1', 50, 50, 5], ['Ok 2', 50, 50, 5]]);
  const i4 = huge.ok ? read(huge.out) : null;
  const hugePlate = i4?.plates.find((p) => p.some((it) => it.name === 'Huge'));
  check('A part larger than the bed: alone on its plate, with a warning', huge.ok && hugePlate?.length === 1 && i4.plates.length === 2
    && /does not fit the build volume.*plate of its own/.test(huge.log), huge.log.trim().slice(-300));

  // 5) Many parts with long names: the plate name lists the first ones and counts the rest
  const long = project('long', [['Base plate', 200, 200, 5],
    ...[0, 1, 2, 3, 4, 5, 6, 7].map((i) => [`Cable clip "${'ABCDEFGH'[i]}" & spacer`, 30, 30, 5])]);
  const i5 = long.ok ? read(long.out) : null;
  check('Long part names: short plate names, the first parts and "+N" for the others',
    long.ok && i5.names.length >= 2 && named(i5) && i5.names.some((n) => / \+\d+$/.test(n)), JSON.stringify(i5?.names));

  // 6) Print orientation: a shelf with upright sides. Without print_rotate the sides stand on their edge (a note
  // names the fix), with it every part lies flat in the 3MF and the STL, the STEP of the whole model stays assembled
  const SHELF = (rot) => `import cadquery as cq
from soma import add_part
side = cq.Workplane().box(12, 150, 240)
add_part("Left side", side.translate((-106, 0, 120))${rot})
add_part("Right side", side.translate((106, 0, 120))${rot})
for i, z in enumerate((6, 117, 228)):
    add_part(f"Board {i + 1}", cq.Workplane().box(200, 150, 12).translate((0, 0, z)))
`;
  const upright = modelProject('upright', { 'model.py': SHELF('') });
  const i6 = upright.ok ? read(upright.out) : null;
  const sideNote = /'Left side' does not lie flat for printing.*print_rotate=\(0, -90, 0\)/;
  check('Without print_rotate: the sides stand upright, a note names the print_rotate that lays them flat, none for the boards',
    upright.ok && i6.heights['Left side'] === 240 && sideNote.test(upright.log) && !/'Board \d' does not lie flat/.test(upright.log),
    JSON.stringify(i6?.heights) + upright.log.trim().slice(-400));
  const flat = modelProject('flat', { 'model.py': SHELF(', print_rotate=(0, -90, 0)') });
  const i7 = flat.ok ? read(flat.out) : null;
  check('With print_rotate: every part lies flat in the Bambu project, no note',
    flat.ok && Object.values(i7.heights).length === 5 && Object.values(i7.heights).every((h) => h === 12) && !/does not lie flat/.test(flat.log),
    JSON.stringify(i7?.heights) + flat.log.trim().slice(-300));
  const extents = (code, file) => {
    const r = run(['-c', code, file]);
    return r.status === 0 ? JSON.parse(r.stdout.trim().split('\n').pop()) : r.stderr;
  };
  const stl = exportIn(flat.dir, ['Left side', '--format', 'stl']);
  const stlSize = stl.ok ? extents(String.raw`
import json, struct, sys
d = open(sys.argv[1], "rb").read()
n = struct.unpack("<I", d[80:84])[0]
pts = [struct.unpack("<3f", d[84 + i * 50 + 12 + k * 12:84 + i * 50 + 24 + k * 12]) for i in range(n) for k in range(3)]
print(json.dumps([round(max(p[a] for p in pts) - min(p[a] for p in pts), 1) for a in range(3)]))
`, stl.out) : null;
  check('The STL of a side lies flat too', stl.ok && JSON.stringify(stlSize) === '[240,150,12]', JSON.stringify(stlSize) + stl.log.trim().slice(-300));
  const step = exportIn(flat.dir, ['--format', 'step', '--assembly']);
  const stepSize = step.ok ? extents(String.raw`
import json, sys
import cadquery as cq
b = cq.importers.importStep(sys.argv[1]).val().BoundingBox()
print(json.dumps([round(b.xlen), round(b.ylen), round(b.zlen)]))
`, step.out) : null;
  check('The STEP of the model keeps the assembled pose (sides upright)', step.ok && JSON.stringify(stepSize) === '[224,150,240]',
    JSON.stringify(stepSize) + step.log.trim().slice(-300));

  // 7) A component turned in the model: its parts lie as its own model says (its print_rotate, or its own pose), a
  // note for one of them names the fix in the component's terms. print_rotate on the instance overrides it
  const comp = modelProject('comp', {
    'components/Panel/model.py': `import cadquery as cq
from soma import add_part
add_part("Panel", cq.Workplane().box(12, 150, 240).translate((0, 0, 120)), print_rotate=(0, -90, 0))
add_part("Foot", cq.Workplane().box(40, 40, 10))
add_part("Post", cq.Workplane().box(10, 20, 100).translate((50, 0, 50)))
`,
    'model.py': `import cadquery as cq
from soma import add_part, component
a = component("Panel")
a.loc = cq.Location((100, 0, 0), (1, 1, 0), 63)
add_part("Unit", a)
b = component("Panel")
add_part("Override", b, print_rotate=(90, 0, 0))
`,
  });
  const i8 = comp.ok ? read(comp.out) : null;
  check('Parts of a turned component lie as in its own model, its print_rotate applies',
    comp.ok && i8.heights.Panel === 12 && i8.heights.Foot === 10 && i8.heights.Post === 100, JSON.stringify(i8?.heights));
  check('The note for a part of a component names print_rotate for the component\'s model, in its terms',
    /'Post' does not lie flat.*print_rotate=\(0, -90, 0\) for this part in the component's own model \(components\/Panel\/model\.py\)/.test(comp.log),
    comp.log.trim().slice(-500));
  check('print_rotate on the instance turns every body of the component',
    comp.ok && i8.heights['Panel (Override)'] === 150 && i8.heights['Post (Override)'] === 20 && i8.heights['Foot (Override)'] === 40,
    JSON.stringify(i8?.heights));

  // 8) --out with a file name: the file is written there, also over an existing one; wrong uses get a clear message
  const again = exportIn(flat.dir, ['--all', '--format', '3mf', '--bambu', '--plate', '--out', 'exports/flat.3mf']);
  const again2 = exportIn(flat.dir, ['--all', '--format', '3mf', '--bambu', '--plate', '--out', 'exports/flat.3mf']);
  check('--out with a .3mf file name writes that file, also when it exists', again.ok && again2.ok
    && path.relative(again2.out, path.join(flat.dir, 'exports', 'flat.3mf')) === '', again2.log.trim().slice(-300));
  const one = exportIn(flat.dir, ['Board 1', '--format', 'stl', '--out', 'prints/board.stl']);
  check('--out with a file name for one part, its folder is made', one.ok && fs.existsSync(path.join(flat.dir, 'prints', 'board.stl')), one.log.trim().slice(-300));
  const several = exportIn(flat.dir, ['--all', '--format', 'stl', '--out', 'exports/all.stl']);
  check('--out with one file name for several files: a clear message', several.code === 2 && /names one file, but the 5 parts give a file each/.test(several.log)
    && !/Traceback/.test(several.log), several.log.trim().slice(-300));
  const wrong = exportIn(flat.dir, ['--all', '--format', 'stl', '--out', 'exports/flat.3mf']);
  check('--out naming an existing file of another format: a clear message', wrong.code === 2 && /is a file: give a folder, or a file name ending in \.stl/.test(wrong.log)
    && !/Traceback/.test(wrong.log), wrong.log.trim().slice(-300));

  // 9) The file of all parts is named after the model; a model not saved yet ("New model") after its parts
  const box = [['Lid', 40, 40, 5], ['Hook', 20, 30, 10], ['Clip', 10, 10, 5], ['Pin', 5, 5, 20]];
  const unnamed = project('unnamed', box, { '.soma/project.json': JSON.stringify({ name: 'New model' }) });
  check('A model still called "New model": the 3MF is named after its parts', unnamed.ok
    && path.basename(unnamed.out) === 'Lid_Hook_and_2_more.3mf', unnamed.log.trim().slice(-300));
  const shelf = project('shelfname', box.slice(0, 2), { '.soma/project.json': JSON.stringify({ name: 'Wall shelf' }) });
  check('A named model: the 3MF has its name', shelf.ok && path.basename(shelf.out) === 'Wall_shelf.3mf', shelf.log.trim().slice(-300));
  const asm = exportIn(unnamed.dir, ['--assembly', '--format', 'step']);
  check('The STEP of a model still called "New model" is named after its parts too', asm.ok
    && path.basename(asm.out) === 'Lid_Hook_and_2_more.step', asm.log.trim().slice(-300));

  // 10) Clumping detection: on for a high-temperature filament on a printer that probes for it, as Bambu Studio
  // recommends; not for PLA, not against the agent's own value, not with print by object
  let asa = null, paht = null;
  if (!studio) console.log('NOTE   Bambu Studio is not installed: clumping detection was not checked');
  else {
    const withSettings = (name, ps) => project(name, [['Box', 40, 40, 20]], { 'print-settings.json': JSON.stringify({ printer: 'Bambu Lab P2S 0.4 nozzle', ...ps }) });
    asa = withSettings('asa', { filament: 'ASA' });
    const sa = asa.ok ? projectSettings(asa.out) : {};
    check('ASA on the P2S: clumping detection and prime tower on, the export notes it', asa.ok
      && first(sa.enable_wrapping_detection) === '1' && first(sa.enable_prime_tower) === '1'
      && /^note: clumping detection on, as Bambu Studio recommends for Bambu ASA/m.test(asa.log)
      && sa.different_settings_to_system[0].split(';').includes('enable_wrapping_detection'), asa.log.trim().slice(-400));
    const pla = withSettings('pla', { filament: 'PLA Basic' });
    const sp = pla.ok ? projectSettings(pla.out) : {};
    check('PLA: clumping detection stays off, no note', pla.ok && first(sp.enable_wrapping_detection) === '0' && !/clumping/.test(pla.log),
      pla.log.trim().slice(-300));
    const off = withSettings('asaoff', { filament: 'ASA', settings: { enable_wrapping_detection: 0 } });
    const so = off.ok ? projectSettings(off.out) : {};
    check('ASA with "enable_wrapping_detection": 0 from the agent: stays off, no note', off.ok
      && first(so.enable_wrapping_detection) === '0' && !/clumping/.test(off.log), off.log.trim().slice(-300));
    const byobj = withSettings('asabyobj', { filament: 'ABS', settings: { print_sequence: 'by object' } });
    const sb = byobj.ok ? projectSettings(byobj.out) : {};
    check('ABS printed by object: clumping detection stays off, the export says why', byobj.ok
      && first(sb.enable_wrapping_detection) === '0' && /does not work with print by object/.test(byobj.log), byobj.log.trim().slice(-300));

    // The nozzle: fiber-filled engineering filament gets the 0.6 mm one, TPU 85A too (no 0.4 preset), PLA-CF stays on
    // 0.4; "nozzle" in the settings wins
    paht = withSettings('paht', { filament: 'PAHT-CF' });
    const sn = paht.ok ? projectSettings(paht.out) : {};
    check('PAHT-CF: the 0.6 mm nozzle with its presets, a warning to fit it', paht.ok
      && sn.printer_settings_id === 'Bambu Lab P2S 0.6 nozzle' && first(sn.nozzle_diameter) === '0.6'
      && / 0\.6 nozzle$/.test(first(sn.filament_settings_id)) && /0\.6 nozzle$/.test(sn.print_settings_id)
      && /^warning: the file is for the 0\.6 mm nozzle.*fit a 0\.6 mm hardened steel nozzle/m.test(paht.log), paht.log.trim().slice(-400));
    const keep = withSettings('pahtkeep', { filament: 'PAHT-CF', nozzle: 0.4 });
    const sk = keep.ok ? projectSettings(keep.out) : {};
    check('PAHT-CF with "nozzle": 0.4: stays on the 0.4 mm nozzle, no warning about it', keep.ok
      && sk.printer_settings_id === 'Bambu Lab P2S 0.4 nozzle' && !/mm nozzle/.test(keep.log), keep.log.trim().slice(-300));
    const tpu = withSettings('tpu85', { filament: 'TPU 85A' });
    const st = tpu.ok ? projectSettings(tpu.out) : {};
    check('TPU 85A: the 0.6 mm nozzle, its only preset is for it', tpu.ok && st.printer_settings_id === 'Bambu Lab P2S 0.6 nozzle'
      && first(st.filament_settings_id).startsWith('Bambu TPU 85A') && /has no preset for the 0\.4 mm nozzle/.test(tpu.log), tpu.log.trim().slice(-300));
    const placf = withSettings('placf', { filament: 'PLA-CF' });
    const sc = placf.ok ? projectSettings(placf.out) : {};
    check('PLA-CF stays on the 0.4 mm nozzle', placf.ok && sc.printer_settings_id === 'Bambu Lab P2S 0.4 nozzle'
      && !/mm nozzle/.test(placf.log), placf.log.trim().slice(-300));
    const badnz = withSettings('badnozzle', { filament: 'PLA Basic', nozzle: 0.5 });
    check('"nozzle": 0.5: a clear message', badnz.code === 2 && /"nozzle" must be one of 0\.2, 0\.4, 0\.6, 0\.8/.test(badnz.log)
      && !/Traceback/.test(badnz.log), badnz.log.trim().slice(-300));
  }

  // 11) Several filaments: "filament" as a list, "filament" per part under "objects". Every per-filament setting has
  // its entries for each filament (a group one short made Bambu Studio crash), the parts carry their filament
  const fils = { printer: 'Bambu Lab P2S 0.6 nozzle', filament: ['PLA Basic', 'PETG HF'], filament_color: ['#FFFFFF', '#000000'],
    settings: { nozzle_temperature: [215, 240] }, objects: { Text: { filament: 2 } } };
  const multi = project('multi', [['Base', 60, 60, 10], ['Text', 30, 10, 10], ['Spare', 20, 20, 10]], { 'print-settings.json': JSON.stringify(fils) });
  const sm = multi.ok ? projectSettings(multi.out) : {};
  const msm = multi.ok ? run(['-c', 'import sys, zipfile; print(zipfile.ZipFile(sys.argv[1]).read("Metadata/model_settings.config").decode())', multi.out]).stdout : '';
  const extruders = Object.fromEntries([...msm.matchAll(/<metadata key="name" value="([^"]+)"\/>\s*<metadata key="extruder" value="(\d+)"/g)].map((m) => [m[1], m[2]]));
  check('Two filaments: the parts carry their filament, each plate maps both, the colours are as given', multi.ok
    && sm.filament_settings_id?.length === 2 && JSON.stringify(sm.filament_colour) === '["#FFFFFF","#000000"]'
    && sm.filament_multi_colour?.length === 2 && sm.filament_map?.length === 2
    && JSON.stringify(extruders) === '{"Base":"1","Text":"2","Spare":"1"}' && /key="filament_maps" value="1 1"/.test(msm),
    JSON.stringify(extruders) + multi.log.trim().slice(-300));
  check('Each part\'s id is the id of its mesh (2n-1)', multi.ok
    && JSON.stringify([...msm.matchAll(/<part id="(\d+)"/g)].map((m) => m[1])) === '["1","3","5"]', msm.slice(0, 600));
  check('Two filaments: purge volumes 2 x 2, one entry per filament plus process and printer in the groups', multi.ok
    && sm.flush_volumes_matrix?.length === 2 * 2 * (sm.flush_multiplier?.length || 1) && sm.flush_volumes_vector?.length === 4
    && sm.different_settings_to_system?.length === 4 && (!studio || sm.inherits_group?.length === 4), JSON.stringify(sm.inherits_group));
  if (studio) {
    const variants = sm.filament_self_index?.length ?? 0;
    check('Two filaments: the filament settings of each filament, a temperature per filament spread over its variants', multi.ok
      && sm.filament_settings_id.every((n) => / @BBL P2S 0\.6 nozzle$/.test(n)) && JSON.stringify(sm.filament_type) === '["PLA","PETG"]'
      && variants > 0 && variants % 2 === 0 && sm.nozzle_temperature?.length === variants
      && sm.nozzle_temperature.slice(0, variants / 2).every((v) => v === '215') && sm.nozzle_temperature.slice(variants / 2).every((v) => v === '240'),
    JSON.stringify(sm.nozzle_temperature));
  }
  const idle = project('idle', [['Base', 60, 60, 10], ['Lid', 30, 30, 10]], { 'print-settings.json': JSON.stringify({ ...fils, objects: { Lid: { filament: 5 } } }) });
  check('A part\'s filament out of range, and a filament no part uses: warnings, filament 1 instead', idle.ok
    && /Lid: "filament" must be a number from 1 to 2/.test(idle.log) && /no part prints with filament 2/.test(idle.log), idle.log.trim().slice(-400));
  const badfil = project('badfil', [['Box', 40, 40, 20]], { 'print-settings.json': JSON.stringify({ filament: [] }) });
  check('"filament": []: a clear message', badfil.code === 2 && /"filament" must be a name or a list of names/.test(badfil.log)
    && !/Traceback/.test(badfil.log), badfil.log.trim().slice(-300));

  // 12) Parts that rub on each other: fiber-filled nylon on itself gets a note with the clearance it needs, a warning
  // when the gap is too small even for a thread; other pairs and parts far apart get nothing. And fit_clearance itself
  const fc = run(['-c', 'from soma import fit_clearance as f; import json; r = [f("thread", "PAHT-CF", nozzle=0.6), '
    + 'f("sliding", "PAHT-CF", nozzle=0.6), f("sliding", "PAHT-CF", mate="Bambu PETG HF", nozzle=0.6), f(), f("sliding", "PETG"), '
    + 'f("thread", "PA6-CF", nozzle=0.6), f("sliding", "Bambu PLA Basic @BBL P2S 0.4 nozzle")]\n'
    + 'try:\n    f("snug")\nexcept ValueError as e:\n    r.append(str(e))\nprint(json.dumps(r))']);
  check('fit_clearance: PAHT-CF on itself 0.40 (thread) and 0.50 (sliding) on 0.6, with PETG 0.45, PLA 0.30, PETG 0.40, PA6-CF 0.45, unknown fit refused',
    fc.status === 0 && JSON.stringify(JSON.parse(fc.stdout).slice(0, 7)) === '[0.4,0.5,0.45,0.3,0.4,0.45,0.3]'
    && /fit 'snug' is not one of/.test(fc.stdout), `${fc.stdout}${fc.stderr}`.trim().slice(-300));
  const rub = (name, gap, ps, apart = 0) => modelProject(name, {
    'model.py': 'import cadquery as cq\nfrom soma import add_part\n'
      + `add_part("Bushing", cq.Workplane().circle(12).circle(${5 + gap}).extrude(20))\n`
      + `add_part("Pin", cq.Workplane().circle(5).extrude(30).translate((${apart}, 0, -5)))\n`,
    'print-settings.json': JSON.stringify({ printer: 'Bambu Lab P2S 0.6 nozzle', ...ps }),
  });
  const tight = rub('rubtight', 0.15, { filament: 'PAHT-CF' });
  check('PAHT-CF pin in a PAHT-CF bushing with 0.15 mm: a warning with the gap, the clearances and the advice', tight.ok
    && /^warning: 'Bushing' and 'Pin' both print in \S*\s*PAHT-CF and run close together: gaps down to 0\.1\d mm .*0\.50 mm per side.*0\.40 mm radial for a thread.*metal insert.*Too tight for any moving fit\.$/m.test(tight.log),
  tight.log.trim().slice(-600));
  const loose = rub('rubloose', 0.55, { filament: 'PAHT-CF' });
  check('The same with 0.55 mm: a note, not a warning', loose.ok
    && /^note: 'Bushing' and 'Pin' both print in .*gaps down to 0\.5\d mm/m.test(loose.log) && !/Too tight/.test(loose.log), loose.log.trim().slice(-500));
  const rubMixed = rub('rubmixed', 0.15, { filament: ['PAHT-CF', 'PETG HF'], objects: { Bushing: { filament: 2 } } });
  check('PAHT-CF pin in a PETG bushing: no note about rubbing', rubMixed.ok && !/run close together/.test(rubMixed.log), rubMixed.log.trim().slice(-400));
  const rubPla = rub('rubpla', 0.15, { filament: 'PLA Basic' });
  check('PLA on PLA: no note about rubbing', rubPla.ok && !/run close together/.test(rubPla.log), rubPla.log.trim().slice(-400));
  const apart = rub('rubapart', 0.15, { filament: 'PAHT-CF' }, 50);
  check('PAHT-CF parts far apart: no note about rubbing', apart.ok && !/run close together/.test(apart.log), apart.log.trim().slice(-400));
  const flush = modelProject('rubflush', {
    'model.py': 'import cadquery as cq\nfrom soma import add_part\nadd_part("Plate A", cq.Workplane().box(40, 40, 5))\n'
      + 'add_part("Plate B", cq.Workplane().box(40, 40, 5).translate((0, 0, 5)))\n',
    'print-settings.json': JSON.stringify({ printer: 'Bambu Lab P2S 0.6 nozzle', filament: 'PAHT-CF' }),
  });
  check('PAHT-CF plates that only rest flush on each other: no note about rubbing', flush.ok && !/run close together/.test(flush.log),
    flush.log.trim().slice(-400));

  // 13) Infill: a pattern or density that does not fit the part gets a note, parts with the same problem share one,
  // the presets' own infill gets none; soma bambu-settings sparse_infill_pattern shows what each pattern is for
  const inf = project('infill', [['Plain', 30, 30, 10], ['Bracket', 30, 30, 10], ['Dense', 30, 30, 10], ['Bumper', 30, 30, 10]], {
    'print-settings.json': JSON.stringify({
      printer: 'Bambu Lab P2S 0.4 nozzle', filament: ['PLA Basic', 'TPU for AMS'],
      objects: {
        Bracket: { sparse_infill_pattern: 'lightning', wall_loops: 6 },
        Dense: { sparse_infill_pattern: 'grid', sparse_infill_density: '70%' },
        Bumper: { filament: 2, sparse_infill_pattern: 'grid' },
      },
    }),
  });
  const infLines = inf.log.split('\n').filter((l) => l.startsWith('note: infill of'));
  check('Infill: lightning on a 6-wall part, grid at 70 %, TPU on grid each get a note, the plain part none', inf.ok
    && infLines.some((l) => /^note: infill of Bracket: Lightning infill adds next to no strength.*6 walls/.test(l))
    && infLines.some((l) => /^note: infill of Dense: Grid lines cross within each layer, and at 70 %/.test(l))
    && infLines.some((l) => /^note: infill of Dense: 70 % infill: strength grows slowly/.test(l))
    && infLines.some((l) => /^note: infill of Bumper: TPU with Grid infill/.test(l))
    && !infLines.some((l) => /Plain/.test(l)), infLines.join('\n') || inf.log.trim().slice(-400));
  const infAll = project('infillall', [['A', 30, 30, 10], ['B', 30, 30, 10]], {
    'print-settings.json': JSON.stringify({ printer: 'Bambu Lab P2S 0.4 nozzle', settings: { sparse_infill_pattern: 'grid', sparse_infill_density: '45%' } }),
  });
  check('Infill: the same problem in every part is one note for all parts', infAll.ok
    && (infAll.log.match(/^note: infill of all parts: Grid lines cross/gm) || []).length === 1, infAll.log.trim().slice(-400));
  const infOk = project('infillok', [['A', 30, 30, 10]], {
    'print-settings.json': JSON.stringify({ printer: 'Bambu Lab P2S 0.4 nozzle', settings: { wall_loops: 3, sparse_infill_pattern: 'gyroid' } }),
  });
  const infAvoid = project('infillavoid', [['A', 30, 30, 10]], {
    'print-settings.json': JSON.stringify({ printer: 'Bambu Lab P2S 0.4 nozzle', settings: { sparse_infill_pattern: 'supportcubic' } }),
  });
  check('Infill: a pattern to avoid gets a note with what to take instead, at the presets\' walls and density', infAvoid.ok
    && /^note: infill of A: Support Cubic is a pattern to avoid \(Lightning holds up the top/m.test(infAvoid.log), infAvoid.log.trim().slice(-300));
  check('Infill: the skill\'s default (3 walls, gyroid, 15 %) gets no note', infOk.ok && !/note: infill/.test(infOk.log), infOk.log.trim().slice(-300));
  const look = run(['-m', 'soma', 'bambu-settings', 'sparse_infill_pattern']);
  check('soma bambu-settings sparse_infill_pattern lists what each pattern is for', look.status === 0
    && /lightning: Lightning; .*only holds up the top surfaces/.test(look.stdout) && /gyroid: Gyroid; high \/ high/.test(look.stdout)
    && /Density: 10-20 %/.test(look.stdout) && look.stdout.indexOf('Recommended:') < look.stdout.indexOf('Niche:')
    && look.stdout.indexOf('Niche:') < look.stdout.indexOf('Avoid:') && /line: Line; .*avoid: weak in every direction/.test(look.stdout), look.stdout.slice(-400));

  // 14) Bambu Studio slices every plate
  if (!studio) console.log('NOTE   Bambu Studio is not installed: the files were not sliced');
  else {
    const s1 = slice(one1.out), s2 = slice(many.out), s3 = slice(five.out), s5 = slice(long.out), s7 = slice(flat.out);
    check('Bambu Studio slices the one-plate file', s1.code === 0 && s1.gcodes === 1, JSON.stringify(s1));
    check('Bambu Studio slices all three plates', s2.code === 0 && s2.gcodes === 3, JSON.stringify(s2));
    check('Bambu Studio slices all five plates', s3.code === 0 && s3.gcodes === 5, JSON.stringify(s3));
    check('Bambu Studio slices the plates with long names', s5.code === 0 && s5.gcodes === i5.names.length, JSON.stringify(s5));
    check('Bambu Studio slices the shelf with its parts laid flat', s7.code === 0 && s7.gcodes === i7.names.length, JSON.stringify(s7));
    const s8 = asa?.ok ? slice(asa.out) : {};
    check('Bambu Studio slices ASA with clumping detection', s8.code === 0 && s8.gcodes === 1, JSON.stringify(s8));
    const s9 = paht?.ok ? slice(paht.out) : {};
    check('Bambu Studio slices PAHT-CF for the 0.6 mm nozzle', s9.code === 0 && s9.gcodes === 1, JSON.stringify(s9));
    const s10 = multi.ok ? slice(multi.out) : {};
    check('Bambu Studio slices two filaments and prints with both', s10.code === 0 && s10.gcodes === 1
      && s10.grams?.length === 2 && s10.grams.every((g) => g > 0), JSON.stringify(s10));
  }
} catch (e) {
  console.log('ABORTED:', e.message);
  t.fail();
} finally {
  cleanup(work);
}
console.log(t.fails ? `\n${t.fails} failed` : '\nAll OK');
process.exit(t.fails ? 1 : 0);
