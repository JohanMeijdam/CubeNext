#!/usr/bin/env python3
"""CubeGen - templates ontleden, controleren en uitvoeren."""
import re

TOKEN = re.compile(r"(\[\[.*?\]\]|<<[^<>\n]*>>)", re.DOTALL)
# IF[,TAG]:[!]FIRST | [!]LAST | [!]COUNT([TYPE]) =|>|< getal | [!][TAG].Property=waarde
CONDITION = re.compile(r"IF(?:,(?P<tag>\w+))?:\s*(?P<negate>!)?\s*(?:(?P<position>FIRST|LAST)|"
                       r"COUNT\(\s*(?P<child>\w*)\s*\)\s*(?P<operator>[=<>])\s*(?P<number>\d+)|"
                       r"(?P<owner>\w*)\.(?P<property>\w+)\s*=\s*(?P<value>.*?))\s*")
# REPEAT[,TAG][:nTAB|nSP]
REPEAT = re.compile(r"REPEAT(?:,(?P<tag>\w+))?(?::(?P<size>\d+)(?P<unit>TAB|SP))?")
INDENTS = {"TAB": "\t", "SP": " "}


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
    stack = [(None, 0, root)]      # open blokken: (LOOP,tag of IF, regel, body)
    line = 1
    at_start = True              # staat de volgende uitvoer aan het begin van een regel?
    current_line = ""            # letterlijke tekst sinds het laatste regeleinde
    for position, part in enumerate(TOKEN.split(text)):
        body = stack[-1][2]
        opened = stack[-1][0]
        if position % 2 == 0:
            if "[[" in part:
                raise TemplateError(f"Regel {line}: '[[' zonder ']]'")
            body.append(("text", line, part))
            current_line = (current_line + part).rpartition("\n")[2]
            if part:
                at_start = part.endswith("\n")
        elif part.startswith("<<"):
            reference, colon, form = part[2:-2].partition(":")
            tag, dot, name = reference.partition(".")
            if colon and (not form or form not in FORMATS):
                raise TemplateError(f"Regel {line}: {part}: onbekende omzetting '{form}' "
                                    f"(wel: U, L, C, _U, _L)")
            if not dot:
                raise TemplateError(f"Regel {line}: {part}: property ontbreekt (bedoel je <<{tag}.Name>>?)")
            indent = re.match(r"[ \t]*", current_line).group()
            body.append(("value", line, (tag, name, form), indent))
            at_start = False
        else:
            command, _, tag = part[2:-2].partition(",")
            if command == "LOOP" and tag:
                if ":" in tag:
                    raise TemplateError(f"Regel {line}: een LOOP-conditie wordt nog niet ondersteund")
                owner, _, tag = tag.rpartition(".")   # LOOP,TAG.Type: onder de node van TAG
                inner = []
                body.append(("loop", line, tag, inner, owner))
                stack.append(("LOOP," + tag, line, inner))
            elif command == "ENDLOOP":
                if opened != "LOOP," + tag:
                    raise TemplateError(f"Regel {line}: {part} past niet bij een open LOOP")
                stack.pop()
            elif part[2:-2] == "ENDIF":
                if opened != "IF":
                    raise TemplateError(f"Regel {line}: {part} past niet bij een open IF")
                stack.pop()
            elif command.partition(":")[0] == "IF":
                match = CONDITION.fullmatch(part[2:-2])
                if not match or (match["tag"] and match["owner"]):
                    raise TemplateError(f"Regel {line}: {part}: ongeldige conditie (wel: FIRST, LAST, "
                                        f"COUNT() of COUNT(TYPE) met =, > of <, of TAG.Property=waarde, eventueel met !)")
                inner = []
                body.append(("if", line, match.groupdict(), inner))
                stack.append(("IF", line, inner))
            elif part[2:-2].startswith("REPEAT"):
                match = REPEAT.fullmatch(part[2:-2])
                if not match:
                    raise TemplateError(f"Regel {line}: {part}: ongeldige REPEAT (wel: REPEAT, REPEAT,TAG, "
                                        f"eventueel met :nTAB of :nSP)")
                indent = INDENTS.get(match["unit"], "") * int(match["size"] or 0)
                body.append(("repeat", line, match["tag"], indent, at_start))
            else:
                raise TemplateError(f"Regel {line}: {part} wordt nog niet ondersteund")
        line += part.count("\n")
    if len(stack) > 1:
        opened, start, _ = stack[-1]
        missing = "ENDIF" if opened == "IF" else "END" + opened
        raise TemplateError(f"Regel {start}: {missing} ontbreekt")
    return root


def check(tree, meta, active, loops=frozenset(), innermost=None):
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
            known = active[tag].get("properties", {})
            if name not in known:
                raise TemplateError(f"Regel {line}: onbekende property '{name}' bij {tag}")
        elif kind == "if":
            condition, inner = item[2], item[3]
            tag, child = condition["tag"], condition["child"]
            if condition["property"]:
                check_property(condition, meta, active, line)
                check(inner, meta, active, loops, innermost)
                continue
            if tag and tag not in active:
                raise TemplateError(f"Regel {line}: IF,{tag}: '{tag}' is hier niet actief")
            if (condition["position"] or child == "") and (tag or "") not in loops:
                raise TemplateError(f"Regel {line}: FIRST, LAST en COUNT() kunnen alleen binnen een LOOP")
            if child:
                definition = active.get(tag or "", {"children": meta})
                if child not in definition.get("children", {}) and child not in definition.get("references", {}):
                    raise TemplateError(f"Regel {line}: COUNT({child}): '{child}' komt hier niet voor "
                                        f"in het metamodel")
            check(inner, meta, active, loops, innermost)
        elif kind == "repeat":
            tag = item[2] or innermost
            if not tag or tag not in loops:
                raise TemplateError(f"Regel {line}: REPEAT kan alleen binnen een LOOP over het type")
            if tag not in active[tag].get("children", {}):
                raise TemplateError(f"Regel {line}: REPEAT,{tag}: {tag} kan volgens het metamodel "
                                    f"zichzelf niet bevatten")
        elif kind == "loop":
            tag, inner = item[2], item[3]
            owner = item[4]
            if owner and owner not in active:
                raise TemplateError(f"Regel {line}: LOOP,{owner}.{tag}: '{owner}' is hier niet actief")
            current = active.get(owner, {"children": meta})
            if tag in current.get("children", {}):
                child = current["children"][tag]
            elif tag in current.get("references", {}):
                child = find_type(meta, current["references"][tag])
            else:
                raise TemplateError(f"Regel {line}: LOOP,{tag}: '{tag}' komt hier niet voor in het metamodel")
            check(inner, meta, {**active, tag: child, "": child}, loops | {tag, ""}, tag)


def check_property(condition, meta, active, line):
    """Controleert TAG.Property=waarde; zonder TAG geldt de huidige node."""
    tag, name = condition["tag"] or condition["owner"], condition["property"]
    value = condition["value"]
    if tag not in active:
        what = f"'{tag}' is hier niet actief" if tag else "er is hier geen huidige node"
        raise TemplateError(f"Regel {line}: IF: {what}")
    if name in active[tag].get("references", {}):
        raise TemplateError(f"Regel {line}: IF: {name} is een verwijzing en heeft geen waarde")
    if name not in active[tag].get("properties", {}):
        raise TemplateError(f"Regel {line}: IF: onbekende property '{name}'")
    codes = active[tag]["properties"][name]["codes"]
    if codes and value and value not in codes:
        raise TemplateError(f"Regel {line}: IF: '{value}' is geen waarde van {name} (wel: {', '.join(codes)})")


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
        if node.type != "P":
            yield index
        elif isinstance(node.ref, int) and node.ref > 0:   # nog niet gevonden: overslaan
            yield node.ref
        index = node.next


def evaluate(condition, model, context, places):
    """Bepaalt of een IF-conditie waar is; zonder TAG geldt de binnenste LOOP."""
    tag = condition["tag"] or ""
    if condition["property"]:
        node = context[tag or condition["owner"]]
        result = model.nodes[node].values.get(condition["property"], "") == condition["value"]
    elif condition["position"]:
        position, count = places[tag]
        result = position == (1 if condition["position"] == "FIRST" else count)
    else:
        if condition["child"]:
            count = len(list(children(model, context.get(tag, 0), condition["child"])))
        else:
            count = places[tag][1]
        number = int(condition["number"])
        result = {"=": count == number, ">": count > number, "<": count < number}[condition["operator"]]
    return result != bool(condition["negate"])


def run_loop(tag, body, model, current, context, places, bodies):
    """Voert de body uit voor ieder kind van type tag onder current."""
    indexes = list(children(model, current, tag))
    bodies = {**bodies, tag: body, "": tag}
    output = []
    for position, index in enumerate(indexes, 1):
        place = (position, len(indexes))
        output.append(generate(body, model, index, {**context, tag: index, "": index},
                               {**places, tag: place, "": place}, bodies))
    return "".join(output)


def generate(tree, model, current=0, context=None, places=None, bodies=None):
    context = context or {}      # tag -> nodenummer, "" is de binnenste LOOP
    places = places or {}        # tag -> (volgnummer, aantal)
    bodies = bodies or {}        # tag -> body van de LOOP, "" is de binnenste tag
    output = []
    for item in tree:
        if item[0] == "text":
            output.append(item[2])
        elif item[0] == "value":
            tag, name, form = item[2]
            value = FORMATS[form](model.nodes[context[tag]].values.get(name, ""))
            output.append(re.sub(r"(?<=\n)(?=[^\r\n])", item[3], value))
        elif item[0] == "if":
            if evaluate(item[2], model, context, places):
                output.append(generate(item[3], model, current, context, places, bodies))
        elif item[0] == "repeat":
            tag, indent, at_start = item[2] or bodies[""], item[3], item[4]
            text = run_loop(tag, bodies[tag], model, context[tag], context, places, bodies)
            if indent:
                # iedere regel met inhoud een niveau verder inspringen
                text = re.sub(r"(?<=\n)(?=[^\r\n])", indent, text)
                if at_start and text[:1] not in ("", "\r", "\n"):
                    text = indent + text
            output.append(text)
        else:
            parent = context[item[4]] if item[4] else current
            output.append(run_loop(item[2], item[3], model, parent, context, places, bodies))
    return "".join(output)
