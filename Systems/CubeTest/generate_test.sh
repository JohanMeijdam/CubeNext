#!/usr/bin/env bash
# Genereert test.txt uit Templates/Test.cgt.
set -euo pipefail
export PYTHONDONTWRITEBYTECODE=1

cd "$(dirname "${BASH_SOURCE[0]}")"

python3 ../../CubeGen/cubegen_derive.py ../../CubeGen/CubeMetaModel.yaml CubeModel.yaml

python3 ../../CubeGen/cubegen.py \
    ../../CubeGen/CubeMetaModel.yaml \
    CubeModel.derived.yaml \
    ../../Templates/Test.cgt \
    test.txt

echo "Gegenereerd: CubeModel.derived.yaml en test.txt"
