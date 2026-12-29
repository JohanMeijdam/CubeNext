#!/usr/bin/env bash
# Genereert CubeModel.derived.yaml uit CubeModel.yaml.
set -euo pipefail
export PYTHONDONTWRITEBYTECODE=1

cd "$(dirname "${BASH_SOURCE[0]}")"

python3 ../../CubeGen/cubegen_derive.py ../../CubeGen/CubeMetaModel.yaml CubeModel.yaml

echo "Gegenereerd: CubeModel.derived.yaml"
