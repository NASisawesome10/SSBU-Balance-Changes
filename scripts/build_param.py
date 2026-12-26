#!/usr/bin/env python3
"""Patch values in fighter/common/param/fighter_param.prc (shared by all fighters).

patches/param/fighter_param.generated.txt is applied first, then fighter_param.txt (yours, wins).
One edit per line:   <fighter> <field> <value> [expect <old>]     (# comments ok)
   e.g.   kirby landing_attack_air_frame_lw 12 expect 16
expect = the value the README says it WAS: equal -> set; off by exactly 1 -> apply the change as a delta; else SKIP and report.

Reads YOUR vanilla fighter_param.prc, overwrites only the listed values in place (the PRC layout
never changes), and writes the result into the mod folder.  Prints old -> new for every edit.

Env: VANILLA_DIR (~/vanilla)   OUT_DIR (~/OpenSmash/mods/SSBU Balance Changes)
Extract the vanilla file once with:
  cd ~/OpenSmash && deps/venv/bin/python tools/arc.py get fighter/common/param/fighter_param.prc \
      --out ~/vanilla/fighter/common/param
"""
import os, struct, sys, zlib
from pathlib import Path

home = Path.home()
VAN = Path(os.environ.get("VANILLA_DIR", home / "vanilla"))
OUT = Path(os.environ.get("OUT_DIR", home / "OpenSmash/mods/SSBU Balance Changes"))
ROOT = Path(__file__).resolve().parent.parent
REL = "fighter/common/param/fighter_param.prc"

def hash40(s):
    b = s.encode(); return zlib.crc32(b) | (len(b) << 32)

FMT = {2: "<b", 3: "<B", 4: "<h", 5: "<H", 6: "<i", 7: "<I", 8: "<f"}

class Prc:
    def __init__(self, data):
        assert data[:8] == b"paracobn", "not a PRC file"
        hs, rs = struct.unpack_from("<II", data, 8)
        self.d = bytearray(data)
        self.hashes = [struct.unpack_from("<I", data, 16 + i * 8)[0] | (data[16 + i * 8 + 4] << 32)
                       for i in range(hs // 8)]
        self.refbase = 16 + hs
        self.base = self.refbase + rs

    def structs(self, off=None):
        """yield (struct_offset, {field_hash40: value_offset}) for every struct, recursively"""
        off = self.base if off is None else off
        t = self.d[off]
        if t == 12:
            n, ro = struct.unpack_from("<II", self.d, off + 1)
            fields = {}
            for k in range(n):
                hi, o = struct.unpack_from("<II", self.d, self.refbase + ro + 8 * k)
                fields[self.hashes[hi]] = off + o
            yield off, fields
            for v in fields.values():
                yield from self.structs(v)
        elif t == 11:
            n = struct.unpack_from("<I", self.d, off + 1)[0]
            for k in range(n):
                yield from self.structs(off + struct.unpack_from("<I", self.d, off + 5 + 4 * k)[0])

    def hash_value(self, off):            # a type-9 value -> its hash40
        return self.hashes[struct.unpack_from("<I", self.d, off + 1)[0]]

    def get(self, off):
        t = self.d[off]
        return t, struct.unpack_from(FMT[t], self.d, off + 1)[0]

    def put(self, off, text):
        t = self.d[off]
        if t not in FMT: sys.exit(f"ERROR: unsupported value type {t}")
        v = float(text) if t == 8 else int(text)
        struct.pack_into(FMT[t], self.d, off + 1, v)

def locate(prc, fighter, field):
    kind, fh = hash40("fighter_kind"), hash40(field)
    want = hash40(f"fighter_kind_{fighter}")
    for _, fields in prc.structs():
        if kind in fields and prc.d[fields[kind]] == 9 and prc.hash_value(fields[kind]) == want:
            if fh not in fields: return None, f"field '{field}' not in {fighter}'s entry"
            return fields[fh], None
    return None, f"no entry for fighter_kind_{fighter}"

def main():
    src = VAN / REL
    if not src.exists(): sys.exit(f"ERROR: vanilla file missing: {src}")
    prc = Prc(src.read_bytes())
    n, problems = 0, []
    for name in ("fighter_param.generated.txt", "fighter_param.txt"):
        spec = ROOT / "patches/param" / name
        if not spec.exists(): continue
        for ln, raw in enumerate(spec.read_text().splitlines(), 1):
            line = raw.split("#", 1)[0].strip()
            if not line: continue
            p = line.split(); exp = None
            if len(p) == 5 and p[3] == "expect": exp = float(p[4]); p = p[:3]
            if len(p) != 3: sys.exit(f"ERROR: {name}:{ln}: expected '<fighter> <field> <value> [expect N]'")
            off, err = locate(prc, p[0], p[1])
            if err: problems.append(f"{name}:{ln}: {err}"); continue
            old = prc.get(off)[1]; value = float(p[2]); final, note = value, ""
            if exp is not None:
                if abs(old - exp) < 1e-4: pass
                elif abs(abs(old - exp) - 1) < 1e-4:
                    final = old + (value - exp)
                    note = f"   (vanilla is {old:g}, README said {exp:g}: applied the README's change of {value-exp:+g} as a delta)"
                else:
                    problems.append(f"{name}:{ln}: SKIPPED {p[0]}.{p[1]}: vanilla is {old:g}, README says {exp:g}")
                    print(f"  {p[0]}.{p[1]}  {old:g}  -- SKIPPED (README said {exp:g})"); continue
            prc.put(off, str(final))
            print(f"  {p[0]}.{p[1]}  {old:g} -> {final:g}{note}"); n += 1
    dst = OUT / REL
    dst.parent.mkdir(parents=True, exist_ok=True)
    dst.write_bytes(bytes(prc.d))
    print(f"built fighter_param.prc ({n} edits) -> {dst}")
    if problems:
        print(f"\n{len(problems)} thing(s) to look at:")
        for q in problems: print(" -", q)

if __name__ == "__main__":
    main()
