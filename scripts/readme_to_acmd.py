#!/usr/bin/env python3
"""Port README hitbox rows onto VANILLA scripts from WuBoytH/SSBU-Dumped-Scripts and emit a plugin module.

  python3 scripts/readme_to_acmd.py ike            (internal name or README name, e.g. "Ike")
  options: --dump DIR (default ~/smash-tools/dumped-scripts)  --readme README.md  --src src  --force

For each README row of the fighter that looks like   Damage|Angle|KBG|BKB|FKB|Size  <old> -> <new>
on a normal/tilt/smash/aerial/grab/throw, it finds the move's vanilla game script, finds the hitbox call(s)
(ATTACK / ATTACK_ABS / CATCH) whose ID matches the row's "(ID n)" and whose value equals <old>, and changes
ONLY that argument.  If no hitbox has the README's <old> value, nothing is changed and the row is reported.
Early/Mid/Late = first/middle/last matching call in the script.  Writes src/<fighter>/mod.rs (never overwrites
an existing module without --force) plus patches/acmd_<fighter>_report.md.

Not handled (listed in the report, never guessed): specials, 'Active a-b -> c-d' frame changes, "(Hit n)" rows that
match several hitboxes, non-numeric rows, FAF/landing lag (those are the motion/param patches).
"""
import argparse, ast, difflib, re, sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
ap = argparse.ArgumentParser()
ap.add_argument("fighter"); ap.add_argument("--dump", default=str(Path.home() / "smash-tools/dumped-scripts"))
ap.add_argument("--readme", default=str(ROOT / "README.md")); ap.add_argument("--src", default=str(ROOT / "src"))
ap.add_argument("--force", action="store_true")
a = ap.parse_args()

gen = (ROOT / "scripts/readme_to_patches.py").read_text()
FIGHTERS = ast.literal_eval(re.search(r"FIGHTERS = (\{.*?\})\n", gen, re.S).group(1))
by_internal = {v: k for k, v in FIGHTERS.items() if " " not in v}
if a.fighter in FIGHTERS and " " not in FIGHTERS[a.fighter]: name, internal = a.fighter, FIGHTERS[a.fighter]
elif a.fighter.lower() in by_internal: internal = a.fighter.lower(); name = by_internal[internal]
else: sys.exit(f"unknown fighter '{a.fighter}' (multi-agent fighters like Ice Climbers aren't supported yet)")

SCRIPTS = {  # README move -> vanilla game script names (extra variants are used only if they exist)
 "Jab": ["game_attack11"], "Jab 1": ["game_attack11"], "Jab 2": ["game_attack12"], "Jab 3": ["game_attack13"],
 "Dash Attack": ["game_attackdash"], "Up Tilt": ["game_attackhi3"], "Down Tilt": ["game_attacklw3"],
 "Side Tilt": ["game_attacks3", "game_attacks3hi", "game_attacks3lw"],
 "Forward Tilt": ["game_attacks3", "game_attacks3hi", "game_attacks3lw"],
 "Side Smash": ["game_attacks4", "game_attacks4hi", "game_attacks4lw"],
 "Forward Smash": ["game_attacks4", "game_attacks4hi", "game_attacks4lw"],
 "Up Smash": ["game_attackhi4"], "Down Smash": ["game_attacklw4"],
 "Neutral Air Attack": ["game_attackairn"], "Forward Air Attack": ["game_attackairf"],
 "Back Air Attack": ["game_attackairb"], "Up Air Attack": ["game_attackairhi"], "Down Air Attack": ["game_attackairlw"],
 "Grab": ["game_catch"], "Dash Grab": ["game_catchdash"], "Pivot Grab": ["game_catchturn"],
 "Forward Throw": ["game_throwf"], "Back Throw": ["game_throwb"], "Up Throw": ["game_throwhi"], "Down Throw": ["game_throwlw"]}
# argument index (agent = 0) of each field, per macro
ARGS = {"ATTACK": dict(id=1, Damage=4, Angle=5, KBG=6, FKB=7, BKB=8, Size=9),
        "ATTACK_ABS": dict(id=2, Damage=3, Angle=4, KBG=5, FKB=6, BKB=7),
        "CATCH": dict(id=1, Size=3)}
INTF = {"Angle", "KBG", "FKB", "BKB"}
ROW = re.compile(r"^(Damage|Angle|KBG|BKB|FKB|Size)\s+(-?[\d.]+)\s*[%°]?\s*(?:→|->)\s*(-?[\d.]+)\s*[%°]?\s*$")

# ---------- text helpers ----------
def match_close(s, i, open_ch="(", close_ch=")"):
    """index of the bracket closing the one at s[i]; skips strings (with escapes) and // comments"""
    depth, j, n = 0, i, len(s)
    while j < n:
        ch = s[j]
        if ch == '"':
            j += 1
            while j < n and s[j] != '"':
                j += 2 if s[j] == "\\" else 1
        elif ch == "/" and s[j:j + 2] == "//":
            while j < n and s[j] != "\n": j += 1
        elif ch == open_ch: depth += 1
        elif ch == close_ch:
            depth -= 1
            if depth == 0: return j
        j += 1
    raise ValueError("unbalanced")

def split_args(s):
    out, depth, cur, j, n = [], 0, "", 0, len(s)
    while j < n:
        ch = s[j]
        if ch == '"':
            k = j + 1
            while k < n and s[k] != '"': k += 2 if s[k] == "\\" else 1
            cur += s[j:k + 1]; j = k + 1; continue
        if ch in "([{": depth += 1
        elif ch in ")]}": depth -= 1
        if ch == "," and depth == 0: out.append(cur); cur = ""
        else: cur += ch
        j += 1
    out.append(cur); return out

def load_scripts(agent_dir):
    idx = {}
    for f in sorted(agent_dir.glob("*.txt")):
        t = f.read_text(encoding="utf8", errors="replace")
        for m in re.finditer(r'unsafe extern "C" fn (game_\w+)\(agent: &mut L2CAgentBase\) \{', t):
            end = match_close(t, m.end() - 1, "{", "}")
            idx[m.group(1)] = t[m.start():end + 1]
    return idx

def calls(body):
    res = []
    for m in re.finditer(r"macros::(ATTACK_ABS|ATTACK|CATCH)\(", body):
        op = m.end() - 1; cl = match_close(body, op)
        res.append(dict(macro=m.group(1), start=op + 1, end=cl, args=split_args(body[op + 1:cl])))
    return res

# ---------- README rows ----------
rows = []
for line in Path(a.readme).read_text(encoding="utf8").splitlines():
    if line.startswith("|") and not line.startswith("| ---") and not line.startswith("| Fighter"):
        c = [re.sub(r"<br\s*/?>", " / ", x.strip()) for x in line.strip().strip("|").split("|")]
        if len(c) >= 3 and c[0] == name: rows.append((c[1], c[2]))

agent_dir = Path(a.dump) / "smashline" / internal / internal
if not agent_dir.is_dir(): sys.exit(f"dump folder missing: {agent_dir}  (git clone --depth 1 https://github.com/WuBoytH/SSBU-Dumped-Scripts {a.dump})")
scripts = load_scripts(agent_dir)
orig, work = {}, {}
applied, problems, skipped = [], [], []

for move, change in rows:
    text = f"{move} | {change}"
    if re.search(r"\bFAF\b|Landing Lag|Autocancel", move + " " + change, re.I):
        skipped.append(f"{text}   (timing: handled by the motion/param patches)"); continue
    base = re.sub(r"\s*\(.*\)\s*$", "", move).strip(); qual = move[len(base):]
    m = ROW.match(change)
    if "[" in move or base not in SCRIPTS: skipped.append(f"{text}   (special/unknown move: not handled yet)"); continue
    if not m: skipped.append(f"{text}   (not a plain numeric change: frames/ranges/text)"); continue
    field, old, new = m.groups()
    ids = [int(x) for x in re.findall(r"ID\s*(\d+)", qual)]
    early, late, mid = (re.search(w, qual, re.I) for w in ("early", "late", "mid"))
    hm = re.search(r"Hit\s*(\d+)", qual); hitn = int(hm.group(1)) if hm else None
    hit = re.search(r"Multi|Final|Successful|Critical|Limit|Weak|Strong", qual, re.I)
    if field in INTF and "." in new: problems.append(f"{text}: '{new}' is not a whole number"); continue
    n_changed = 0
    for sname in SCRIPTS[base]:
        if sname not in scripts: continue
        body = work.get(sname, scripts[sname]); orig.setdefault(sname, scripts[sname])
        allc = [c for c in calls(body) if field in ARGS[c["macro"]]]
        cid = lambda c: int(c["args"][ARGS[c["macro"]]["id"]].strip())
        cval = lambda c: float(c["args"][ARGS[c["macro"]][field]].strip())
        def pick(occ):                                    # which occurrence(s) of one ID: Hit n / Early / Late / Mid
            if len(occ) > 1:
                if hitn: return occ[hitn - 1:hitn]
                if early: return occ[:1]
                if late: return occ[-1:]
                if mid: return occ[len(occ) // 2:len(occ) // 2 + 1]
            return occ
        if ids: sel = [c for i in ids for c in pick([x for x in allc if cid(x) == i])]
        else:
            sel = [c for c in allc if abs(cval(c) - float(old)) < 1e-6]
            sel = pick(sel) if (early or late or mid) else sel
        cands = sorted((c for c in sel if abs(cval(c) - float(old)) < 1e-6), key=lambda c: c["start"])
        wrong = [c for c in sel if abs(cval(c) - float(old)) >= 1e-6]
        if wrong and sname == SCRIPTS[base][0]:
            problems.append(f"{text}: {sname}: ID " + ",".join(str(cid(c)) for c in wrong) + f" has {field} " +
                            ",".join(c["args"][ARGS[c["macro"]][field]].strip() for c in wrong) + f", not {old}: left unchanged")
        if not cands:
            if not sel and sname == SCRIPTS[base][0]:
                problems.append(f"{text}: {sname} has no hitbox" + (f" with ID {ids}" if ids else f" with {field} == {old}"))
            continue
        if not ids and hit and len(cands) > 1:
            problems.append(f"{text}: '{qual.strip()}' matches {len(cands)} hitboxes in {sname}; give an ID or Early/Late"); continue
        newtxt = new if (field in INTF or "." in new) else new + ".0"
        for c in reversed(cands):                       # edit back to front so offsets stay valid
            idx = ARGS[c["macro"]]; old_arg = c["args"][idx[field]]
            c["args"][idx[field]] = re.match(r"\s*", old_arg).group(0) + newtxt
            body = body[:c["start"]] + ",".join(c["args"]) + body[c["end"]:]
        # re-scan offsets are invalid after an edit, but each row re-calls calls(body) so that is fine
        work[sname] = body; n_changed += len(cands)
        idl = ",".join(c["args"][ARGS[c["macro"]]["id"]].strip() for c in cands)
        applied.append(f"{text}: {sname} {field} {old} -> {new} on {len(cands)} hitbox(es) [ID {idl}]")
    if n_changed == 0 and not any(text in p for p in problems): problems.append(f"{text}: no matching script/hitbox")

# ---------- write module + report ----------
edited = {s: b for s, b in work.items() if b != orig[s]}
out = ROOT / "patches" / f"acmd_{internal}_report.md"; out.parent.mkdir(exist_ok=True)
rep = [f"# {name} ({internal}): README -> vanilla script edits\n", f"## Applied ({len(applied)})"] + [f"- {x}" for x in applied]
rep += [f"\n## Needs a human ({len(problems)})"] + [f"- {x}" for x in problems]
rep += [f"\n## Not handled here ({len(skipped)})"] + [f"- {x}" for x in skipped]
rep += ["\n## Exact text changes vs the vanilla dump"]
for s, b in edited.items():
    d = [l for l in difflib.unified_diff(orig[s].splitlines(), b.splitlines(), lineterm="", n=0) if l[:1] in "+-" and l[:3] not in ("+++", "---")]
    rep += [f"### {s}", "```diff"] + [l[:200] + (" ..." if len(l) > 200 else "") for l in d] + ["```"]
out.write_text("\n".join(rep) + "\n", encoding="utf8")

mod = Path(a.src) / internal / "mod.rs"
if edited:
    if mod.exists() and not a.force: sys.exit(f"{mod} already exists (your ported module) -- not overwritten; use --force")
    mod.parent.mkdir(parents=True, exist_ok=True)
    code = ["// Generated by scripts/readme_to_acmd.py from README.md + WuBoytH/SSBU-Dumped-Scripts -- review before use.",
            "use smash::{lua2cpp::*, phx::*, app::{sv_animcmd::*, lua_bind::*, *}, lib::{lua_const::*, L2CValue}};",
            "use smash_script::*;", ""]
    for s, b in edited.items():
        b = b.replace("singletons::FighterCutInManager()", "FIGHTER_CUTIN_MANAGER_ADDR")   # this project's smash_script has no `singletons`
        code += [b.replace(f"fn {s}(", f"fn {internal}_{s}(", 1), ""]
    body_all = "\n".join(code)
    if "FIGHTER_CUTIN_MANAGER_ADDR" in body_all: code.insert(3, "use crate::FIGHTER_CUTIN_MANAGER_ADDR;")
    for other in sorted(set(re.findall(r"singletons::\w+", body_all))):
        print(f"WARNING: {other} is not available in this project's smash_script; fix by hand in {mod}")
    code += ["pub fn install() {", f'    smashline::Agent::new("{internal}")']
    code += [f'        .game_acmd("{s}", {internal}_{s}, smashline::Priority::Default)' for s in edited]
    code += ["        .install();", "}", ""]
    mod.write_text("\n".join(code), encoding="utf8")
print(f"{name}: {len(applied)} edits applied, {len(problems)} need a human, {len(skipped)} not handled here")
print(f"report: {out}")
if edited: print(f"module: {mod}\nadd to src/lib.rs:   mod {internal};   and in main():   {internal}::install();")
