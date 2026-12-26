#!/usr/bin/env python3
"""List a fighter's VANILLA motions with cancel_frame (FAF) and intangibility frames (xlu_start / xlu_end).
Usage:  python3 show_motions.py mario '^escape_air'        (regex optional; fighter = internal name)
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
    cur, vals = None, {}
    def flush():
        if cur and pat.search(cur) and vals:
            print(f"{cur:38s} cancel_frame={vals.get('cancel_frame','-'):>3}  xlu_start={vals.get('xlu_start','-'):>3}  xlu_end={vals.get('xlu_end','-'):>3}")
    for l in y.read_text().splitlines():
        m = re.match(r"^  (\w+):\s*$", l)
        if m: flush(); cur, vals = m.group(1), {}; continue
        m = re.match(r"^      (cancel_frame|xlu_start|xlu_end): (\d+)", l)
        if m: vals[m.group(1)] = m.group(2)
    flush()
