#!/usr/bin/env bash
# Genereert test.txt uit model.yaml en test.cgt en vergelijkt die met result.txt.
set -euo pipefail
export PYTHONDONTWRITEBYTECODE=1

cd "$(dirname "${BASH_SOURCE[0]}")"
rm -f test.txt

python3 ../cubegen.py ../CubeBoMetaModel.yaml model.yaml test.cgt test.txt

if diff -u --strip-trailing-cr result.txt test.txt; then
    echo "Test geslaagd"
else
    echo "Test mislukt: test.txt wijkt af van result.txt" >&2
    exit 1
fi
