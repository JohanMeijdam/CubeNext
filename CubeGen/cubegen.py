#!/usr/bin/env python3
"""CubeGen - eerste aanzet van de generator: commentaar, [[LOOP]] en <<TAG.Property>>."""
import argparse
import re
import sys

import yaml

from cubegen_yaml import ModelError, YamlModel

TOKEN = re.compile(r"(\[\[.*?\]\]|<<[^<>\n]*>>)", re.DOTALL)


class TemplateError(Exception):
    pass


def camel_case(value):
    """order_regel, ORDER_REGEL en orderRegel worden OrderRegel."""
    parts = [part.lower() if part.isupper() else part for part in value.split("_")]
    return "".join(part[:1].upper() + part[1:] for part in parts)


def snake_case(value):
    """Omgekeerde van camel_case: NummerDeel wordt Nummer_Deel, XMLBestand wordt XML_Bestand."""
    return re.sub(r"(?<=[a-z0-9])(?=[A-Z])|(?<=[A-Z])(?=[A-Z][a-z])", "_", value)


FORMATS = {
    "": lambda value: value,
    "U": str.upper,
    "L": str.lower,
    "C": camel_case,
    "_U": lambda value: snake_case(value).upper(),
    "_L": lambda value: snake_case(value).lower(),
}


def parse(text):
    """Zet de template om in een boom van (soort, regelnummer, inhoud[, body])."""
    # Commentaar verwijderen, met behoud van de regelnummers
    text = re.sub(r"\[\[\*.*?\*\]\]", lambda m: "\n" * m.group().count("\n"), text, flags=re.DOTALL)
    root = []
    stack = [(None, 0, root)]      # open loops: (tag, regel, body)
    line = 1
    for position, part in enumerate(TOKEN.split(text)):
        body = stack[-1][2]
        if position % 2 == 0:
            if "[[" in part:
                raise TemplateError(f"Regel {line}: '[[' zonder ']]'")
            body.append(("text", line, part))
        elif part.startswith("<<"):
            reference, colon, form = part[2:-2].partition(":")
            tag, dot, name = reference.partition(".")
            if colon and (not form or form not in FORMATS):
                raise TemplateError(f"Regel {line}: {part}: onbekende omzetting '{form}' "
                                    f"(wel: U, L, C, _U, _L)")
            if not dot:
                raise TemplateError(f"Regel {line}: {part}: property ontbreekt (bedoel je <<{tag}.Name>>?)")
            body.append(("value", line, (tag, name, form)))
        else:
            command, _, tag = part[2:-2].partition(",")
            if command == "LOOP" and tag:
                if ":" in tag:
                    raise TemplateError(f"Regel {line}: een LOOP-conditie wordt nog niet ondersteund")
                inner = []
                body.append(("loop", line, tag, inner))
                stack.append((tag, line, inner))
            elif command == "ENDLOOP":
                if len(stack) == 1 or stack[-1][0] != tag:
                    raise TemplateError(f"Regel {line}: {part} past niet bij een open LOOP")
                stack.pop()
            else:
                raise TemplateError(f"Regel {line}: {part} wordt nog niet ondersteund")
        line += part.count("\n")
    if len(stack) > 1:
        tag, start, _ = stack[-1]
        raise TemplateError(f"Regel {start}: ENDLOOP,{tag} ontbreekt")
    return root


def check(tree, model, meta, active):
    """Controleert vooraf tags en properties tegen het metamodel, ook in lege loops."""
    for item in tree:
        kind, line = item[0], item[1]
        if kind == "value":
            tag, name = item[2][:2]
            if tag not in active:
                raise TemplateError(f"Regel {line}: '{tag}' is hier niet actief")
            if name in active[tag].get("references", {}):
                raise TemplateError(f"Regel {line}: <<{tag}.{name}>> is ongeldig: {name} is een "
                                    f"verwijzing, gebruik [[LOOP,{name}]]")
            known = ["Id", *active[tag].get("properties", [])]
            if name not in known:
                raise TemplateError(f"Regel {line}: onbekende property '{name}' bij {tag}")
        elif kind == "loop":
            tag, inner = item[2], item[3]
            current = active.get("", {"children": model.meta})
            if tag in current.get("children", {}):
                child = current["children"][tag]
            elif tag in current.get("references", {}):
                child = find_type(model.meta, current["references"][tag])
            else:
                raise TemplateError(f"Regel {line}: LOOP,{tag}: '{tag}' komt hier niet voor in het metamodel")
            check(inner, model, meta, {**active, tag: child, "": child})


def find_type(types, name, seen=None):
    """Zoekt de definitie van een type op elk niveau van het metamodel."""
    seen = set() if seen is None else seen
    for tag, definition in types.items():
        if tag == name:
            return definition
        if id(definition) not in seen:
            seen.add(id(definition))
            found = find_type(definition.get("children", {}), name, seen)
            if found is not None:
                return found
    return None


def children(model, parent, tag):
    nodes = model.nodes
    tag_index = nodes[parent].first
    while tag_index > -1 and nodes[tag_index].string != tag:
        tag_index = nodes[tag_index].next
    index = nodes[tag_index].first if tag_index > -1 else -1
    while index > -1:
        node = nodes[index]
        yield node.ref if node.type == "P" else index
        index = node.next


def generate(tree, model, current=0, context=None):
    context = context or {}
    output = []
    for item in tree:
        if item[0] == "text":
            output.append(item[2])
        elif item[0] == "value":
            tag, name, form = item[2]
            output.append(FORMATS[form](model.nodes[context[tag]].values.get(name, "")))
        else:
            tag, inner = item[2], item[3]
            for index in children(model, current, tag):
                output.append(generate(inner, model, index, {**context, tag: index}))
    return "".join(output)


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
        check(tree, model, model.meta, {})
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
