#!/usr/bin/env bash
# Rebuild every game-file patch from the repo's patch lists, in order.  Safe to re-run: each step starts
# from your vanilla files.   Run:   bash scripts/build_all.sh       (then re-apply the mod in the launcher)
# The Rust plugin is separate:       cargo skyline build --release   and copy it to the mod folder as plugin.nro
set -euo pipefail
cd "$(dirname "$0")/.."
OS="${OPENSMASH:-$HOME/OpenSmash}"; VAN="${VANILLA_DIR:-$HOME/vanilla}"

mkdir -p "$VAN/fighter/common/param"                      # vanilla copies of the shared param files (skipped if present)
for f in common battle_object fighter_param fighter_param_motion; do
  [ -f "$VAN/fighter/common/param/$f.prc" ] || \
    "$OS/deps/venv/bin/python" "$OS/tools/arc.py" get "fighter/common/param/$f.prc" --out "$VAN/fighter/common/param"
done

echo "== 1/5 patch lists from README";           python3 scripts/readme_to_patches.py
echo "== 2/5 vanilla motion lists";              bash scripts/extract_vanilla.sh
echo "== 3/5 motion_list.bin (FAF)";             python3 scripts/build_motion.py 2>&1 | tail -25
echo "== 4/5 fighter_param.prc (landing lag)";   python3 scripts/build_param.py | tail -6
echo "== 5/5 game-wide rules";                   python3 scripts/build_common.py
echo
echo "done. Re-apply the mod in the launcher and restart OpenSmash."
