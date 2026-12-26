#!/usr/bin/env python3
"""Build motion_list.bin files from plain-text edit lists.

Per fighter, patches/motion/<fighter>.generated.txt is applied first, then <fighter>.txt (yours, wins).
Line format:   [?]<motion> <field> <value> [expect <old>]        (# comments ok)
  fields: cancel_frame xlu_start xlu_end no_stop_intp (inside `extra`) | blend_frames (top level)
  '?'      = optional motion: skipped quietly if this fighter has no such motion
  expect N = the value the README says it WAS. Vanilla == N: set the new value.  Vanilla differs by exactly 1
             (README counted total frames vs FAF): apply the README's CHANGE as a delta.  Otherwise: SKIP and report.
Reads each fighter's VANILLA motion_list.bin (extract_vanilla.sh), changes only the listed values and
writes c00..c07 into the mod folder.  yamlist round-trips byte-for-byte, so nothing else changes.

Env: VANILLA_DIR (~/vanilla)  OUT_DIR (~/OpenSmash/mods/SSBU Balance Changes)
     LABELS (~/smash-tools/Labels.txt)  YAMLIST (yamlist)
Run:  python3 scripts/build_motion.py [fighter ...]      (no arguments = every fighter with patches)
"""
import os, re, shutil, subprocess, sys, tempfile
from collections import defaultdict
from pathlib import Path

home = Path.home()
VAN = Path(os.environ.get("VANILLA_DIR", home / "vanilla"))
OUT = Path(os.environ.get("OUT_DIR", home / "OpenSmash/mods/SSBU Balance Changes"))
LABELS = os.environ.get("LABELS", str(home / "smash-tools/Labels.txt"))
YAMLIST = os.environ.get("YAMLIST") or shutil.which("yamlist") or str(home / ".cargo/bin/yamlist")
ROOT = Path(__file__).resolve().parent.parent
EXTRA = {"cancel_frame", "xlu_start", "xlu_end", "no_stop_intp"}
TOP = {"blend_frames"}
problems = []

def run(*args):
    subprocess.run([YAMLIST, "-l", LABELS, *args], check=True)

def find(lines, motion, field):
    start = next((i for i, l in enumerate(lines) if l.rstrip() == f"  {motion}:"), None)
    if start is None: return None, "motion"
    end = next((i for i in range(start + 1, len(lines)) if re.match(r"^  \S", lines[i])), len(lines))
    indent = "      " if field in EXTRA else "    "
    pat = re.compile(rf"^{indent}{field}: (.*)$")
    for i in range(start, end):
        m = pat.match(lines[i].rstrip("\n"))
        if m: return (i, indent, m.group(1)), None
    return None, "field"

def parse(path):
    out = []
    for n, raw in enumerate(path.read_text().splitlines(), 1):
        line = raw.split("#", 1)[0].strip()
        if not line: continue
        p = line.split()
        opt = p[0].startswith("?"); p[0] = p[0].lstrip("?")
        exp = None
        if len(p) == 5 and p[3] == "expect": exp = p[4]; p = p[:3]
        if len(p) != 3 or p[1] not in EXTRA | TOP:
            sys.exit(f"ERROR: {path.name}:{n}: expected '[?]<motion> <field> <value> [expect N]'")
        out.append((p[0], p[1], p[2], exp, opt, f"{path.name}:{n}"))
    return out

def build(fighter, specs):
    src = VAN / f"fighter/{fighter}/motion/body/c00/motion_list.bin"
    if not src.exists():
        problems.append(f"{fighter}: vanilla file missing ({src}) -- run scripts/extract_vanilla.sh"); return
    edits = [e for s in specs for e in parse(s)]
    with tempfile.TemporaryDirectory() as td:
        y, b = Path(td) / "m.yml", Path(td) / "m.bin"
        run("-o", str(y), "disasm", str(src))
        lines = y.read_text().splitlines(keepends=True)
        done = 0
        for motion, field, value, exp, opt, where in edits:
            hit, why = find(lines, motion, field)
            if hit is None:
                if not opt: problems.append(f"{fighter}: {where}: {why} '{motion}.{field}' not found in vanilla file")
                continue
            i, indent, old = hit
            final, note = value, ""
            if exp is not None and re.fullmatch(r"-?\d+", old) and re.fullmatch(r"-?\d+", exp):
                o, e = int(old), int(exp)
                if o == e: pass
                elif abs(o - e) == 1:                      # README counts total frames / FAF differently here
                    final = str(o + (int(value) - e))
                    note = f"   (vanilla is {old}, README said {exp}: applied the README's change of {int(value)-e:+d} as a delta)"
                else:
                    problems.append(f"{fighter}: {where}: SKIPPED {motion}.{field}: vanilla is {old}, README says {exp} "
                                    f"(wrong move mapping or stale README?)")
                    print(f"  {fighter}: {motion}.{field}  {old}  -- SKIPPED (README said {exp})")
                    continue
            lines[i] = f"{indent}{field}: {final}\n"; done += 1
            print(f"  {fighter}: {motion}.{field}  {old} -> {final}{note}")
        y.write_text("".join(lines))
        run("-o", str(b), "asm", str(y))
        for c in range(8):
            dst = OUT / f"fighter/{fighter}/motion/body/c0{c}"
            dst.mkdir(parents=True, exist_ok=True)
            shutil.copyfile(b, dst / "motion_list.bin")
    print(f"built {fighter} ({done} edits) -> c00..c07")

groups = defaultdict(list)
for s in sorted((ROOT / "patches/motion").glob("*.txt")):
    groups[s.name.split(".")[0]].append(s)
for f in groups:                                   # generated first, hand-written last (wins)
    groups[f].sort(key=lambda p: (p.name.count(".") < 2, p.name))  # 2 dots = generated -> False -> first
want = sys.argv[1:] or sorted(groups)
for f in want:
    if f not in groups: sys.exit(f"no patch files for '{f}'")
    build(f, groups[f])
if problems:
    print(f"\n{len(problems)} thing(s) to look at:")
    for p in problems: print(" -", p)
