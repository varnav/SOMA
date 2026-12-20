"""Bambu Studio project 3MF: the model plus the print settings an agent chose (layer height, walls, infill, supports,
filament, ...), so the file opens in Bambu Studio / Bambu Handy ready to slice, without clicking through the settings.

The settings come from `print-settings.json` in the project (or `--print-settings FILE`):

    {
      "printer": "Bambu Lab P2S 0.4 nozzle",        # optional, default: the printer selected in Bambu Studio
      "nozzle": 0.6,                                # optional, default: the printer's, 0.6 for fiber-filled PA, PPA, PET-CF
      "process": "0.20mm Standard @BBL P2S",        # optional, a process preset to start from
      "filament": "Bambu PLA Basic",                # optional (the default), a filament preset or its short name,
                                                    # or a list of them: filament 1, 2, ... ["PLA Basic", "PLA Matte"]
      "filament_color": "#FFFFFF",                  # optional, a colour or one per filament
      "settings": {"layer_height": 0.2, "wall_loops": 3, "sparse_infill_density": "15%", "sparse_infill_pattern": "gyroid"},
      "objects": {"Lid": {"enable_support": 1, "support_type": "tree(auto)", "filament": 2}},   # per part, overrides
                                                    # "settings"; "filament": the part's filament (default 1)
      "rotate": [0, 180, 0],                        # degrees about X, Y, Z for every part, after its print_rotate
      "bed_type": "Textured PEI Plate"              # optional
    }

Keys under "settings" and "objects" are Bambu Studio's own setting names (the same as in its exported
project_settings.config). The presets are read from the installed Bambu Studio (resolving `inherits`), so the file
carries the complete profile of the printer, not only the changes. Without a Bambu Studio installation the file carries
the changes and the preset names, and Bambu Studio fills in its defaults when it opens the file.

With several filaments Bambu Studio's command line lays out the settings of every filament preset, this module sizes
the project-level ones (colours, filament maps, purge volumes, the groups with an entry per filament) the way Bambu
Studio saves them. A setting under "settings" that Bambu Studio keeps per filament applies to every filament, or give a
list with one value per filament.
"""
import json
import math
import os
import re
import sys
import uuid
import zipfile
from pathlib import Path
from xml.sax.saxutils import quoteattr

import numpy as np

SETTINGS_FILE = "print-settings.json"
# Format version written into the file, Bambu Studio checks the prefix only
STUDIO_VERSION = "02.04.00.70"
DEFAULT_PRINTER = "Bambu Lab P2S 0.4 nozzle"
DEFAULT_BED = "Textured PEI Plate"
# The filament when the settings name none: the common one, not whatever the user last had selected in Bambu Studio
DEFAULT_FILAMENT = "Bambu PLA Basic"
# Filaments in one project at most (MAX_PHYSICAL_FILAMENT_COUNT in Bambu Studio's source)
MAX_FILAMENTS = 32
# Colours of filament 2, 3, ... when the settings give none: the ones Bambu Studio gives filaments the user adds
# (Plater::get_next_color_for_filament), so the parts of each filament are told apart in its view
FILAMENT_COLOURS = ("#FFFF00", "#FF0000", "#0000FF", "#00FFFF", "#C0C0C0", "#FFFFFF", "#000000", "#007FFF", "#8B00FF",
                    "#66FF00", "#FFD700", "#002364", "#FF00FF", "#082567", "#7FFFD4", "#FFBF00")
# Nozzle diameters of Bambu's printers, in the form of their preset names ("Bambu Lab P2S 0.6 nozzle")
NOZZLES = ("0.2", "0.4", "0.6", "0.8")
# Fiber-filled engineering filaments (filament_type of their presets): Bambu recommends a 0.6 mm hardened steel nozzle
# for them, the fibers clog a 0.4 mm one more easily and wear it faster. PLA-CF and PETG-CF stay on the 0.4 mm nozzle,
# Bambu's first choice for them.
NOZZLE_06_TYPES = {"PA-CF", "PA6-CF", "PA-GF", "PA6-GF", "PPA-CF", "PPA-GF", "PPS-CF", "PET-CF"}
# Space between parts on a plate, mm
PLATE_GAP = 8.0
# Distance from the plate's edges, mm: the skirt and the purge line need room, Bambu Studio refuses parts over the edge
EDGE_MARGIN = 15.0
# Space between Bambu Studio's plates in its scene, a share of the plate size (LOGICAL_PART_PLATE_GAP in its source)
PLATE_SPACING = 1 / 5
# Longest automatic plate name: Bambu Studio's plate tabs show only a short name
PLATE_NAME_MAX = 40
# Keys of a preset file that are not settings
_META = {"name", "inherits", "instantiation", "setting_id", "type", "from", "description", "version",
         "is_custom_defined", "filament_id", "base_id", "renamed_from"}
# Bed plate (curr_bed_type) -> the filament setting with its bed temperature on that plate
_PLATE_TEMP = {"Textured PEI Plate": "textured_plate_temp", "Cool Plate": "cool_plate_temp",
               "Engineering Plate": "eng_plate_temp", "High Temp Plate": "hot_plate_temp",
               "Supertack Plate": "supertack_plate_temp", "3D Effect Plate": "effect_plate_temp"}
# Filament types Bambu Studio counts as high-temperature (resources/info/filament_info.json, "high_temp_filament"):
# with one of them it recommends clumping detection. Read from the installation when there is one, this copy otherwise.
HIGH_TEMP_FILAMENTS = ("ABS", "ASA", "ASA-CF", "PC", "PA", "PA-CF", "PA-GF", "PA6-CF", "PET-CF", "PPS", "PPS-CF",
                       "PPA-CF", "PPA-GF", "ABS-GF", "ASA-AERO")
# Settings the infill check reads for each part (infill.py)
INFILL_KEYS = ("sparse_infill_pattern", "sparse_infill_density", "wall_loops")
# The 3MF core namespace
_NS = 'xmlns="http://schemas.microsoft.com/3dmanufacturing/core/2015/02"'


_reference = []


def reference():
    """Bambu Studio's description of every setting (label, tooltip, type, allowed values, range, default), generated from
    its source by python/scripts/gen_bambu_settings.py. {} when the file is missing."""
    if not _reference:
        try:
            data = json.loads((Path(__file__).parent / "data" / "bambu_settings.json").read_text(encoding="utf-8"))
        except Exception:
            data = {}
        data.pop("_source", None)
        _reference.append(data)
    return _reference[0]


def where():
    """Facts for the agent: is Bambu Studio installed, which printer, process and filament the user has selected."""
    inst = find_install()
    if not inst:
        return {"installed": False}
    conf = _studio_conf()
    fil = conf.get("filaments") or []
    prof = Profiles()
    printer = conf.get("machine") or DEFAULT_PRINTER
    procs = printer_processes(prof, printer, prof.load("machine", printer)) if prof.available else []
    return {"installed": True, "program": " ".join(inst["cmd"]), "kind": inst["kind"], "printer": conf.get("machine"), "process": conf.get("process"),
            "filament": fil[0] if fil else None, "processes": procs}


def check_value(key, value):
    """A message when the value cannot be right for the setting (not one of its choices, outside its range, not a
    number), else None. Settings Bambu Studio does not describe are not checked."""
    d = reference().get(key)
    if not d:
        return None
    vals = value if isinstance(value, list) else [value]
    for v in vals:
        s = _text(v)
        if d.get("values") and d["type"] in ("Enum", "Enums") and s not in d["values"]:
            return f"{key} = {s!r} is not one of: {', '.join(d['values'])}"
        if d["type"] in ("Int", "Ints", "Float", "Floats", "Percent", "Percents", "FloatOrPercent"):
            try:
                n = float(s.rstrip("%"))
            except ValueError:
                return f"{key} = {s!r} is not a number"
            if "min" in d and n < d["min"] or "max" in d and n > d["max"]:
                lo, hi = d.get("min", "-"), d.get("max", "-")
                return f"{key} = {s} is outside the range {lo} to {hi}"
        if d["type"] in ("Bool", "Bools") and s not in ("0", "1", "true", "false"):
            return f"{key} = {s!r} must be 0 or 1"
    return None


def describe(key):
    """One setting as text for the agent, or None."""
    d = reference().get(key)
    if not d:
        return None
    unit = f" {d['sidetext']}" if d.get("sidetext") else ""
    lines = [f"{key}: {d.get('label', '')} [{d['type']}{unit}]"
             + (f", default {d['default']}" if "default" in d else "")
             + (f", {d.get('category')}" if d.get("category") else "")]
    if "min" in d or "max" in d:
        lines.append(f"  range: {d.get('min', '-')} to {d.get('max', '-')}")
    if d.get("values"):
        lines.append(f"  values: {', '.join(d['values'])}")
    if d.get("tooltip"):
        lines.append("  " + " ".join(d["tooltip"].split()))
    if key == "sparse_infill_pattern":  # what each pattern is good for, not only its name
        from . import infill
        lines.append(infill.guide())
    return "\n".join(lines)


class SettingsError(Exception):
    """The settings file is not usable (message for the user)."""


# --- Bambu Studio installation -------------------------------------------------------------------------------------

def _profile_dirs():
    """Folders with Bambu Studio's system presets (vendor BBL), newest data first: the user's data folder is refreshed
    by Bambu Studio's own updates and can be newer than the installation."""
    out = []
    env = os.environ.get("SOMA_BAMBU_PROFILES")
    if env:
        out.append(Path(env))
    out += [d / "system" / "BBL" for d in _data_dirs()]
    inst = find_install()
    if inst and inst["resources"]:
        out += [inst["resources"] / "profiles" / "BBL"]
    seen, dirs = set(), []
    for d in out:
        if (d / "machine").is_dir() and str(d) not in seen:
            seen.add(str(d))
            dirs.append(d)
    return dirs


def _data_dirs():
    """Folders where Bambu Studio keeps the user's data (BambuStudio.conf, refreshed system presets)."""
    home = Path.home()
    if sys.platform == "win32":
        return [Path(os.environ.get("APPDATA", "")) / "BambuStudio"]
    if sys.platform == "darwin":
        return [home / "Library/Application Support/BambuStudio"]
    return [home / ".config/BambuStudio", home / ".var/app/com.bambulab.BambuStudio/config/BambuStudio"]


def _registry_locations():
    """Install folders and program paths that Windows lists for Bambu Studio (uninstall entries, App Paths)."""
    if sys.platform != "win32":
        return []
    import winreg
    found = []
    uninstall = r"SOFTWARE\Microsoft\Windows\CurrentVersion\Uninstall"
    for hive, view in ((winreg.HKEY_LOCAL_MACHINE, winreg.KEY_WOW64_64KEY), (winreg.HKEY_LOCAL_MACHINE, winreg.KEY_WOW64_32KEY),
                       (winreg.HKEY_CURRENT_USER, 0)):
        try:
            with winreg.OpenKey(hive, uninstall, 0, winreg.KEY_READ | view) as k:
                for i in range(winreg.QueryInfoKey(k)[0]):
                    try:
                        with winreg.OpenKey(k, winreg.EnumKey(k, i)) as sub:
                            vals = {}
                            for n in ("DisplayName", "InstallLocation", "DisplayIcon"):
                                try:
                                    vals[n] = winreg.QueryValueEx(sub, n)[0]
                                except OSError:
                                    pass
                            if "bambu studio" in str(vals.get("DisplayName", "")).lower():
                                found += [str(vals[n]).split(",")[0].strip('"') for n in ("InstallLocation", "DisplayIcon") if vals.get(n)]
                    except OSError:
                        continue
        except OSError:
            continue
    return [Path(p) for p in found]


def _desktop_exec_paths():
    """Programs named by Bambu Studio's .desktop launchers (Linux): AppImage launchers and distro packages point at the
    real file there, wherever it lies."""
    import shlex
    import shutil
    out = []
    home = Path.home()
    for d in (home / ".local/share/applications", Path("/usr/share/applications"), Path("/usr/local/share/applications"),
              home / "Desktop", home / ".local/share/flatpak/exports/share/applications",
              Path("/var/lib/flatpak/exports/share/applications")):
        try:
            files = [f for f in d.glob("*.desktop") if "bambu" in f.name.lower()]
        except OSError:
            continue
        for f in files:
            try:
                for line in f.read_text(encoding="utf-8", errors="replace").splitlines():
                    if line.startswith("Exec="):
                        toks = [t for t in shlex.split(line[5:]) if not t.startswith("%")]
                        while toks and (toks[0] == "env" or "=" in toks[0].split("/")[0]):
                            toks = toks[1:]
                        if toks:
                            p = toks[0] if os.path.isabs(toks[0]) else shutil.which(toks[0])
                            if p:
                                out.append(Path(p))
                        break
            except (OSError, ValueError):
                continue
    return out


def _appimages():
    """Bambu Studio AppImages in the places people keep them, newest first (Linux)."""
    home = Path.home()
    found = []
    for d in (home / "Applications", home / "AppImages", home / "Downloads", home / "Desktop", home / ".local/bin",
              home / "bin", Path("/opt"), Path("/usr/local/bin")):
        try:
            found += [f for f in d.glob("*.AppImage") if "bambu" in f.name.lower()]
        except OSError:
            continue
    def mtime(f):
        try:
            return f.stat().st_mtime
        except OSError:
            return 0
    return sorted(found, key=mtime, reverse=True)


def _exe_candidates():
    env = os.environ.get("SOMA_BAMBU_STUDIO")
    cands = [Path(env)] if env else []
    if sys.platform == "win32":
        for p in _registry_locations():
            cands += [p, p / "bambu-studio.exe"]
        for var in ("ProgramFiles", "ProgramW6432", "ProgramFiles(x86)", "LOCALAPPDATA"):
            base = os.environ.get(var)
            if base:
                base = Path(base) / "Programs" if var == "LOCALAPPDATA" else Path(base)
                cands += [base / "Bambu Studio" / "bambu-studio.exe", base / "BambuStudio" / "bambu-studio.exe"]
    elif sys.platform == "darwin":
        cands += [Path("/Applications/BambuStudio.app/Contents/MacOS/BambuStudio"),
                  Path.home() / "Applications/BambuStudio.app/Contents/MacOS/BambuStudio"]
    else:
        cands += [Path("/opt/BambuStudio/bin/bambu-studio"), Path("/opt/bambu-studio/bin/bambu-studio"),
                  Path("/usr/local/bin/bambu-studio"), Path("/usr/bin/bambu-studio"), Path("/usr/bin/BambuStudio")]
        cands += _desktop_exec_paths()
        cands += _appimages()
    import shutil
    for n in ("bambu-studio", "bambu-studio.exe", "BambuStudio"):
        w = shutil.which(n)
        if w:
            cands.append(Path(w))
    return cands


def _resources_of(exe):
    """The resources folder of an installation (Windows and Linux archives: beside the program, macOS: in the app
    bundle, Linux packages: under share) or None."""
    for r in (exe.parent / "resources", exe.parent.parent / "Resources", exe.parent.parent / "resources",
              exe.parent.parent / "share" / "BambuStudio", Path("/usr/share/BambuStudio"), Path("/usr/share/bambu-studio")):
        if (r / "profiles").is_dir():
            return r
    return None


_FLATPAK_ID = "com.bambulab.BambuStudio"
_install_cache = []


def _flatpak_install():
    """Bambu Studio from Flathub (Linux): run through `flatpak run`. The files for its command line go into the
    app's own cache folder, the one place inside its sandbox that has the same path as outside."""
    import shutil
    fp = shutil.which("flatpak")
    home = Path.home()
    installed = any((d / _FLATPAK_ID).is_dir() for d in (home / ".local/share/flatpak/app", Path("/var/lib/flatpak/app")))
    if not fp or not installed:
        return None
    stage = home / ".var" / "app" / _FLATPAK_ID / "cache"
    return {"exe": None, "cmd": [fp, "run", _FLATPAK_ID], "resources": None, "kind": "flatpak", "stage": stage}


def find_install():
    """Where Bambu Studio is installed: {"exe", "cmd", "resources", "kind", "stage"} or None. Looks at SOMA_BAMBU_STUDIO,
    the Windows registry, the usual program folders, the PATH, and on Linux launchers (.desktop files), AppImages and
    Flatpak, once per run. An installation with its resources folder wins over one without (its presets are then read
    from Bambu Studio's data folder)."""
    if _install_cache:
        return _install_cache[0]
    found, fallback = None, None
    for c in _exe_candidates():
        try:
            if not c.is_file():
                continue
        except OSError:
            continue
        kind = "appimage" if c.suffix.lower() == ".appimage" else "native"
        res = None if kind == "appimage" else _resources_of(c)
        inst = {"exe": c, "cmd": [str(c)], "resources": res, "kind": kind, "stage": None}
        if res is not None:
            found = inst
            break
        fallback = fallback or inst
    if found is None and sys.platform.startswith("linux"):
        fallback = fallback or _flatpak_install()
    found = found or fallback
    _install_cache.append(found)
    return found


def studio_exe():
    """Bambu Studio's program (None for Flatpak, which has no program file to point at, and when not installed)."""
    inst = find_install()
    return inst["exe"] if inst else None


def _studio_conf():
    """Bambu Studio's own settings file (only the preset selection is read from it) or {}."""
    for d in _data_dirs():
        try:
            # The file ends with a "# MD5 checksum" comment after the JSON, so read the first JSON value only
            text = (d / "BambuStudio.conf").read_text(encoding="utf-8")
            return json.JSONDecoder().raw_decode(text.lstrip())[0].get("presets", {})
        except Exception:
            continue
    return {}


class Profiles:
    """Lookup of system presets by name, with `inherits` resolved."""

    def __init__(self, dirs=None):
        self.dirs = _profile_dirs() if dirs is None else dirs
        self._index = {}
        for kind in ("machine", "process", "filament"):
            idx = {}
            for d in reversed(self.dirs):  # earlier folders win
                for f in (d / kind).glob("*.json") if (d / kind).is_dir() else []:
                    idx[f.stem] = f
            self._index[kind] = idx

    @property
    def available(self):
        return bool(self.dirs)

    def names(self, kind):
        return sorted(self._index[kind])

    def has(self, kind, name):
        return name in self._index[kind]

    def load(self, kind, name, _seen=()):
        """The flattened preset (parents first, the child overrides) or None."""
        f = self._index[kind].get(name)
        if f is None or name in _seen:
            return None
        try:
            data = json.loads(f.read_text(encoding="utf-8"))
        except Exception:
            return None
        merged = {}
        # Parent first, then the templates it includes (gcode snippets, filament defaults), then its own keys
        parent = data.get("inherits")
        if parent:
            merged.update(self.load(kind, parent, _seen + (name,)) or {})
        inc = data.get("include")
        for t in [inc] if isinstance(inc, str) else (inc or []):
            merged.update(self.load(kind, t, _seen + (name,)) or {})
        merged.update(data)
        merged.pop("include", None)
        return merged

    def studio_defaults(self, machine, process, filaments):
        """The complete project settings of flattened presets (a printer, a process, the filaments in their order),
        written by Bambu Studio itself: its command line fills every setting the presets leave out with its defaults and
        lays out the per-filament settings of several filaments (filament_self_index, the values per extruder variant,
        inherits_group). The project-level settings (colours, filament_map, purge volumes) it leaves at its defaults.
        None without Bambu Studio or when it fails."""
        inst = find_install()
        if inst is None:
            return None
        import subprocess
        import tempfile
        stage = inst.get("stage")
        if stage:
            stage.mkdir(parents=True, exist_ok=True)
        with tempfile.TemporaryDirectory(prefix="soma-bambu-", dir=stage) as tmp:
            tmp = Path(tmp)
            files, fil_files = [], []
            for kind, data in (("machine", machine), ("process", process)):
                if data is None:
                    continue
                f = tmp / f"{kind}.json"
                f.write_text(json.dumps({**data, "inherits": "", "type": kind, "from": "system"}), encoding="utf-8")
                files.append(f)
            for i, data in enumerate(f for f in (filaments or []) if f is not None):
                f = tmp / f"filament{i + 1}.json"
                f.write_text(json.dumps({**data, "inherits": "", "type": "filament", "from": "system"}), encoding="utf-8")
                fil_files.append(f)
            stl = tmp / "dummy.stl"
            # Bambu Studio's command line rejects a model that is not a solid, a 10 mm cube it accepts
            import struct
            cube = [(0, 1, 3), (0, 3, 2), (4, 6, 7), (4, 7, 5), (0, 4, 5), (0, 5, 1), (2, 3, 7), (2, 7, 6), (0, 2, 6),
                    (0, 6, 4), (1, 5, 7), (1, 7, 3)]
            corner = [((i >> 2) * 10.0, ((i >> 1) & 1) * 10.0, (i & 1) * 10.0) for i in range(8)]
            stl.write_bytes(b"cube".ljust(80, b" ") + struct.pack("<I", len(cube)) + b"".join(
                struct.pack("<12fH", 0, 0, 0, *corner[a], *corner[b], *corner[c], 0) for a, b, c in cube))
            out = tmp / "settings.json"
            args = [*inst["cmd"], "--load-settings", ";".join(str(f) for f in files)]
            if fil_files:
                args += ["--load-filaments", ";".join(str(f) for f in fil_files)]
            args += ["--export-settings", str(out), str(stl)]
            env = dict(os.environ)
            if inst["kind"] == "appimage":
                env["APPIMAGE_EXTRACT_AND_RUN"] = "1"  # runs without FUSE
            if sys.platform.startswith("linux") and not (env.get("DISPLAY") or env.get("WAYLAND_DISPLAY")):
                import shutil
                if shutil.which("xvfb-run"):
                    args = ["xvfb-run", "-a", *args]  # its GUI toolkit wants a display even on the command line
            try:
                subprocess.run(args, capture_output=True, timeout=180, cwd=tmp, env=env)
                return json.loads(out.read_text(encoding="utf-8"))
            except Exception:
                return None


# --- settings file -------------------------------------------------------------------------------------------------

def read_settings(path):
    """Reads and checks the settings file. Returns the dict or raises SettingsError."""
    try:
        data = json.loads(Path(path).read_text(encoding="utf-8"))
    except FileNotFoundError:
        raise SettingsError(f"{path} not found")
    except Exception as e:
        raise SettingsError(f"{path} is not valid JSON: {e}")
    if not isinstance(data, dict):
        raise SettingsError(f"{path}: the top level must be an object")
    known = {"printer", "nozzle", "process", "filament", "settings", "objects", "rotate", "bed_type", "filament_color"}
    unknown = sorted(set(data) - known)
    if unknown:
        raise SettingsError(f"{path}: unknown key(s) {', '.join(unknown)}. Known: {', '.join(sorted(known))}. "
                            "Bambu Studio's own setting names go under \"settings\".")
    for k in ("settings", "objects"):
        if k in data and not isinstance(data[k], dict):
            raise SettingsError(f"{path}: \"{k}\" must be an object")
    for k in ("filament", "filament_color"):
        v = data.get(k)
        if v is None or isinstance(v, str) and v.strip():
            continue
        if not (isinstance(v, list) and v and all(isinstance(x, str) and x.strip() for x in v)):
            raise SettingsError(f"{path}: \"{k}\" must be a name or a list of names (filament 1, 2, ...)")
        if len(v) > MAX_FILAMENTS:
            raise SettingsError(f"{path}: \"{k}\" lists {len(v)}, Bambu Studio takes at most {MAX_FILAMENTS} filaments")
    if isinstance(data.get("filament_color"), list) and len(data["filament_color"]) > len(filament_queries(data)):
        raise SettingsError(f"{path}: \"filament_color\" lists more colours than there are filaments")
    if "nozzle" in data and nozzle_text(data["nozzle"]) not in NOZZLES:
        raise SettingsError(f"{path}: \"nozzle\" must be one of {', '.join(NOZZLES)} (mm)")
    rot = data.get("rotate")
    if rot is not None and not (isinstance(rot, list) and len(rot) == 3 and all(isinstance(v, (int, float)) for v in rot)):
        raise SettingsError(f"{path}: \"rotate\" must be three angles in degrees [x, y, z]")
    return data


def _text(v):
    """A setting value the way Bambu Studio stores it: strings, booleans as 0/1, numbers without trailing zeros."""
    if isinstance(v, bool):
        return "1" if v else "0"
    if isinstance(v, float):
        s = f"{v:.6f}".rstrip("0").rstrip(".")
        return s or "0"
    return str(v)


def _as_list(v):
    return v if isinstance(v, list) else [] if v is None else [v]


def filament_queries(cfg):
    """The filaments of the settings in their order (filament 1, 2, ...): "filament" as a name or a list of names."""
    v = cfg.get("filament")
    names = [v] if isinstance(v, str) else list(v) if isinstance(v, list) else []
    return [str(n).strip() for n in names if str(n).strip()] or [DEFAULT_FILAMENT]


def part_filament(obj_cfg):
    """The filament a part prints with from its settings in "objects" ("filament", or Bambu Studio's own name
    "extruder"), as given, or None."""
    for k in ("filament", "extruder"):
        if k in obj_cfg:
            return obj_cfg[k]
    return None


def _nozzle_suffix(printer):
    m = re.search(r"(\d\.\d) nozzle", printer)
    return m.group(1) if m else "0.4"


def nozzle_text(v):
    """0.6, "0.6" or "0.6 mm" -> "0.6", the form of the preset names; anything else as it is."""
    try:
        return f"{float(str(v).replace('mm', '').strip()):.1f}"
    except ValueError:
        return str(v)


def with_nozzle(printer, nozzle):
    """'Bambu Lab P2S 0.4 nozzle' -> 'Bambu Lab P2S 0.6 nozzle'."""
    return re.sub(r" \d\.\d nozzle$", "", printer) + f" {nozzle} nozzle"


def _printer_model(machine, printer):
    return (machine or {}).get("printer_model") or re.sub(r" \d\.\d nozzle$", "", printer)


def _short_model(model):
    """'Bambu Lab P2S' -> 'P2S', the name used in process and filament presets (@BBL P2S)."""
    return model.replace("Bambu Lab ", "")


def printer_processes(profiles, printer, machine):
    """The process presets made for the printer and its nozzle."""
    short = _short_model(_printer_model(machine, printer))
    nz = _nozzle_suffix(printer)
    end = f"@BBL {short}" + (f" {nz} nozzle" if nz != "0.4" else "")
    return [n for n in profiles.names("process") if n.endswith(end)]


def pick_process(profiles, printer, machine, layer, quality=None):
    """A process preset of the printer: for the layer height (default 0.2 mm on a 0.4 nozzle) and the quality
    ("Standard", "High Quality", "Strength", ...; without one Standard, else the nearest the printer has). With a
    quality the printer has no preset for at all: None."""
    own = printer_processes(profiles, printer, machine)
    nz = _nozzle_suffix(printer)
    qualities = [quality] if quality else ["Standard", "Balanced Quality", "High Quality"]
    # Without a layer height half the nozzle: 0.20 mm on the 0.4 nozzle, 0.30 mm on the 0.6 one (Bambu's Standard)
    layer = layer or round(float(nz) / 2, 2)
    for lh in [layer]:
        for q in qualities:
            hit = [n for n in own if n.lower().startswith(f"{lh:.2f}mm {q} @".lower())]
            if hit:
                return hit[0]
    # No preset for that layer height: the same quality at the nearest layer height
    want = layer
    cands = [n for n in own if any(f" {q} @".lower() in n.lower() for q in qualities)]
    if not cands and not quality:
        cands = own
    def lh_of(n):
        m = re.match(r"(\d+(?:\.\d+)?)mm", n)
        return float(m.group(1)) if m else 0.2
    return min(cands, key=lambda n: abs(lh_of(n) - want)) if cands else None


def resolve_process(profiles, query, printer, machine, layer):
    """A process preset from its full name or a short one: "High Quality", "0.12mm High Quality", "Strength". A full name
    for another printer or nozzle ("0.20mm Standard @BBL P2S" for the 0.6 nozzle) gives the same quality for this one."""
    own = printer_processes(profiles, printer, machine) if machine else []
    if profiles.has("process", query) and (not own or query in own):
        return query
    m = re.match(r"\s*(\d+(?:\.\d+)?)\s*mm\s*(.*?)\s*$", query)
    lh, quality = (float(m.group(1)), m.group(2)) if m else (layer, query.strip())
    quality = re.sub(r"\s*@.*$", "", quality or "")  # "High Quality @BBL X1C" for another printer: the quality only
    return pick_process(profiles, printer, machine, lh, quality or None)


def _fits(profiles, name, printer):
    """The filament preset is made for the printer and its nozzle (compatible_printers; none listed: any)."""
    comp = (profiles.load("filament", name) or {}).get("compatible_printers") or []
    return not comp or printer in comp


def pick_filament(profiles, query, printer, machine):
    """Resolves a filament name or short name ("PETG HF", "Bambu PLA Basic") to a system preset made for the printer and
    its nozzle: "Bambu TPU 85A @BBL P2S" is only for the 0.6 mm nozzle, so on the 0.4 one there is none (None)."""
    short = _short_model(_printer_model(machine, printer))
    nz = _nozzle_suffix(printer)
    if profiles.has("filament", query):
        if _fits(profiles, query, printer):
            return query
        query = re.sub(r"\s*@.*$", "", query)  # the preset for another printer or nozzle: the same filament for this one
    base = query if query.lower().startswith(("bambu ", "generic ")) else f"Bambu {query}"
    for cand in (f"{base} @BBL {short} {nz} nozzle", f"{base} @BBL {short}", f"{base} @BBL {short} 0.4 nozzle"):
        if profiles.has("filament", cand) and _fits(profiles, cand, printer):
            return cand
    low = query.lower()
    hits = [n for n in profiles.names("filament") if f"@bbl {short}".lower() in n.lower() and low in n.lower()
            and _fits(profiles, n, printer)]
    hits.sort(key=len)
    return hits[0] if hits else None


def filament_nozzles(profiles, query, printer):
    """{nozzle: filament preset} for the nozzles of this printer model that the filament has a preset for."""
    out = {}
    for nz in NOZZLES:
        p = with_nozzle(printer, nz)
        m = profiles.load("machine", p)
        if m is not None:
            name = pick_filament(profiles, query, p, m)
            if name:
                out[nz] = name
    return out


def choose_nozzle(profiles, printer, fil_q, cfg):
    """The printer preset with the nozzle the filament needs. Returns (printer, warning or None).

    With "nozzle" in the settings that one. Otherwise the printer's own, except for fiber-filled engineering filaments
    (PAHT-CF, PA6-GF, PPA-CF ...: the 0.6 mm nozzle, as Bambu recommends) and filaments without a preset for that nozzle
    (TPU 85A: 0.6 mm and up, Sparkle or Wood: not 0.2 mm), which get the next nozzle they have one for. A different
    nozzle is a warning: the user has to fit it before printing."""
    cur = _nozzle_suffix(printer)
    have = filament_nozzles(profiles, fil_q, printer)
    if "nozzle" in cfg:
        nz = nozzle_text(cfg["nozzle"])
        if profiles.load("machine", with_nozzle(printer, nz)) is None:
            return printer, f"no printer preset {with_nozzle(printer, nz)!r}, using {printer!r}"
        if have and nz not in have:
            return with_nozzle(printer, nz), (f"{fil_q} has no preset for the {nz} mm nozzle of this printer (it has: "
                                              f"{', '.join(n + ' mm' for n in have)}), Bambu Studio may refuse it")
        return with_nozzle(printer, nz), None
    if not have:
        return printer, None  # the filament is not there at all: said later
    ftype = str((_as_list((profiles.load("filament", next(iter(have.values()))) or {}).get("filament_type")) or [""])[0])
    want = "0.6" if ftype.upper() in NOZZLE_06_TYPES and float(cur) < 0.6 else cur
    recommended = want != cur
    if want not in have:
        larger = [n for n in NOZZLES if float(n) >= float(want) and n in have]
        if not larger:
            return printer, None
        want = larger[0]
    if want == cur:
        return printer, None
    name = have[want]
    if recommended:
        why = f"as Bambu recommends for fiber-filled {ftype} (fewer clogs, less wear)"
        keep = f", or set \"nozzle\": {cur} in print-settings.json to keep the {cur} mm one"
    else:
        why = f"{name} has no preset for the {cur} mm nozzle"
        keep = ""
    return with_nozzle(printer, want), (f"the file is for the {want} mm nozzle, {why}: fit a {want} mm "
                                        f"{'hardened steel ' if recommended else ''}nozzle before printing{keep}")


def high_temp_filaments():
    """Filament types Bambu Studio treats as high-temperature, from its installation, else the copy above."""
    inst = find_install()
    try:
        data = json.loads((inst["resources"] / "info" / "filament_info.json").read_text(encoding="utf-8"))
        types = data["high_temp_filament"]
        if isinstance(types, list) and types:
            return {str(t).upper() for t in types}
    except Exception:
        pass
    return set(HIGH_TEMP_FILAMENTS)


def _on(v):
    return str((_as_list(v) or ["0"])[0]).lower() in ("1", "true")


def clumping_detection(out, machine, cfg, filament_names):
    """Turns on clumping detection (nozzle probing, `enable_wrapping_detection`) where Bambu Studio recommends it: a
    high-temperature filament (ABS, ASA, PC, PA ...) among the filaments, on a printer that can probe for it (P2S, H2D, H2S, H2C). Bambu
    Studio warns when slicing such a file without it. Returns a note for the agent, or None. The agent's own value in
    "settings" wins; nothing is turned on where Bambu Studio does not allow it (print by object, spiral vase) or
    without the prime tower it needs."""
    given = cfg.get("settings") or {}
    if "enable_wrapping_detection" in given or not machine or not str(machine.get("wrapping_detection_gcode") or "").strip():
        return None
    types = [str(t).upper() for t in _as_list(out.get("filament_type"))]
    hot = [i for i, t in enumerate(types) if t in high_temp_filaments()]
    if not hot or _on(out.get("enable_wrapping_detection")):
        return None
    names = filament_names or []
    who = (names[hot[0]] if hot[0] < len(names) else None) or types[hot[0]]
    if str((_as_list(out.get("print_sequence")) or [""])[0]) == "by object" or _on(out.get("spiral_mode")):
        return (f"Bambu Studio recommends clumping detection for {who}, but it does not work with print by object or "
                "spiral vase mode: left off")
    if "enable_prime_tower" in given and not _on(given["enable_prime_tower"]):
        return (f"Bambu Studio recommends clumping detection for {who}; it needs the prime tower, which the settings turn "
                "off: left off")
    out["enable_wrapping_detection"] = _vec("1", out.get("enable_wrapping_detection"))
    out["enable_prime_tower"] = _vec("1", out.get("enable_prime_tower"))
    return (f"clumping detection on, as Bambu Studio recommends for {who} (it probes the nozzle every few layers and "
            "uses the prime tower); \"enable_wrapping_detection\": 0 in print-settings.json turns it off")


# --- project_settings.config ---------------------------------------------------------------------------------------

def _vec(v, like, self_index=None):
    """A value for a setting that Bambu Studio stores as a list (per filament, per extruder variant of each filament,
    per extruder): a single value goes into every element, so all filaments and variants get it; a list with one value
    per filament is spread over the variants of each filament (self_index: filament_self_index as numbers). Any other
    list as given."""
    if isinstance(like, list) and not isinstance(v, list):
        return [_text(v)] * max(len(like), 1)
    if isinstance(v, list):
        vals = [_text(x) for x in v]
        if (isinstance(like, list) and self_index and len(like) == len(self_index) != len(vals)
                and len(vals) == max(self_index)):
            return [vals[i - 1] for i in self_index]
        return vals
    return _text(v)


def build_project_settings(cfg, profiles=None):
    """Returns (project_settings dict, warnings). The printer, process and filament presets are resolved from the
    installed Bambu Studio when there is one."""
    profiles = profiles or Profiles()
    warnings = []
    conf = _studio_conf()
    if not profiles.available:
        why = ("Bambu Studio was found but not its printer presets (start it once, it copies them to its data folder)"
               if find_install() else "Bambu Studio was not found (set SOMA_BAMBU_STUDIO to its program)")
        warnings.append(f"{why}; the file carries only the settings given, Bambu Studio fills in its defaults when it opens it")
    printer = cfg.get("printer") or conf.get("machine") or DEFAULT_PRINTER
    fil_qs = filament_queries(cfg)
    fil_q = fil_qs[0]  # filament 1 chooses the nozzle
    if profiles.available and profiles.load("machine", printer) is not None:
        printer, why = choose_nozzle(profiles, printer, fil_q, cfg)
        if why:
            warnings.append(why)
    elif "nozzle" in cfg:
        printer = with_nozzle(printer, nozzle_text(cfg["nozzle"]))
    machine = profiles.load("machine", printer) if profiles.available else None
    if profiles.available and machine is None:
        warnings.append(f"printer preset {printer!r} not found in Bambu Studio's profiles, using only the settings given")
    layer = (cfg.get("settings") or {}).get("layer_height")
    process_name = cfg.get("process") or (conf.get("process") if not layer and conf.get("machine") == printer else None)
    if profiles.available and process_name and not profiles.has("process", process_name):
        asked = process_name
        process_name = resolve_process(profiles, asked, printer, machine, layer)
        if not process_name:
            own = printer_processes(profiles, printer, machine)
            warnings.append(f"no process preset {asked!r} for {printer!r}, using the Standard one. It has: "
                            + ", ".join(own))
    if profiles.available and not process_name:
        process_name = pick_process(profiles, printer, machine, layer)
    process = profiles.load("process", process_name) if process_name and profiles.available else None
    if process_name and profiles.available and process is None:
        warnings.append(f"process preset {process_name!r} not found, using only the settings given")
    n = len(fil_qs)
    names, presets = [], []  # per filament: its preset name (None: not found) and the flattened preset
    for i, q in enumerate(fil_qs):
        name = pick_filament(profiles, q, printer, machine) if profiles.available else None
        if profiles.available and not name:
            if n == 1:
                warnings.append(f"filament preset {q!r} not found for {printer!r}, using only the filament type")
            else:
                # With several filaments every one needs a preset, or the per-filament settings do not line up
                name = pick_filament(profiles, DEFAULT_FILAMENT, printer, machine)
                warnings.append(f"filament {i + 1}: preset {q!r} not found for {printer!r}, using {name or DEFAULT_FILAMENT}")
        names.append(name)
        presets.append(profiles.load("filament", name) if name else None)
    filament_name, filament = names[0], presets[0]

    # Bambu Studio's own complete config (all ~600 settings) when it is installed: it refuses a project file that lacks
    # settings its presets rely on, and it lays out the settings of several filaments. Otherwise the presets alone.
    out = (profiles.studio_defaults(machine, process, presets) or {}) if machine else {}
    if machine and not out:
        warnings.append("could not run Bambu Studio to complete the settings, the file has only the preset values")
    origin = {}  # setting -> "printer" | "process" | "filament", for different_settings_to_system
    for kind, data in (("printer", machine), ("process", process), ("filament", _join_filaments(presets))):
        for k, v in (data or {}).items():
            if k not in _META:
                out.setdefault(k, v)
                origin[k] = kind
    out["from"] = "project"
    out["inherits"] = ""
    out["printer_settings_id"] = printer
    out["print_settings_id"] = process_name or ""
    out["filament_settings_id"] = [name or q for name, q in zip(names, fil_qs)]
    if machine:
        out["printer_model"] = _printer_model(machine, printer)
        for k in ("nozzle_diameter", "printer_variant"):
            if k in machine:
                out[k] = machine[k]
    if n == 1 and not filament:
        out["filament_type"] = [str(fil_q).split()[-1].upper() if " " in str(fil_q) else str(fil_q).upper()]
    _project_filaments(out, n, cfg.get("filament_color"))
    # Bambu Studio's default is the Cool Plate, which it refuses for PETG, ABS, ASA and others. The textured PEI plate
    # works for everything Bambu sells a filament for.
    out["curr_bed_type"] = cfg.get("bed_type") or DEFAULT_BED
    bad = check_value("curr_bed_type", out["curr_bed_type"])
    if bad:
        warnings.append(f"bed_type: {bad}")
    else:
        # A filament preset marks the plates it is not made for with a bed temperature of 0 (PETG on the Cool Plate):
        # Bambu Studio then refuses to slice, so say it now and name the plates that work for all filaments
        temp = lambda fil, plate: str((_as_list(fil.get(_PLATE_TEMP.get(plate, ""))) or ["?"])[0])
        known_fils = [(nm, f) for nm, f in zip(names, presets) if f]
        unfit = [nm for nm, f in known_fils if temp(f, out["curr_bed_type"]) == "0"]
        if unfit:
            ok = [p for p in _PLATE_TEMP if all(temp(f, p) not in ("0", "?") for _, f in known_fils)]
            warnings.append(f"{', '.join(dict.fromkeys(unfit))} {'is' if len(set(unfit)) == 1 else 'are'} not made for the "
                            f"{out['curr_bed_type']} (Bambu Studio will refuse to slice); set \"bed_type\" to one of: "
                            + (", ".join(ok) or "none fits all of these filaments"))

    changed = {"printer": [], "process": [], "filament": []}
    self_index = [int(i) for i in _as_list(out.get("filament_self_index")) if str(i).isdigit()]
    known = set(out)
    for k, v in (cfg.get("settings") or {}).items():
        if profiles.available and known and k not in known:
            warnings.append(f"setting {k!r} is not in the {printer!r} profiles, Bambu Studio may ignore it")
        bad = check_value(k, v)
        if bad:
            warnings.append(bad)
        elif k not in known and k not in reference() and not profiles.available:
            warnings.append(f"setting {k!r} is not a known Bambu Studio setting (soma bambu-settings {k})")
        out[k] = _vec(v, out.get(k), self_index)
        changed[origin.get(k, "process")].append(k)
    # After the agent's settings: print by object or spiral vase there rule it out
    note = clumping_detection(out, machine, cfg, names)
    if note:
        warnings.append(f"note: {note}")
        if note.startswith("clumping detection on"):
            changed["process"] += [k for k in ("enable_wrapping_detection", "enable_prime_tower")
                                   if k not in changed["process"] and (process or {}).get(k) != "1"]
    # Process, each filament, printer: the agent's filament settings apply to every filament
    out["different_settings_to_system"] = ([";".join(changed["process"])] + [";".join(changed["filament"])] * n
                                           + [";".join(changed["printer"])])
    return out, warnings


def _join_filaments(presets):
    """The settings of flattened filament presets as one project config, in Bambu Studio's layout: each list setting
    holds the lists of the filaments one after the other (per filament, or per extruder variant of each filament), and
    filament_self_index says which entries belong to which filament. Only used where Bambu Studio's command line did
    not lay them out itself."""
    presets = [p for p in presets if p]
    if not presets:
        return {}
    out = {}
    for k in dict.fromkeys(k for p in presets for k in p if k not in _META):
        vals = [p.get(k, next(q[k] for q in presets if k in q)) for p in presets]
        out[k] = [x for v in vals for x in _as_list(v)] if any(isinstance(v, list) for v in vals) else vals[0]
    out["filament_self_index"] = [str(i + 1) for i, p in enumerate(presets)
                                  for _ in (_as_list(p.get("filament_extruder_variant")) or [""])]
    return out


# Project settings Bambu Studio keeps one value per filament, and the value a new filament gets (None: the first
# filament's). Its command line leaves them at its defaults for one filament.
_PER_FILAMENT_PROJECT = {"filament_map": "1", "filament_map_2": "1", "filament_nozzle_map": None,
                         "filament_volume_map": None, "filament_diameter_map": None, "filament_is_mixed": "0",
                         "filament_mixed_components": "", "filament_mixed_sublayer_ratios": "",
                         "filament_mixed_gradient": "0", "filament_mixed_gradient_range": "",
                         "filament_mixed_gradient_curve": "", "filament_mixed_gradient_per_part": "0"}


def _project_filaments(out, n, colours=None):
    """Sizes the project-level settings for n filaments the way Bambu Studio saves them: colours, the filament maps,
    the purge volumes (an n x n matrix per nozzle), and the groups that have an entry for the process, each filament
    and the printer. A project whose groups are shorter than its filament list makes Bambu Studio read past their end
    and crash (inherits_group with 3 entries and 2 filaments)."""
    given = [colours] if isinstance(colours, str) else list(colours or [])
    first = (_as_list(out.get("filament_colour")) or ["#00AE42"])[0]
    out["filament_colour"] = [given[i] if i < len(given) else first if i == 0 else FILAMENT_COLOURS[(i - 1) % len(FILAMENT_COLOURS)]
                              for i in range(n)]
    out["filament_multi_colour"] = list(out["filament_colour"])
    out["filament_colour_type"] = ["1"] * n
    for k, fill in _PER_FILAMENT_PROJECT.items():
        v = out.get(k)
        if isinstance(v, list) and len(v) != n:
            head = v[0] if v else fill if fill is not None else ""
            out[k] = (v + [fill if fill is not None else head] * n)[:n]
    # Purge volumes: one vector pair per filament, a matrix per nozzle (flush_multiplier has one value per nozzle).
    # Between two filaments the sum of the pair, as Bambu Studio fills a filament it adds; it recalculates them from the
    # colours in its purge dialog.
    vec = [_text(float(x)) for x in _as_list(out.get("flush_volumes_vector"))[:2]] if out.get("flush_volumes_vector") else []
    vec = vec if len(vec) == 2 else ["140", "140"]
    nozzles = max(1, len(_as_list(out.get("flush_multiplier"))))
    purge = _text(float(vec[0]) + float(vec[1]))
    out["flush_volumes_vector"] = vec * n
    out["flush_volumes_matrix"] = ["0" if i == j else purge for _ in range(nozzles) for i in range(n) for j in range(n)]
    # [process, filament 1 .. n, printer]
    for k in ("inherits_group", "compatible_machine_expression_group"):
        g = out.get(k)
        if isinstance(g, list) and len(g) != n + 2:
            g = g or ["", ""]
            mid = (g[1:-1] + [""] * n)[:n] if len(g) > 2 else [""] * n
            out[k] = [g[0]] + mid + [g[-1] if len(g) > 1 else ""]
    g = out.get("compatible_process_expression_group")
    if isinstance(g, list) and len(g) != n:
        out["compatible_process_expression_group"] = (g + [""] * n)[:n]


# --- the 3MF -------------------------------------------------------------------------------------------------------

def _rotation(deg):
    ax, ay, az = (np.radians(a) for a in deg)
    cx, sx, cy, sy, cz, sz = np.cos(ax), np.sin(ax), np.cos(ay), np.sin(ay), np.cos(az), np.sin(az)
    rx = np.array([[1, 0, 0], [0, cx, -sx], [0, sx, cx]])
    ry = np.array([[cy, 0, sy], [0, 1, 0], [-sy, 0, cy]])
    rz = np.array([[cz, -sz, 0], [sz, cz, 0], [0, 0, 1]])
    return rz @ ry @ rx


def _merge(bodies):
    pos, tri, off = [], [], 0
    for b in bodies:
        pos.append(b["positions"])
        tri.append(b["triangles"] + off)
        off += len(b["positions"])
    return np.concatenate(pos), np.concatenate(tri)


def _num(v):
    s = f"{v:.6f}".rstrip("0").rstrip(".")
    return "0" if s in ("-0", "") else s


def bed_center(project):
    """Center of the printable area (x, y) in mm, or (128, 128) without one."""
    try:
        pts = [tuple(float(c) for c in p.split("x")) for p in project["printable_area"]]
        xs, ys = [p[0] for p in pts], [p[1] for p in pts]
        return (min(xs) + max(xs)) / 2, (min(ys) + max(ys)) / 2
    except Exception:
        return 128.0, 128.0


def _bed(project):
    """Printable area (x0, x1, y0, y1) and height of the printer in mm (height 0: unknown), 256 mm square without one."""
    try:
        area = [tuple(float(c) for c in p.split("x")) for p in project["printable_area"]]
        return (min(p[0] for p in area), max(p[0] for p in area), min(p[1] for p in area), max(p[1] for p in area),
                float(project.get("printable_height", 0) or 0))
    except Exception:
        return 0.0, 256.0, 0.0, 256.0, 0.0


def _plate_columns(count):
    """Columns of Bambu Studio's grid of plates (PartPlateList::compute_colum_count): about the square root."""
    value = math.sqrt(count)
    return int(round(value)) + (1 if value > round(value) else 0)


def plate_origin(index, count, width, depth):
    """Where Bambu Studio puts plate `index` (from 0) of `count` in its scene (PartPlateList::compute_origin): a grid,
    left to right, then rows towards -Y, a fifth of the plate between plates. Items on that plate are placed there."""
    cols = _plate_columns(count)
    row, col = divmod(index, cols)
    return col * width * (1 + PLATE_SPACING), -row * depth * (1 + PLATE_SPACING)


def _place(items, cfg, project, warnings):
    """Rotates each part as asked, stands it on the bed and arranges the parts in rows, on as many plates as they
    need. Returns [(name, positions, triangles, (x, y), plate)] with positions centered on x/y 0 and z from 0, (x, y)
    the item's place on its plate and plate its number from 0."""
    prepared = []
    for name, bodies in items:
        pos, tri = _merge(bodies)
        if cfg.get("rotate"):
            pos = pos @ _rotation(cfg["rotate"]).T
        lo, hi = pos.min(axis=0), pos.max(axis=0)
        pos = pos - np.array([(lo[0] + hi[0]) / 2, (lo[1] + hi[1]) / 2, lo[2]])
        prepared.append((name, pos, tri, hi - lo))
    x0, x1, y0, y1, bz = _bed(project)
    for name, _, _, size in prepared:
        if size[0] > x1 - x0 or size[1] > y1 - y0 or (bz and size[2] > bz):
            warnings.append(f"{name!r} ({size[0]:.1f} x {size[1]:.1f} x {size[2]:.1f} mm) does not fit the build volume "
                            f"({x1 - x0:.0f} x {y1 - y0:.0f}{f' x {bz:.0f}' if bz else ''} mm)"
                            + (": it gets a plate of its own, Bambu Studio will not slice that plate" if len(prepared) > 1 else ""))
    if len(prepared) == 1:
        return [(prepared[0][0], prepared[0][1], prepared[0][2], ((x0 + x1) / 2, (y0 + y1) / 2), 0)]
    # Rows from the bed's front edge, deepest parts first, PLATE_GAP between parts. Each part goes onto the first plate
    # with room for it (the end of its last row or a new row), otherwise onto a new plate. A part larger than the bed
    # gets a plate of its own (warned above)
    left, right, front, back = x0 + EDGE_MARGIN, x1 - EDGE_MARGIN + 1e-6, y0 + EDGE_MARGIN, y1 - EDGE_MARGIN + 1e-6
    order = sorted(range(len(prepared)), key=lambda i: (-prepared[i][3][1], -prepared[i][3][0]))
    plates, spots = [], {}  # per plate [x, y, row depth]: where its last row goes on
    for i in order:
        w, d = prepared[i][3][0], prepared[i][3][1]
        if left + w > right or front + d > back:
            # Larger than the bed: a plate of its own, closed for the others, so their plates still slice
            plates.append([math.inf, math.inf, 0.0])
            spots[i] = (len(plates) - 1, ((x0 + x1) / 2, (y0 + y1) / 2))
            continue
        for k, pl in enumerate(plates):
            x, y, row_d = pl
            if x + w <= right and y + d <= back:  # at the end of the last row
                break
            if y + row_d + PLATE_GAP + d <= back and left + w <= right:  # a new row
                pl[:] = [left, y + row_d + PLATE_GAP, 0.0]
                break
        else:
            plates.append([left, front, 0.0])
            k, pl = len(plates) - 1, plates[-1]
        x, y, row_d = pl
        spots[i] = (k, (x + w / 2, y + d / 2))
        pl[:] = [x + w + PLATE_GAP, y, max(row_d, d)]
    return [(n, p, t, spots[i][1], spots[i][0]) for i, (n, p, t, _) in enumerate(prepared)]


def plate_names(placed, count):
    """A name for each of `count` plates from the parts on it, in the order of the model: "Lid", "Lid, Hook" or
    "Lid, Hook +3" when the names get long, so the user tells the plates apart in Bambu Studio's plate list and the
    G-code. Only for several plates: one plate stays unnamed, as Bambu Studio leaves it."""
    if count < 2:
        return [""] * count
    names = []
    for k in range(count):
        parts = [p[0] for p in placed if p[4] == k]
        if not parts:
            names.append("")
            continue
        # A first name that is too long alone is cut, leaving room for the count of the others
        name = parts[0][:PLATE_NAME_MAX - (len(f" +{len(parts) - 1}") if len(parts) > 1 else 0)].rstrip()
        for i, part in enumerate(parts[1:], start=1):
            more = len(parts) - i - 1
            longer = f"{name}, {part}"
            if len(longer) + (len(f" +{more}") if more else 0) > PLATE_NAME_MAX:
                name += f" +{len(parts) - i}"
                break
            name = longer
        names.append(name)
    return names


def write_bambu_3mf(path, items, cfg=None, profiles=None, title=None, info=None):
    """Writes a Bambu Studio project: items is a list of (name, bodies), each part standing on the bed (rotated as
    asked), on one plate or, when they do not fit, on as many plates as they need, with the project settings and the
    per-object settings from cfg (see the module docstring). Returns warnings. info, a dict, receives what the file
    ended up with: "nozzle" (mm) and "filament_of" (part name -> its filament preset, or the name given)."""
    cfg = cfg or {}
    project, warnings = build_project_settings(cfg, profiles)
    placed = _place(items, cfg, project, warnings)
    count = max(p[4] for p in placed) + 1
    names = plate_names(placed, count)
    if count > 1:
        warnings.append(f"the {len(placed)} parts do not fit on one plate: they are on {count} plates "
                        "(Bambu Studio shows them side by side, \"Slice all\" slices every plate): "
                        + "; ".join(f"plate {k + 1} \"{n}\"" for k, n in enumerate(names)))
    x0, x1, y0, y1, _ = _bed(project)
    objects = cfg.get("objects") or {}
    title = title or (placed[0][0] if len(placed) == 1 else "SOMA plate")
    uid = lambda n: f"{n:08x}-{uuid.uuid4().hex[8:12]}-4{uuid.uuid4().hex[13:16]}-9{uuid.uuid4().hex[17:20]}-{uuid.uuid4().hex[20:32]}"
    ns = (f'{_NS} xmlns:p="http://schemas.microsoft.com/3dmanufacturing/production/2015/06" '
          'xmlns:BambuStudio="http://schemas.bambulab.com/package/2021" unit="millimeter" xml:lang="en-US" requiredextensions="p"')
    files, res, build, meta = {}, [], [], []
    inst = [[] for _ in range(count)]  # the instances of each plate
    fil_names = _as_list(project.get("filament_settings_id")) or [DEFAULT_FILAMENT]
    n_fil, used = len(fil_names), set()  # the filaments, and those a part prints with
    filament_of, infill_of = {}, []
    for n, (name, pos, tri, (px, py), plate) in enumerate(placed, start=1):
        # The 3MF places items in Bambu Studio's scene, where every plate has its own spot
        ox, oy = plate_origin(plate, count, x1 - x0, y1 - y0)
        px, py = px + ox, py + oy
        # Object ids are unique across all files of the package: the mesh is 2n-1, the object that places it 2n
        mid, oid, uidn = 2 * n - 1, 2 * n, n * 10
        verts = "".join(f'<vertex x="{_num(x)}" y="{_num(y)}" z="{_num(z)}"/>' for x, y, z in pos.tolist())
        tris = "".join(f'<triangle v1="{a}" v2="{b}" v3="{c}"/>' for a, b, c in tri.tolist())
        files[f"3D/Objects/object_{n}.model"] = (
            f'<?xml version="1.0" encoding="UTF-8"?>\n<model {ns}>\n'
            ' <metadata name="BambuStudio:3mfVersion">1</metadata>\n <resources>\n'
            f'  <object id="{mid}" p:UUID="{uid(uidn)}" type="model">\n   <mesh>\n    <vertices>{verts}</vertices>\n'
            f'    <triangles>{tris}</triangles>\n   </mesh>\n  </object>\n </resources>\n <build/>\n</model>\n')
        res.append(f'  <object id="{oid}" p:UUID="{uid(uidn + 1)}" type="model">\n   <components>\n'
                   f'    <component p:path="/3D/Objects/object_{n}.model" objectid="{mid}" p:UUID="{uid(uidn + 2)}" '
                   'transform="1 0 0 0 1 0 0 0 1 0 0 0"/>\n   </components>\n  </object>\n')
        build.append(f'  <item objectid="{oid}" p:UUID="{uid(uidn + 3)}" '
                     f'transform="1 0 0 0 1 0 0 0 1 {_num(px)} {_num(py)} 0" printable="1"/>\n')
        obj_cfg = dict(objects.get(name) or objects.get(name.replace(" ", "_")) or {})
        # The part's filament (1 .. the number of filaments): Bambu Studio's "extruder" of the object
        fil = part_filament(obj_cfg)
        obj_cfg.pop("filament", None)
        obj_cfg.pop("extruder", None)
        try:
            fil = int(fil) if fil is not None else 1
        except (TypeError, ValueError):
            fil = 0
        if not 1 <= fil <= n_fil:
            warnings.append(f"{name}: \"filament\" must be a number from 1 to {n_fil} (the filaments in \"filament\"), "
                            "using filament 1")
            fil = 1
        used.add(fil)
        filament_of[name] = fil_names[fil - 1]
        # The part's infill as it will print: its own settings over the project's
        infill_of.append((name, {k: obj_cfg.get(k, project.get(k)) for k in INFILL_KEYS}
                          | {"filament": fil_names[fil - 1], "process": project.get("print_settings_id")}))
        for k, v in obj_cfg.items():
            bad = check_value(k, v)
            if bad:
                warnings.append(f"{name}: {bad}")
            elif k not in reference() and k not in project:
                warnings.append(f"{name}: setting {k!r} is not a known Bambu Studio setting (soma bambu-settings {k})")
        extra = "".join(f'\n  <metadata key="{k}" value={quoteattr(_text(v))}/>' for k, v in obj_cfg.items())
        # The part's id is the id of its mesh in the object file: Bambu Studio finds a part's own settings by it
        meta.append(f' <object id="{oid}">\n  <metadata key="name" value={quoteattr(name)}/>\n'
                    f'  <metadata key="extruder" value="{fil}"/>{extra}\n  <metadata face_count="{len(tri)}"/>\n'
                    f'  <part id="{mid}" subtype="normal_part">\n   <metadata key="name" value={quoteattr(name)}/>\n'
                    '   <metadata key="matrix" value="1 0 0 0 0 1 0 0 0 0 1 0 0 0 0 1"/>\n'
                    '   <metadata key="source_object_id" value="0"/>\n   <metadata key="source_volume_id" value="0"/>\n'
                    f'   <mesh_stat face_count="{len(tri)}" edges_fixed="0" degenerate_facets="0" facets_removed="0" '
                    'facets_reversed="0" backwards_edges="0"/>\n  </part>\n </object>\n')
        inst[plate].append(f'  <model_instance>\n   <metadata key="object_id" value="{oid}"/>\n'
                    f'   <metadata key="instance_id" value="0"/>\n   <metadata key="identify_id" value="{n}"/>\n'
                    '  </model_instance>\n')
    unknown = [k for k in objects if k not in {p[0] for p in placed} | {p[0].replace(" ", "_") for p in placed}]
    if unknown and len(placed) > 1:
        warnings.append(f"\"objects\" in the settings names no part in this file: {', '.join(unknown)}")
    from . import infill
    warnings += infill.check(infill_of)
    idle = [f"{i} ({fil_names[i - 1]})" for i in range(1, n_fil + 1) if i not in used]
    if idle and len(placed) > 1:
        warnings.append(f"no part prints with filament {', '.join(idle)}: give parts \"filament\": <number> under \"objects\"")
    # With several filaments each plate maps them to the printer's extruders, as Bambu Studio saves it (all on extruder
    # 1 of a single-extruder printer; Bambu Studio regroups them on a printer with two)
    fil_maps = ('  <metadata key="filament_map_mode" value="Auto For Flush"/>\n'
                f'  <metadata key="filament_maps" value="{" ".join(["1"] * n_fil)}"/>\n') if n_fil > 1 else ""
    files["3D/3dmodel.model"] = (
        f'<?xml version="1.0" encoding="UTF-8"?>\n<model {ns}>\n'
        # Bambu Studio only reads project_settings.config from files whose Application starts with
        # "BambuStudio-"; the real producer is named separately
        f' <metadata name="Application">BambuStudio-{STUDIO_VERSION}</metadata>\n'
        ' <metadata name="Generator">SOMA</metadata>\n'
        ' <metadata name="BambuStudio:3mfVersion">1</metadata>\n'
        f' <metadata name="Title">{_xml(title)}</metadata>\n <resources>\n{"".join(res)} </resources>\n'
        f' <build p:UUID="{uid(4)}">\n{"".join(build)} </build>\n</model>\n')
    files["Metadata/model_settings.config"] = (
        '<?xml version="1.0" encoding="UTF-8"?>\n<config>\n' + "".join(meta) + "".join(
            f' <plate>\n  <metadata key="plater_id" value="{k + 1}"/>\n  <metadata key="plater_name" value={quoteattr(names[k])}/>\n'
            '  <metadata key="locked" value="false"/>\n' + fil_maps + "".join(inst[k]) + ' </plate>\n' for k in range(count))
        + '</config>\n')
    files["Metadata/project_settings.config"] = json.dumps(project, indent=4, ensure_ascii=False)
    files["[Content_Types].xml"] = (
        '<?xml version="1.0" encoding="UTF-8"?>\n<Types xmlns="http://schemas.openxmlformats.org/package/2006/content-types">\n'
        ' <Default Extension="rels" ContentType="application/vnd.openxmlformats-package.relationships+xml"/>\n'
        ' <Default Extension="model" ContentType="application/vnd.ms-package.3dmanufacturing-3dmodel+xml"/>\n'
        ' <Default Extension="png" ContentType="image/png"/>\n</Types>')
    files["_rels/.rels"] = (
        '<?xml version="1.0" encoding="UTF-8"?>\n<Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships">\n'
        ' <Relationship Target="/3D/3dmodel.model" Id="rel-1" Type="http://schemas.microsoft.com/3dmanufacturing/2013/01/3dmodel"/>\n'
        '</Relationships>')
    files["3D/_rels/3dmodel.model.rels"] = (
        '<?xml version="1.0" encoding="UTF-8"?>\n<Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships">\n'
        + "".join(f' <Relationship Target="/3D/Objects/object_{n}.model" Id="rel-{n}" '
                 'Type="http://schemas.microsoft.com/3dmanufacturing/2013/01/3dmodel"/>\n' for n in range(1, len(placed) + 1))
        + '</Relationships>')
    if info is not None:
        nz = str((_as_list(project.get("nozzle_diameter")) or [""])[0])
        try:
            info["nozzle"] = float(nz)
        except ValueError:
            info["nozzle"] = float(_nozzle_suffix(str(project.get("printer_settings_id") or "")))
        info["filament_of"] = filament_of
    with zipfile.ZipFile(path, "w", zipfile.ZIP_DEFLATED) as z:
        for fname in ("[Content_Types].xml", "_rels/.rels", "3D/3dmodel.model", "3D/_rels/3dmodel.model.rels"):
            z.writestr(fname, files.pop(fname))
        for fname, text in files.items():
            z.writestr(fname, text)
    return warnings


def _xml(s):
    return s.replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;")
