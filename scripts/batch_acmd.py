#!/usr/bin/env python3
"""Run readme_to_acmd.py for every character whose slot is still commented out in src/lib.rs.

  python3 scripts/batch_acmd.py                 # generate modules + a summary table (lib.rs untouched)
  python3 scripts/batch_acmd.py --enable        # ...and uncomment `mod X;` / `X::install();` for each module made
  python3 scripts/batch_acmd.py wolf cloud      # only these (internal names)
Existing modules are never overwritten.  Reports land in patches/acmd_<fighter>_report.md.
"""
import argparse, ast, re, subprocess, sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
ap = argparse.ArgumentParser()
ap.add_argument("only", nargs="*"); ap.add_argument("--enable", action="store_true")
ap.add_argument("--src", default=str(ROOT / "src")); ap.add_argument("--dump", default=str(Path.home() / "smash-tools/dumped-scripts"))
ap.add_argument("--readme", default=str(ROOT / "README.md"))
a = ap.parse_args()

gen = (ROOT / "scripts/readme_to_patches.py").read_text()
FIGHTERS = ast.literal_eval(re.search(r"FIGHTERS = (\{.*?\})\n", gen, re.S).group(1))
known = {v for v in FIGHTERS.values() if " " not in v}
ALIAS = {"reflect": "reflet", "kazuya": "demon"}      # lib.rs placeholder name -> the game's internal name
lib = Path(a.src) / "lib.rs"
text = lib.read_text(encoding="utf8", errors="surrogateescape")
placeholders = re.findall(r"^\s*//\s*mod\s+(\w+);", text, re.M)
todo = [p for p in placeholders if (not a.only or p in a.only or ALIAS.get(p) in a.only)]
print(f"{len(placeholders)} commented-out slots in lib.rs; processing {len(todo)}\n")

made, rows = [], []
renamed = {}
for ph in todo:
    f = ALIAS.get(ph, ph); renamed[f] = ph
    if (Path(a.src) / f / "mod.rs").exists(): rows.append((f, "module already exists", "")); continue
    if f not in known: rows.append((f, "no README mapping (name differs?)", "")); continue
    r = subprocess.run([sys.executable, str(ROOT / "scripts/readme_to_acmd.py"), f, "--src", a.src, "--dump", a.dump,
                        "--readme", a.readme], capture_output=True, text=True)
    out = (r.stdout.strip().splitlines() or [""])[0]
    if r.returncode != 0: rows.append((f, "FAILED", (r.stderr.strip().splitlines() or ["?"])[-1][:90])); continue
    if (Path(a.src) / f / "mod.rs").exists(): made.append(f)
    rows.append((f, out.split(": ", 1)[-1] if ": " in out else out, "module written" if f in made else "nothing to apply"))
w = max(len(r[0]) for r in rows) if rows else 8
for f, summary, note in rows: print(f"{f:<{w}}  {summary}   {note}")

if a.enable and made:
    for f in made:
        ph = renamed[f]                      # replaces the placeholder line (which may use a different name)
        text = re.sub(rf"^(\s*)//\s*mod\s+{ph};", rf"\1mod {f};", text, flags=re.M)
        text = re.sub(rf"^(\s*)//\s*{ph}::install\(\);", rf"\1{f}::install();", text, flags=re.M)
    lib.write_text(text, encoding="utf8", errors="surrogateescape")
    print(f"\nenabled {len(made)} modules in lib.rs: {' '.join(made)}")
elif made:
    print(f"\n{len(made)} modules written but NOT enabled; rerun with --enable (or uncomment by hand): {' '.join(made)}")
