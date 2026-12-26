#!/usr/bin/env python3
"""Suggest which motion a flagged README row means, by matching its FAF number to your vanilla files.

For each FAF row in patches/review.md (specials, qualified moves, ranges, ...), finds the motions in that
fighter's VANILLA motion_list.bin whose cancel_frame equals the README's "old" number (or is off by one).
Writes patches/suggestions.md with a ready-to-copy patch line per candidate.  Nothing is applied: you copy the
right line into patches/motion/<fighter>.txt.  Rows with no candidate are script/status-driven (not a
cancel_frame) and stay for the Rust side.   Landing-lag rows are skipped (they live in vl.prc, a different tool).

Run after readme_to_patches.py and extract_vanilla.sh:   python3 scripts/suggest_motions.py
Env: VANILLA_DIR (~/vanilla)  LABELS (~/smash-tools/Labels.txt)  YAMLIST (yamlist)
"""
import ast, os, re, shutil, subprocess, sys, tempfile
from pathlib import Path

home = Path.home()
VAN = Path(os.environ.get("VANILLA_DIR", home / "vanilla"))
LABELS = os.environ.get("LABELS", str(home / "smash-tools/Labels.txt"))
YAMLIST = os.environ.get("YAMLIST") or shutil.which("yamlist") or str(home / ".cargo/bin/yamlist")
ROOT = Path(__file__).resolve().parent.parent

src = (ROOT / "scripts/readme_to_patches.py").read_text()
FIGHTERS = ast.literal_eval(re.search(r"FIGHTERS = (\{.*?\})\n", src, re.S).group(1))

cache = {}
def motions(fighter):
    if fighter in cache: return cache[fighter]
    f = VAN / f"fighter/{fighter}/motion/body/c00/motion_list.bin"
    if not f.exists(): cache[fighter] = None; return None
    with tempfile.TemporaryDirectory() as td:
        y = Path(td) / "m.yml"
        subprocess.run([YAMLIST, "-l", LABELS, "-o", str(y), "disasm", str(f)], check=True)
        out, cur = {}, None
        for l in y.read_text().splitlines():
            m = re.match(r"^  (\w+):\s*$", l)
            if m: cur = m.group(1); continue
            m = re.match(r"^      cancel_frame: (\d+)", l)
            if m and cur: out[cur] = int(m.group(1))
    cache[fighter] = out; return out

SECTIONS = ("Special moves", "Qualified moves", "Other", "Ranges", "Jab rows")
rows, sec = [], ""
for line in (ROOT / "patches/review.md").read_text(encoding="utf8").splitlines():
    if line.startswith("## "): sec = line[3:]
    elif line.startswith("- ") and sec.startswith(SECTIONS): rows.append((sec, line[2:]))

out = ["# Motion suggestions (matched by FAF value against your vanilla files)\n",
       "Copy the line you believe into patches/motion/<fighter>.txt. `cancel_frame` exact matches are listed first.\n"]
hit = miss = 0
for sec, text in rows:
    fname, move, change = [x.strip() for x in text.split("|", 2)]
    m = re.match(r"^FAF\s*([\d/\-\s]+?)\s*(?:→|->)\s*([\d/\-\s]+?)(?:\s*\(.*\))?\s*$", change)
    if not m or fname not in FIGHTERS:
        out.append(f"## {text}\n- not a plain FAF row (landing lag / other): handle by hand\n"); continue
    olds = re.findall(r"\d+", m.group(1)); news = re.findall(r"\d+", m.group(2))
    if len(olds) != len(news): out.append(f"## {text}\n- old/new value counts differ: handle by hand\n"); continue
    out.append(f"## {text}")
    for fighter in FIGHTERS[fname].split():
        mm = motions(fighter)
        if mm is None: out.append(f"- {fighter}: vanilla file missing (run extract_vanilla.sh)"); continue
        for o, n in zip(olds, news):
            o_i = int(o)
            slot = re.search(r"\[(Neutral|Side|Up|Down) Spe", move)           # e.g. "[Neutral Special]" -> special_n / special_air_n
            key = {"Neutral": "n", "Side": "s", "Up": "hi", "Down": "lw"}[slot.group(1)] if slot else None
            ok = (lambda k: re.match(rf"special(_air)?_{key}(_|$)", k)) if key else (lambda k: re.match(r"(attack|special|catch|throw|appeal)", k))
            cands = sorted(((abs(v - o_i), k, v) for k, v in mm.items() if abs(v - o_i) <= 1 and ok(k)))
            if not cands:
                out.append(f"- {fighter}: no motion has cancel_frame {o} (±1): likely driven by the script/status, not motion_list"); miss += 1
            for d, k, v in cands[:10]:
                out.append(f"- {fighter}: `{k} cancel_frame {n} expect {o}`   (vanilla {v}{' exact' if d == 0 else ', off by one'})"); hit += 1
    out.append("")
(ROOT / "patches/suggestions.md").write_text("\n".join(out) + "\n", encoding="utf8")
print(f"{len(rows)} flagged rows examined: {hit} candidate lines, {miss} values with no candidate -> patches/suggestions.md")
