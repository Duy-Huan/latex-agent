#!/usr/bin/env bash
# Build the noarch RPM into dist/. Needs python3 + pip, node + npm, git and nfpm.
set -euo pipefail

cd -- "$(dirname -- "${BASH_SOURCE[0]}")/.."

# patch_overleaf_cli.py edits this exact source.
OVERLEAF_CLI=git+https://github.com/dylantmoore/overleaf-cli.git#3deb40f3b49ca4c80f41db95bd1cb216cafc6a4a
NOTEBOOKLM=notebooklm-py==0.8.7

LEAFGIT_VERSION=$(python3 -c 'import tomllib; print(tomllib.load(open("pyproject.toml", "rb"))["project"]["version"])')
export LEAFGIT_VERSION

rm -rf build dist
mkdir -p build/vendor build/node dist
cp -R leafgit build/leafgit
find build/leafgit -name __pycache__ -type d -prune -exec rm -rf {} +

# Not in Fedora; its own dependencies are, and nfpm.yaml names them.
python3 -m pip install --quiet --no-deps --no-compile --target build/vendor "$NOTEBOOKLM"
rm -rf build/vendor/bin

npm install --global --prefix build/node --ignore-scripts --no-audit --no-fund "$OVERLEAF_CLI"
python3 packaging/patch_overleaf_cli.py build/node/lib/node_modules/overleaf-cli
chmod 0755 build/node/lib/node_modules/overleaf-cli/bin/overleaf.mjs

"${NFPM:-nfpm}" package --config nfpm.yaml --packager rpm --target dist
ls -l dist
