"""Builds python/soma/data/bambu_settings.json from Bambu Studio's PrintConfig.cpp (AGPL-3.0, compatible with SOMA's GPL-3.0,
see THIRD_PARTY_NOTICES.md): every setting with its label, category, tooltip, type, allowed values, range and default.
soma uses it to check the settings an agent writes into print-settings.json and to answer `soma bambu-settings`.

    python python/scripts/gen_bambu_settings.py [PrintConfig.cpp]

Without an argument the file is downloaded from the master branch of github.com/bambulab/BambuStudio.
"""
import json
import re
import sys
import urllib.request
from pathlib import Path

URL = "https://raw.githubusercontent.com/bambulab/BambuStudio/master/src/libslic3r/PrintConfig.cpp"
OUT = Path(__file__).resolve().parent.parent / "soma" / "data" / "bambu_settings.json"

DEF = re.compile(r'def\s*=\s*this->add(?:_nullable)?\(\s*"([^"]+)"\s*,\s*(co\w+)\s*\)\s*;')
STR = re.compile(r'"((?:[^"\\]|\\.)*)"')


def c_text(expr):
    """The text of one or several adjacent C string literals inside L(...) / _L(...) / u8(...)."""
    return "".join(m.group(1) for m in STR.finditer(expr)).replace('\\"', '"').replace("\\n", "\n").replace("\\\\", "\\")


def field(block, name):
    """The right-hand side of `def->name = ...;` (may span lines) or None."""
    m = re.search(r"def->" + name + r"\s*=\s*(.*?);\s*(?=\n\s*(?:def|//|$)|\n\s*\n)", block, re.S)
    if not m:
        m = re.search(r"def->" + name + r"\s*=\s*(.*?);", block, re.S)
    return m.group(1) if m else None


def number(expr):
    try:
        return float(expr.strip().rstrip("fF"))
    except Exception:
        return None


def main():
    src = Path(sys.argv[1]).read_text(encoding="utf-8", errors="replace") if len(sys.argv) > 1 else \
        urllib.request.urlopen(URL, timeout=60).read().decode("utf-8", "replace")
    matches = list(DEF.finditer(src))
    # Named definitions (`def_top_fill_pattern = def = this->add("top_surface_pattern", ...)`) other settings copy from
    named = {v: k for v, k in re.findall(r'(\w+)\s*=\s*def\s*=\s*this->add(?:_nullable)?\(\s*"([^"]+)"', src)}
    copies = {}
    out = {}
    for i, m in enumerate(matches):
        key, typ = m.group(1), m.group(2)
        block = src[m.end(): matches[i + 1].start() if i + 1 < len(matches) else m.end() + 4000]
        e = {"type": typ[2:]}
        for f in ("label", "category", "tooltip", "sidetext"):
            v = field(block, f)
            if v and STR.search(v):
                e[f] = c_text(v)
        for f in ("min", "max"):
            v = field(block, f)
            n = number(v) if v else None
            if n is not None:
                e[f] = n
        # Choices are added one by one (push_back or emplace_back) or copied from another setting's definition
        # (`def->enum_values = def_top_fill_pattern->enum_values;`), resolved after all settings are read
        vals = [c_text(x) for x in re.findall(r"def->enum_values\.(?:push|emplace)_back\(\s*(.*?)\s*\);", block, re.S)]
        if vals:
            e["values"] = vals
            labels = [c_text(x) for x in re.findall(r"def->enum_labels\.(?:push|emplace)_back\(\s*(.*?)\s*\);", block, re.S)]
            if len(labels) == len(vals):
                e["value_labels"] = labels
        else:
            c = re.search(r"def->enum_values\s*=\s*(\w+)->enum_values\s*;", block)
            if c:
                copies[key] = c.group(1)
        d = re.search(r"def->set_default_value\(\s*new\s+ConfigOption(\w+)(?:\(([^;]*?)\))?\s*\)\s*;", block, re.S)
        if d and d.group(2) is not None:
            raw = d.group(2).strip()
            e["default"] = c_text(raw) if STR.search(raw) else raw
        if "label" in e or "tooltip" in e:
            out[key] = e
    for key, var in copies.items():
        src_e = out.get(named.get(var, ""))
        if key in out and src_e and src_e.get("values"):
            out[key]["values"] = src_e["values"]
            if src_e.get("value_labels"):
                out[key]["value_labels"] = src_e["value_labels"]
    missing = [k for k, e in out.items() if e["type"] in ("Enum", "Enums") and not e.get("values")]
    if missing:
        print(f"note: no allowed values found for {', '.join(missing)}")
    out = dict(sorted(out.items()))
    out = {"_source": {"from": "src/libslic3r/PrintConfig.cpp, master branch of " + URL.split("/master")[0].replace("raw.githubusercontent.com", "github.com"),
                       "license": "AGPL-3.0, Copyright Bambu Lab and contributors (see the repository for the full notices)"}, **out}
    OUT.parent.mkdir(parents=True, exist_ok=True)
    OUT.write_text(json.dumps(out, indent=1, ensure_ascii=False) + "\n", encoding="utf-8", newline="\n")
    print(f"{len(out)} settings -> {OUT} ({OUT.stat().st_size // 1024} kB)")


if __name__ == "__main__":
    main()
