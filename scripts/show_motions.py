#!/usr/bin/env python3
"""List a fighter's vanilla motions with their cancel_frame, filtered by a regex.
Usage:  python3 scripts/show_motions.py roy '^special_(air_)?n'      (regex optional)
Env:    VANILLA_DIR (~/vanilla)  LABELS (~/smash-tools/Labels.txt)  YAMLIST
"""
import os, re, shutil, subprocess, sys, tempfile
from pathlib import Path
home = Path.home()
VAN = Path(os.environ.get("VANILLA_DIR", home / "vanilla"))
LABELS = os.environ.get("LABELS", str(home / "smash-tools/Labels.txt"))
YAMLIST = os.environ.get("YAMLIST") or shutil.which("yamlist") or str(home / ".cargo/bin/yamlist")
if len(sys.argv) < 2: sys.exit(__doc__)
fighter, pat = sys.argv[1], re.compile(sys.argv[2] if len(sys.argv) > 2 else ".")
f = VAN / f"fighter/{fighter}/motion/body/c00/motion_list.bin"
if not f.exists(): sys.exit(f"missing {f} -- run: bash scripts/extract_vanilla.sh {fighter}")
with tempfile.TemporaryDirectory() as td:
    y = Path(td) / "m.yml"
    subprocess.run([YAMLIST, "-l", LABELS, "-o", str(y), "disasm", str(f)], check=True)
    cur = None
    for l in y.read_text().splitlines():
        m = re.match(r"^  (\w+):\s*$", l)
        if m: cur = m.group(1); continue
        m = re.match(r"^      cancel_frame: (\d+)", l)
        if m and cur and pat.search(cur): print(f"{cur:40s} {m.group(1)}")
