#!/usr/bin/env python3
"""Turn README.md balance rows into DRAFT patch lists.

Reads the table  | Fighter | Move / Attribute | Changes |  and, for the rows it can map with
confidence, writes
    patches/motion/<fighter>.generated.txt        (FAF  -> motion_list cancel_frame)
    patches/param/fighter_param.generated.txt     (Landing Lag -> landing_attack_air_frame_*)
Each line carries `expect <old>` (the README's "from" value); the builders compare it with your
real vanilla files, so a wrong move mapping or stale README number is reported, not silently built.
Everything else goes to patches/review.md for a human: specials, "(Hit 2)"-style qualifiers,
autocancel windows (script-level), ranges, and "All Fighters" rules.
Hand-written files (kirby.txt, fighter_param.txt) are applied AFTER the generated ones and win.

Usage (repo root):   python3 scripts/readme_to_patches.py [README.md]
"""
import re, sys, collections
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
readme = Path(sys.argv[1]) if len(sys.argv) > 1 else ROOT / "README.md"

FIGHTERS = {
 "Mario":"mario","Donkey Kong":"donkey","Link":"link","Samus":"samus","Dark Samus":"samusd","Yoshi":"yoshi",
 "Kirby":"kirby","Fox":"fox","Pikachu":"pikachu","Luigi":"luigi","Ness":"ness","Captain Falcon":"captain",
 "Jigglypuff":"purin","Peach":"peach","Daisy":"daisy","Bowser":"koopa","Ice Climber":"popo nana",
 "Ice Climbers":"popo nana","Sheik":"sheik","Zelda":"zelda","Dr. Mario":"mariod","Pichu":"pichu","Falco":"falco",
 "Marth":"marth","Lucina":"lucina","Young Link":"younglink","Ganondorf":"ganon","Mewtwo":"mewtwo","Roy":"roy",
 "Chrom":"chrom","Mr. Game & Watch":"gamewatch","Meta Knight":"metaknight","Pit":"pit","Dark Pit":"pitb",
 "Zero Suit Samus":"szerosuit","Wario":"wario","Snake":"snake","Ike":"ike","Squirtle":"pzenigame",
 "Ivysaur":"pfushigisou","Charizard":"plizardon","Diddy Kong":"diddy","Lucas":"lucas","Sonic":"sonic",
 "King Dedede":"dedede","Olimar":"pikmin","Lucario":"lucario","R.O.B.":"robot","Toon Link":"toonlink","Wolf":"wolf",
 "Villager":"murabito","Wii Fit Trainer":"wiifit","Rosalina & Luma":"rosetta","Little Mac":"littlemac",
 "Greninja":"gekkouga","Palutena":"palutena","PAC-MAN":"pacman","Robin":"reflet","Shulk":"shulk",
 "Bowser Jr.":"koopajr","Duck Hunt":"duckhunt","Ryu":"ryu","Ken":"ken","Cloud":"cloud","Corrin":"kamui",
 "Bayonetta":"bayonetta","Inkling":"inkling","Ridley":"ridley","Simon":"simon","Richter":"richter",
 "King K. Rool":"krool","Isabelle":"shizue","Incineroar":"gaogaen","Piranha Plant":"packun","Joker":"jack",
 "Hero":"brave","Banjo & Kazooie":"buddy","Terry":"dolly","Byleth":"master","Min Min":"tantan","Steve":"pickel",
 "Sephiroth":"edge","Pyra":"eflame","Mythra":"elight","Kazuya":"demon","Sora":"trail"}

# README move name -> motion names ('?' = optional variant that may not exist for every fighter)
MOTIONS = {
 "Dash Attack":["attack_dash"], "Up Tilt":["attack_hi3"], "Down Tilt":["attack_lw3"],
 "Side Tilt":["?attack_s3_hi","attack_s3_s","?attack_s3_lw"], "Forward Tilt":["?attack_s3_hi","attack_s3_s","?attack_s3_lw"],
 "Side Smash":["?attack_s4_hi","attack_s4_s","?attack_s4_lw"], "Forward Smash":["?attack_s4_hi","attack_s4_s","?attack_s4_lw"],
 "Up Smash":["attack_hi4"], "Down Smash":["attack_lw4"],
 "Neutral Air Attack":["attack_air_n"], "Forward Air Attack":["attack_air_f"], "Back Air Attack":["attack_air_b"],
 "Up Air Attack":["attack_air_hi"], "Down Air Attack":["attack_air_lw"],
 "Grab":["catch"], "Dash Grab":["catch_dash"], "Pivot Grab":["catch_turn"],
 "Up Throw":["throw_hi"], "Down Throw":["throw_lw"], "Forward Throw":["throw_f"], "Back Throw":["throw_b"]}
LANDING = {"Neutral Air Attack":"n","Forward Air Attack":"f","Back Air Attack":"b","Up Air Attack":"hi","Down Air Attack":"lw"}

PAIR = {"Down Tilt (Hit 2)": {"simon": ["attack_lw32", "attack_lw32_landing"], "richter": ["attack_lw32", "attack_lw32_landing"]}}
PAIRRE = re.compile(r"^FAF\s*(\d+)/(\d+)\s*(?:→|->)\s*(\d+)/(\d+)\s*$")
ARROW = r"\s*(?:→|->)\s*"
FAF = re.compile(rf"^FAF\s*(\d+){ARROW}(\d+)\s*$")
LAND = re.compile(rf"^Landing Lag\s*(\d+(?:\.\d+)?){ARROW}(\d+(?:\.\d+)?)\s*$")

rows = []
for line in readme.read_text(encoding="utf8").splitlines():
    if line.startswith("|") and not line.startswith("| ---") and not line.startswith("| Fighter"):
        c = [re.sub(r"<br\s*/?>", " / ", x.strip()) for x in line.strip().strip("|").split("|")]
        if len(c) >= 3: rows.append(c[:3])

motion = collections.defaultdict(list)     # fighter -> lines
param = []
review = collections.defaultdict(list)
auto = 0

for fname, move, change in rows:
    text = f"{fname} | {move} | {change}"
    is_timing = re.search(r"\bFAF\b|Landing Lag|Autocancel|Auto-cancel", move + " " + change, re.I)
    if fname == "All Fighters":
        review["All-fighter rules (global: param or engine hooks)"].append(text); continue
    if not is_timing: continue
    if fname not in FIGHTERS:
        review["Unknown fighter name"].append(text); continue
    internal = FIGHTERS[fname].split()
    if re.search(r"Autocancel|Auto-cancel", change + move, re.I):
        review["Autocancel windows (script-level, in the Rust ACMD; likely already there for characters you ported)"].append(text); continue
    move = re.sub(r"\s*\(ID[^)]*\)", "", move)            # "(ID 0, ID 1)" is a hitbox note, not a different move
    if move in ("Jab", "Jab (No Combo)") and FAF.match(change):   # single/first jab = attack_11
        o, n = FAF.match(change).groups()
        for f in internal: motion[f].append(f"attack_11 cancel_frame {n} expect {o}   # {move}")
        auto += 1; continue
    if move in PAIR and PAIRRE.match(change) and all(f in PAIR[move] for f in internal):
        o1, o2, n1, n2 = PAIRRE.match(change).groups()
        for f in internal:
            for mo, o, n in zip(PAIR[move][f], (o1, o2), (n1, n2)):
                motion[f].append(f"{mo} cancel_frame {n} expect {o}   # {move} ({'ground' if o == o1 else 'over an edge'})")
        auto += 1; continue
    m = FAF.match(change)
    if m and move in MOTIONS:
        old, new = m.groups()
        for f in internal:
            for mo in MOTIONS[move]:
                motion[f].append(f"{mo} cancel_frame {new} expect {old}   # {move}")
        auto += 1; continue
    m = LAND.match(change)
    if m and move in LANDING:
        old, new = m.groups()
        for f in internal:
            param.append(f"{f} landing_attack_air_frame_{LANDING[move]} {new} expect {old}   # {move}")
        auto += 1; continue
    if "[" in move and "Special" in move:
        review["Special moves (need the character's own motion names)"].append(text)
    elif "(" in move:
        review["Qualified moves, e.g. '(Hit 2)', '(Successful)': which motion?"].append(text)
    elif re.search(r"\d\s*[-/]\s*\d", change):
        review["Ranges / pairs of values"].append(text)
    elif move.startswith("Jab"):
        review["Jab rows (attack_11 / 12 / 13 / 100: which one?)"].append(text)
    else:
        review["Other"].append(text)

(ROOT / "patches/motion").mkdir(parents=True, exist_ok=True)
(ROOT / "patches/param").mkdir(parents=True, exist_ok=True)
for f, lines in motion.items():
    (ROOT / f"patches/motion/{f}.generated.txt").write_text(
        "# GENERATED by readme_to_patches.py -- do not edit; put overrides in patches/motion/%s.txt\n" % f
        + "\n".join(lines) + "\n")
(ROOT / "patches/param/fighter_param.generated.txt").write_text(
    "# GENERATED by readme_to_patches.py -- overrides go in fighter_param.txt\n" + "\n".join(param) + "\n")
with open(ROOT / "patches/review.md", "w", encoding="utf8") as r:
    r.write("# Rows that need a human decision\n\n")
    for k, v in review.items():
        r.write(f"## {k} ({len(v)})\n" + "".join(f"- {t}\n" for t in v) + "\n")

print(f"README rows: {len(rows)}")
print(f"auto-mapped timing rows: {auto}  ->  {len(motion)} motion files, {len(param)} param lines")
for k, v in review.items(): print(f"needs review: {len(v):4d}  {k}")
