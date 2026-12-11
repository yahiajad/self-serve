#!/bin/sh
# Install proof, no model call: adds this repo as a marketplace in a throwaway Claude Code profile whose
# path has a space in it, installs self-serve@yahiajad, and checks that the plugin's three hooks are present.
# Usage: sh eval/install_check.sh [marketplace-source]
#   marketplace-source defaults to this repo's folder; pass yahiajad/self-serve to test the copy on GitHub.
set -eu
REPO=$(cd "$(dirname "$0")/.." && pwd)
SRC=${1:-$REPO}
CLAUDE_BIN=${CLAUDE_BIN:-claude}
WORK=$(mktemp -d "${TMPDIR:-/tmp}/self serve check.XXXXXX")
trap 'rm -rf "$WORK"' EXIT
export CLAUDE_CONFIG_DIR="$WORK/claude profile"
mkdir -p "$CLAUDE_CONFIG_DIR"
unset CLAUDE_CODE_PLUGIN_DIRS CLAUDE_PLUGIN_ROOT CLAUDE_PLUGIN_DATA 2>/dev/null || true
fail() { echo "FAIL: $1" >&2; exit 1; }

echo "profile: $CLAUDE_CONFIG_DIR"
"$CLAUDE_BIN" plugin validate --strict "$REPO" >/dev/null || fail "marketplace manifest does not validate"
"$CLAUDE_BIN" plugin validate --strict "$REPO/plugins/self-serve" >/dev/null || fail "plugin manifest does not validate"
"$CLAUDE_BIN" plugin marketplace add "$SRC" || fail "marketplace add"
"$CLAUDE_BIN" plugin install self-serve@yahiajad || fail "plugin install"
"$CLAUDE_BIN" plugin list --json > "$WORK/list.json" || fail "plugin list"
"$CLAUDE_BIN" plugin details self-serve > "$WORK/details.txt" 2>&1 || fail "plugin details"
cat "$WORK/details.txt"

grep -q "Hooks (3)" "$WORK/details.txt" || fail "details does not list three hooks"
for ev in Stop UserPromptSubmit SessionStart; do grep -q "$ev" "$WORK/details.txt" || fail "hook $ev is not registered"; done

python3 - "$WORK/list.json" <<'PY' || fail "installed plugin is disabled, or its hooks file or engine file is missing"
import json, os, sys
mine = [p for p in json.load(open(sys.argv[1])) if p.get("id") == "self-serve@yahiajad"]
assert mine, "self-serve@yahiajad is not in the installed list"
p = mine[0]
assert p.get("enabled"), "self-serve is installed but disabled"
# A marketplace added from a local path is read in place (readFromFolder); one from GitHub is copied to installPath.
root = p.get("readFromFolder") or p["installPath"]
hooks = json.load(open(os.path.join(root, "hooks", "hooks.json")))["hooks"]
for event in ("Stop", "UserPromptSubmit", "SessionStart"):
    h = hooks[event][0]["hooks"][0]
    assert h["command"] == "python3" and h["args"] == ["${CLAUDE_PLUGIN_ROOT}/hooks/self_serve.py"], event
engine = os.path.join(root, "hooks", "self_serve.py")
assert os.path.isfile(engine), "engine file missing at " + engine
print("plugin root:", root)
print("hooks registered: Stop, UserPromptSubmit, SessionStart; engine file present")
PY
echo "PASS"
