#!/usr/bin/env python3
"""CubeGen - schrijft een model met de afgeleide nodes naar <naam>.derived.yaml."""
import argparse
import os
import sys

import yaml

from cubegen_yaml import DERIVED_SUFFIX, ModelError, YamlModel


def main():
    parser = argparse.ArgumentParser(description="CubeGen afleiding")
    parser.add_argument("metamodel")
    parser.add_argument("model")
    args = parser.parse_args()
    stem, extension = os.path.splitext(args.model)
    if extension != ".yaml" or args.model.endswith(DERIVED_SUFFIX):
        sys.exit(f"Error: het model moet een .yaml bestand zijn en niet al {DERIVED_SUFFIX}")
    try:
        model = YamlModel(args.metamodel).read(args.model)
        model.write(stem + DERIVED_SUFFIX, os.path.basename(args.model))
    except (ModelError, yaml.YAMLError, OSError, UnicodeError) as exc:
        sys.exit(f"Error: {exc}")


if __name__ == "__main__":
    main()
