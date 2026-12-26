#!/usr/bin/env bash
# Pull VANILLA motion_list.bin files out of your data.arc into ~/vanilla (skips ones you already have).
#   bash scripts/extract_vanilla.sh            -> every fighter that has a patch file
#   bash scripts/extract_vanilla.sh pichu ike  -> those fighters (extra ones, e.g. for suggest_motions)
set -euo pipefail
OS="${OPENSMASH:-$HOME/OpenSmash}"; VAN="${VANILLA_DIR:-$HOME/vanilla}"
cd "$(dirname "$0")/.."
if [ "$#" -gt 0 ]; then names=("$@"); else
  names=($(for f in patches/motion/*.txt; do n=$(basename "$f"); echo "${n%%.*}"; done | sort -u)); fi
for fighter in "${names[@]}"; do
  d="$VAN/fighter/$fighter/motion/body/c00"
  [ -f "$d/motion_list.bin" ] && continue
  mkdir -p "$d"
  "$OS/deps/venv/bin/python" "$OS/tools/arc.py" get "fighter/$fighter/motion/body/c00/motion_list.bin" --out "$d" \
    || echo "FAILED: $fighter"
done
echo "done"
