#!/usr/bin/env python3
"""Show exactly what differs between your VANILLA files and your BUILT mod folder (nothing is changed).

   python3 scripts/verify_mod.py              # shared param files + every motion_list.bin found in the mod folder
   python3 scripts/verify_mod.py --motion kirby ike      # only those fighters' motion lists
Env: VANILLA_DIR (~/vanilla)  MOD_DIR (~/OpenSmash/mods/SSBU Balance Changes)  LABELS (~/smash-tools/Labels.txt)
     PARAM_LABELS (~/smash-tools/ParamLabels.csv)  YAMLIST
PRC files (fighter/common/param/*.prc): values grouped by parameter name with counts and examples.
motion_list.bin: per fighter, every motion whose cancel_frame / xlu_start / xlu_end / blend_frames changed.
"""
import os, re, shutil, struct, subprocess, sys, tempfile
from collections import Counter, defaultdict
from pathlib import Path

home = Path.home()
VAN = Path(os.environ.get("VANILLA_DIR", home / "vanilla"))
MOD = Path(os.environ.get("MOD_DIR", home / "OpenSmash/mods/SSBU Balance Changes"))
LABELS = os.environ.get("LABELS", str(home / "smash-tools/Labels.txt"))
PLABELS = os.environ.get("PARAM_LABELS", str(home / "smash-tools/ParamLabels.csv"))
YAMLIST = os.environ.get("YAMLIST") or shutil.which("yamlist") or str(home / ".cargo/bin/yamlist")

labels = {}
if os.path.exists(PLABELS):
    for line in open(PLABELS, encoding="utf8", errors="ignore"):
        p = line.rstrip("\n").split(",", 1)
        if len(p) == 2 and p[0].lower().startswith("0x"):
            try: labels[int(p[0], 16)] = p[1]
            except ValueError: pass
FMT = {2: "<b", 3: "<B", 4: "<h", 5: "<H", 6: "<i", 7: "<I", 8: "<f"}

def leaves(path):
    d = Path(path).read_bytes(); assert d[:8] == b"paracobn", f"{path}: not a PRC"
    hs, rs = struct.unpack_from("<II", d, 8)
    hashes = [struct.unpack_from("<I", d, 16 + i * 8)[0] | (d[16 + i * 8 + 4] << 32) for i in range(hs // 8)]
    refbase = 16 + hs; base = refbase + rs
    nm = lambda h: labels.get(h, "0x%x" % h)
    def walk(off, pth):
        t = d[off]
        if t == 1: yield tuple(pth), d[off + 1]
        elif t in FMT: yield tuple(pth), round(struct.unpack_from(FMT[t], d, off + 1)[0], 5)
        elif t == 9: yield tuple(pth), nm(hashes[struct.unpack_from("<I", d, off + 1)[0]])
        elif t == 11:
            for k in range(struct.unpack_from("<I", d, off + 1)[0]):
                yield from walk(off + struct.unpack_from("<I", d, off + 5 + 4 * k)[0], pth + [f"[{k}]"])
        elif t == 12:
            n, ro = struct.unpack_from("<II", d, off + 1)
            for k in range(n):
                hi, o = struct.unpack_from("<II", d, refbase + ro + 8 * k)
                yield from walk(off + o, pth + [nm(hashes[hi])])
    return dict(walk(base, []))

def verify_prc():
    mdir = MOD / "fighter/common/param"
    files = sorted(mdir.glob("*.prc")) if mdir.is_dir() else []
    if not files: print("(no shared param files in the mod folder)"); return
    for mf in files:
        vf = VAN / "fighter/common/param" / mf.name
        if not vf.exists(): print(f"{mf.name}: no vanilla copy at {vf} (extract it with arc.py)"); continue
        a, b = leaves(vf), leaves(mf)
        diff = [(k, a.get(k), b.get(k)) for k in sorted(set(a) | set(b)) if a.get(k) != b.get(k)]
        print(f"\n== {mf.name}: {len(diff)} values differ from vanilla (of {len(a)})")
        groups = defaultdict(list)
        for k, o, n in diff: groups[k[-1]].append((k, o, n))
        for name, items in sorted(groups.items()):
            olds = Counter(str(o) for _, o, _ in items); news = Counter(str(n) for _, _, n in items)
            ex = items[0]
            where = ("/".join(ex[0][:-1]) + ": ") if len(ex[0]) > 1 else ""
            print(f"  {name}: {len(items)} entr{'y' if len(items) == 1 else 'ies'}   first: {where}{ex[1]} -> {ex[2]}"
                  + (f"   was {dict(olds.most_common(5))}  now {dict(news.most_common(3))}" if len(items) > 1 else ""))

def motions(path):
    with tempfile.TemporaryDirectory() as td:
        y = Path(td) / "m.yml"
        subprocess.run([YAMLIST, "-l", LABELS, "-o", str(y), "disasm", str(path)], check=True)
        out, cur = {}, None
        for l in y.read_text().splitlines():
            m = re.match(r"^  (\w+):\s*$", l)
            if m: cur = m.group(1); out[cur] = {}; continue
            m = re.match(r"^      (cancel_frame|xlu_start|xlu_end): (\d+)", l) or re.match(r"^    (blend_frames): (\d+)", l)
            if m and cur: out[cur][m.group(1)] = int(m.group(2))
    return out

def verify_motion(only):
    base = MOD / "fighter"
    names = sorted(p.name for p in base.iterdir() if p.is_dir() and p.name != "common") if base.is_dir() else []
    total = 0
    for f in names:
        if only and f not in only: continue
        mf = base / f / "motion/body/c00/motion_list.bin"; vf = VAN / f"fighter/{f}/motion/body/c00/motion_list.bin"
        if not mf.exists(): continue
        if not vf.exists(): print(f"{f}: no vanilla motion list (bash scripts/extract_vanilla.sh {f})"); continue
        a, b = motions(vf), motions(mf)
        diffs = [f"{m}.{k} {a[m].get(k)} -> {b[m].get(k)}" for m in b for k in b[m] if m in a and a[m].get(k) != b[m].get(k)]
        total += len(diffs)
        print(f"{f}: {len(diffs)} changed" + ("  " + "; ".join(diffs[:12]) + (" ..." if len(diffs) > 12 else "") if diffs else "  (identical to vanilla)"))
    print(f"\nmotion lists: {total} changed values in total")

if __name__ == "__main__":
    args = sys.argv[1:]
    if args[:1] == ["--motion"]: verify_motion(set(args[1:]))
    else: verify_prc(); print("\n== motion lists (cancel_frame / xlu / blend)"); verify_motion(set())
