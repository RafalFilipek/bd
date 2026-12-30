#!/bin/sh
# Builds the separate project from docs/BUDOWANIE.md, with the code as the guides print it, against the last
# commit of this repository. An engine that only works inside its own workspace fails here.
set -eu
repo="$(cd "$(dirname "$0")/.." && pwd)"
dir="$(mktemp -d)"
trap 'rm -rf "$dir"' EXIT

python3 - "$repo" "$dir" <<'PY'
import pathlib, re, subprocess, sys
repo, out = map(pathlib.Path, sys.argv[1:])
fences = lambda text: re.findall(r"^```(\w*)\n(.*?)^```$", text, re.S | re.M)
blocks = lambda text: [body for lang, body in fences(text) if not lang]
guide = (repo / "docs/BUDOWANIE.md").read_text().split("\n## Osobny projekt\n")[1]
package, workspace, main = blocks(guide)
commit = subprocess.check_output(["git", "-C", repo, "rev-parse", "HEAD"], text=True).strip()
source = 'url: "https://github.com/RafalFilipek/bd", branch: "main"'
assert source in package
catalog = blocks((repo / "docs/START.md").read_text())[0]
assert "namespace bd_server\n" in catalog
(out / "package.blood").write_text(package.replace(source, f'url: "file://{repo}", rev: "{commit}"'))
(out / "workspace.blood").write_text(workspace)
(out / "main.blood").write_text(main)
(out / "catalog.blood").write_text(catalog.replace("namespace bd_server\n", "namespace sklep\n"))
PY

cd "$dir"
export BLOOD_PKG_ALLOW_LOCAL=1
blood pkg lock
blood check
blood build -o sklep
