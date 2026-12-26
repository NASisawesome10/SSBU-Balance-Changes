#!/usr/bin/env python3
"""Patch values in the game-wide param files under fighter/common/param/ (common, battle_object, fighter_param_motion, ...).

   python3 scripts/build_common.py [spec.txt]        (default: patches/param/common.txt next to scripts/)
spec lines (# comments ok):
   [battle_object]                      switch to that file (default [common]); each file is read from YOUR vanilla copy
   <field> <value> [expect <old>]       change the one occurrence of <field>; SKIPPED if the vanilla value != expect,
                                        or if the name occurs more than once in the file
   * <field> <value>                    change EVERY occurrence (e.g. one per fighter); entries equal to -1 ("unused") are skipped
   * <field> = <expression>             same, but computed per entry from that entry's own fields. `old` is the current value;
                                        other names are fields of the same entry; ceil/floor/min/max are available.
                                        e.g.  * landing_frame_escape_air_slide = ceil(old / 2)
Values are written in place (file layout never changes) into the mod folder; prints old -> new for each edit.
Env: VANILLA_DIR (~/vanilla)  OUT_DIR (~/OpenSmash/mods/SSBU Balance Changes)
"""
import math, os, re, sys
from collections import Counter
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parent))
import build_param as bp

home = Path.home()
VAN = Path(os.environ.get("VANILLA_DIR", home / "vanilla"))
OUT = Path(os.environ.get("OUT_DIR", home / "OpenSmash/mods/SSBU Balance Changes"))
ROOT = Path(__file__).resolve().parent.parent
spec = Path(sys.argv[1]) if len(sys.argv) > 1 else ROOT / "patches/param/common.txt"

files, edits, problems = {}, Counter(), []
def load(name):
    if name not in files:
        src = VAN / f"fighter/common/param/{name}.prc"
        if not src.exists(): sys.exit(f"ERROR: vanilla file missing: {src}")
        files[name] = bp.Prc(src.read_bytes())
    return files[name]

cur = "common"
for ln, raw in enumerate(spec.read_text().splitlines(), 1):
    line = raw.split("#", 1)[0].strip()
    if not line: continue
    if line.startswith("[") and line.endswith("]"): cur = line[1:-1]; continue
    p = line.split(); prc = load(cur); where = f"{spec.name}:{ln}"
    m = re.match(r"^\*\s*(\w+)\s*=\s*(.+)$", line)
    if m:                                                    # per-entry formula
        field, expr = m.groups(); fh = bp.hash40(field)
        names = set(re.findall(r"[A-Za-z_]\w*", expr)) - {"old", "ceil", "floor", "min", "max"}
        hs = {n: bp.hash40(n) for n in names}
        structs = [f for _, f in prc.structs() if fh in f]
        if not structs: problems.append(f"{where}: '{field}' not found in {cur}.prc"); continue
        changes, skipped, example = Counter(), 0, None
        for f in structs:
            old = prc.get(f[fh])[1]
            if old == -1 or any(h not in f or prc.get(f[h])[1] == -1 for h in hs.values()): skipped += 1; continue
            env = {"old": old, "ceil": math.ceil, "floor": math.floor, "min": min, "max": max,
                   **{n: prc.get(f[h])[1] for n, h in hs.items()}}
            new = eval(expr, {"__builtins__": {}}, env)
            if prc.d[f[fh]] != 8: new = int(new)             # integer fields stay integers
            prc.put(f[fh], str(new)); edits[cur] += 1
            changes[f"{new - old:+g}"] += 1; example = example or (old, new)
        print(f"  [{cur}] {field} = {expr}\n      on {sum(changes.values())} entries (skipped {skipped}); first entry {example[0]:g} -> {example[1]:g}; change per entry: {dict(changes.most_common(6))}")
        continue
    if p[0] == "*":
        if len(p) != 3: sys.exit(f"ERROR: {where}: expected '* <field> <value>'")
        fh = bp.hash40(p[1]); offs = [f[fh] for _, f in prc.structs() if fh in f]
        if not offs: problems.append(f"{where}: '{p[1]}' not found in {cur}.prc"); continue
        olds, skipped = Counter(), 0
        for o in offs:
            v = prc.get(o)[1]
            if v == -1: skipped += 1; continue
            olds[f"{v:g}"] += 1; prc.put(o, p[2])
        edits[cur] += sum(olds.values())
        print(f"  [{cur}] {p[1]} -> {p[2]} on {sum(olds.values())} entries (skipped {skipped} unused = -1); was: {dict(olds.most_common(8))}")
        continue
    exp = None
    if len(p) == 4 and p[2] == "expect": exp = float(p[3]); p = p[:2]
    if len(p) != 2: sys.exit(f"ERROR: {where}: expected '<field> <value> [expect <old>]'")
    fh = bp.hash40(p[0]); offs = [f[fh] for _, f in prc.structs() if fh in f]
    if not offs: problems.append(f"{where}: '{p[0]}' not found in {cur}.prc"); continue
    if len(offs) > 1: problems.append(f"{where}: '{p[0]}' appears {len(offs)} times in {cur}.prc: use '* {p[0]} {p[1]}' or a more specific field"); continue
    old = prc.get(offs[0])[1]
    if exp is not None and abs(old - exp) > 1e-4:
        problems.append(f"{where}: SKIPPED {p[0]}: vanilla is {old:g}, expected {exp:g}")
        print(f"  [{cur}] {p[0]}  {old:g}  -- SKIPPED (expected {exp:g})"); continue
    prc.put(offs[0], p[1]); edits[cur] += 1
    print(f"  [{cur}] {p[0]}  {old:g} -> {p[1]}")

for name, prc in files.items():
    if edits[name]:
        dst = OUT / f"fighter/common/param/{name}.prc"; dst.parent.mkdir(parents=True, exist_ok=True)
        dst.write_bytes(bytes(prc.d)); print(f"built {name}.prc ({edits[name]} edits) -> {dst}")
for q in problems: print(" !", q)
