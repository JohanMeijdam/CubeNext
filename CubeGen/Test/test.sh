#!/usr/bin/env bash
# Genereert test.txt uit model.yaml en test.cgt en vergelijkt die met result.txt.
set -euo pipefail
export PYTHONDONTWRITEBYTECODE=1

cd "$(dirname "${BASH_SOURCE[0]}")"
rm -f test.txt model.derived.yaml

# via het afgeleide model, en controleren dat rechtstreeks genereren hetzelfde geeft
python3 ../cubegen_derive.py ../CubeMetaModel.yaml model.yaml
python3 ../cubegen.py ../CubeMetaModel.yaml model.derived.yaml test.cgt test.txt
python3 ../cubegen.py ../CubeMetaModel.yaml model.yaml test.cgt | diff --strip-trailing-cr - test.txt

# afleidingen die van elkaar afhangen
python3 ../cubegen.py rounds_meta.yaml rounds_model.yaml rounds.cgt |
    diff --strip-trailing-cr - <(printf 'ACopy -> A\nBCopy -> B\n')

if diff -u --strip-trailing-cr result.txt test.txt; then
    echo "Test geslaagd"
else
    echo "Test mislukt: test.txt wijkt af van result.txt" >&2
    exit 1
fi
