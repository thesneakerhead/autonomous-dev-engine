#!/usr/bin/env bash
# End-to-end demo against a throwaway repo using the built-in `demo` agent —
# no LLM required. Shows: feedback → triage → build (isolated worktree) →
# proposal → approve → merge.
set -euo pipefail
cd "$(dirname "$0")/.."

T=$(mktemp -d)
git -C "$T" init -q -b main
git -C "$T" config user.email demo@example.com
git -C "$T" config user.name demo
echo "# demo app" > "$T/README.md"; echo "print('hi')" > "$T/app.py"
git -C "$T" add -A && git -C "$T" commit -qm init

export ENGINE_DB="$(mktemp -u).db"
export ENGINE_CONFIG="$(mktemp -u).yaml"
cat > "$ENGINE_CONFIG" <<YAML
projects:
  demo:
    name: Demo
    repo_path: $T
    base: main
    agent_cmd: ["demo"]
    verify_cmd: ["python3","-c","import ast,glob;[ast.parse(open(f).read()) for f in glob.glob('**/*.py',recursive=True)]"]
    pending_cap: 6
YAML

python cli.py init
python cli.py add-project --key demo --name Demo --repo "$T"
python cli.py objective --project demo --text "Ship a delightful export" --priority 90
python cli.py feedback --project demo --kind bug --message "CSV export button 500s on empty range"
python cli.py triage --project demo
python cli.py run --project demo
python cli.py proposals --project demo
python cli.py approve --id 1
python cli.py apply --project demo

echo "--- target repo main now contains the merged change:"
git -C "$T" log --oneline | head -3
rm -rf "$T" "$ENGINE_DB"* "$ENGINE_CONFIG"
