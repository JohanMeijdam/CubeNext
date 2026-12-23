#!/usr/bin/env bash
# Genereert test.txt uit Templates/Test.cgt.
set -euo pipefail
export PYTHONDONTWRITEBYTECODE=1

cd "$(dirname "${BASH_SOURCE[0]}")"

python3 ../../CubeGen/cubegen.py \
    ../../CubeGen/CubeBoMetaModel.yaml \
    CubeBoModel.yaml \
    ../../Templates/Test.cgt \
    test.txt

echo "Gegenereerd: test.txt"
