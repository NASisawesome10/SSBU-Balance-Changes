#!/usr/bin/env python3
"""Search a PRC param file by parameter name and/or value, with names resolved from ParamLabels.csv.

  python3 prc_find.py FILE.prc --name precede --name escape_air
  python3 prc_find.py FILE.prc --value 0.17                    # every param equal to 0.17
  python3 prc_find.py FILE.prc --value 0.8 --name guard        # ...whose path contains "guard"
  python3 prc_find.py FILE.prc --name landing_frame_escape --max 12

Labels:  curl -sLo ~/smash-tools/ParamLabels.csv https://raw.githubusercontent.com/ultimate-research/param-labels/master/ParamLabels.csv
(--labels PATH to use another location).  Prints:  path | type | value   and, for repeated entries, the list index.
"""
import argparse, os, struct, sys
from collections import Counter
from pathlib import Path

ap = argparse.ArgumentParser()
ap.add_argument("file"); ap.add_argument("--name", action="append", default=[])
ap.add_argument("--value", type=float); ap.add_argument("--tol", type=float, default=1e-4)
ap.add_argument("--labels", default=str(Path.home() / "smash-tools/ParamLabels.csv"))
ap.add_argument("--max", type=int, default=60, help="max lines to print (default 60)")
ap.add_argument("--skip-empty", action="store_true", help="print nothing when there are no matches")
a = ap.parse_args()

labels = {}
if os.path.exists(a.labels):
    for line in open(a.labels, encoding="utf8", errors="ignore"):
        p = line.rstrip("\n").split(",", 1)
        if len(p) == 2 and p[0].lower().startswith("0x"):
            try: labels[int(p[0], 16)] = p[1]
            except ValueError: pass
else: print(f"(no labels at {a.labels}: names will show as hashes)", file=sys.stderr)

d = Path(a.file).read_bytes()
assert d[:8] == b"paracobn", "not a PRC file"
hs, rs = struct.unpack_from("<II", d, 8)
hashes = [struct.unpack_from("<I", d, 16 + i * 8)[0] | (d[16 + i * 8 + 4] << 32) for i in range(hs // 8)]
refbase = 16 + hs; base = refbase + rs
name = lambda h: labels.get(h, "0x%x" % h)
FMT = {2: "<b", 3: "<B", 4: "<h", 5: "<H", 6: "<i", 7: "<I", 8: "<f"}
TYPES = {1: "bool", 2: "i8", 3: "u8", 4: "i16", 5: "u16", 6: "i32", 7: "u32", 8: "f32", 9: "hash", 10: "str"}

def walk(off, path):
    t = d[off]
    if t == 1: yield path, "bool", d[off + 1]
    elif t in FMT: yield path, TYPES[t], struct.unpack_from(FMT[t], d, off + 1)[0]
    elif t == 9: yield path, "hash", name(hashes[struct.unpack_from("<I", d, off + 1)[0]])
    elif t == 10:
        o = struct.unpack_from("<I", d, off + 1)[0]; e = d.index(b"\0", refbase + o)
        yield path, "str", d[refbase + o:e].decode(errors="replace")
    elif t == 11:
        n = struct.unpack_from("<I", d, off + 1)[0]
        for k in range(n):
            yield from walk(off + struct.unpack_from("<I", d, off + 5 + 4 * k)[0], path + [f"[{k}]"])
    elif t == 12:
        n, ro = struct.unpack_from("<II", d, off + 1)
        for k in range(n):
            hi, o = struct.unpack_from("<II", d, refbase + ro + 8 * k)
            yield from walk(off + o, path + [name(hashes[hi])])

hits, total = [], 0
for path, ty, val in walk(base, []):
    total += 1
    text = "/".join(path)
    if a.name and not any(n.lower() in text.lower() for n in a.name): continue
    if a.value is not None:
        try:
            if abs(float(val) - a.value) > a.tol: continue
        except (TypeError, ValueError): continue
    hits.append((text, ty, val))
if not hits and a.skip_empty: sys.exit(0)
print(f"{len(hits)} of {total} values match")
for text, ty, val in hits[:a.max]:
    v = round(val, 5) if isinstance(val, float) else val
    print(f"  {text} | {ty} | {v}")
if len(hits) > a.max: print(f"  ... {len(hits) - a.max} more (use --max N or narrow the search)")
if hits and a.name:                        # how many different values does the first matching name take?
    leaf = hits[0][0].split("/")[-1]
    same = Counter(str(round(v, 5) if isinstance(v, float) else v) for t, _, v in hits if t.split("/")[-1] == leaf)
    if len(same) > 1: print(f"\nvalues of '{leaf}' across entries: {dict(same.most_common(8))}")
