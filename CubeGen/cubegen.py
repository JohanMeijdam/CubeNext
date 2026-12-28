#!/usr/bin/env python3
"""CubeGen - eerste aanzet van de generator: commentaar, [[LOOP]], [[IF]] en <<TAG.Property>>."""
import argparse
import sys

import yaml

from cubegen_template import TemplateError, check, generate, parse
from cubegen_yaml import ModelError, YamlModel


def main():
    parser = argparse.ArgumentParser(description="CubeGen generator")
    parser.add_argument("metamodel")
    parser.add_argument("model")
    parser.add_argument("template")
    parser.add_argument("output", nargs="?", help="zonder: naar het scherm")
    args = parser.parse_args()
    try:
        model = YamlModel(args.metamodel).read(args.model)
        with open(args.template, encoding="utf-8") as handle:
            tree = parse(handle.read())
        check(tree, model.meta, {})
        result = generate(tree, model)
        if args.output:
            with open(args.output, "w", encoding="utf-8") as handle:
                handle.write(result)
        else:
            sys.stdout.write(result)
    except (ModelError, TemplateError, yaml.YAMLError, OSError, UnicodeError) as exc:
        sys.exit(f"Error: {exc}")


if __name__ == "__main__":
    main()
