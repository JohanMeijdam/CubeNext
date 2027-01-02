#!/usr/bin/env bash
# Genereert CubeGen/CubeMetaModel.yaml uit CubeModel.yaml (bootstrap).
# Het huidige metamodel wordt alleen vervangen als het nieuwe metamodel zichzelf opnieuw
# oplevert en alle modellen ermee kunnen worden ingelezen.
set -euo pipefail
export PYTHONDONTWRITEBYTECODE=1

cd "$(dirname "${BASH_SOURCE[0]}")"

gen=../../CubeGen
template=../../Templates/CubeMetaModel.cgt
new=$(mktemp)
again=$(mktemp)
trap 'rm -f "$new" "$again"' EXIT

python3 $gen/cubegen.py $gen/CubeMetaModel.yaml CubeModel.yaml $template "$new"
python3 $gen/cubegen.py "$new" CubeModel.yaml $template "$again"
diff "$new" "$again"
for model in ../*/CubeModel.yaml; do
    python3 $gen/cubegen_yaml.py "$new" "$model" > /dev/null
done

cp "$new" $gen/CubeMetaModel.yaml
bash generate.sh
echo "Gegenereerd: CubeMetaModel.yaml"
