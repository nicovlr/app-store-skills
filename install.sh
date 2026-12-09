#!/bin/sh
# Link (or copy) every skill of this pack into an agent's skills folder.
#   ./install.sh            Claude Code   (~/.claude/skills)
#   ./install.sh --agents   Codex, Cursor, Gemini CLI, GitHub Copilot, OpenCode, Amp, Windsurf (~/.agents/skills)
#   ./install.sh --copy     copy instead of linking (add it to either form)
# Existing folders are never overwritten. All skills go together: the others run app-store-audit's scripts.
set -eu
here=$(cd "$(dirname "$0")" && pwd)
target="$HOME/.claude/skills"
mode=link
for arg in "$@"; do
  case "$arg" in
    --agents) target="$HOME/.agents/skills" ;;
    --claude) target="$HOME/.claude/skills" ;;
    --copy) mode=copy ;;
    -h|--help) sed -n '2,6p' "$0" | sed 's/^# \{0,1\}//'; exit 0 ;;
    *) echo "unknown option: $arg" >&2; exit 2 ;;
  esac
done
mkdir -p "$target"
for dir in "$here"/skills/*/; do
  name=$(basename "$dir")
  dest="$target/$name"
  if [ -e "$dest" ] || [ -L "$dest" ]; then
    echo "skip  $dest (already there)"
    continue
  fi
  if [ "$mode" = copy ]; then cp -R "$dir" "$dest"; else ln -s "${dir%/}" "$dest"; fi
  echo "added $dest"
done
echo "Done. Next: ask your agent to \"set up the App Store audit\" (or run: python3 -I \"$target/app-store-audit/scripts/audit.py\" init)."
