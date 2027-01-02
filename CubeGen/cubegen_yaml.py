#!/usr/bin/env python3
"""CubeGen - YAML-model inlezen in dezelfde nodestructuur als cubegen_model.py."""
import re
import sys
from datetime import date

import yaml

from cubegen_model import Model
from cubegen_template import TemplateError, check, generate, parse


class ModelError(Exception):
    pass


DATA_TYPES = {
    "STRING": lambda v: True,
    "INTEGER": lambda v: re.fullmatch(r"-?[0-9]+", v),
    "DECIMAL": lambda v: re.fullmatch(r"-?[0-9]+(\.[0-9]+)?", v),
    "DATE": lambda v: is_date(v),
}


def is_date(value):
    try:
        date.fromisoformat(value)
        return bool(re.fullmatch(r"\d{4}-\d{2}-\d{2}", value))
    except ValueError:
        return False


def parse_when(text, owner):
    """Leest 'Naam=A,B AND Naam2!=C' als (tekst, [(naam, ontkend, waarden)])."""
    conditions = []
    for part in text.split(" AND "):
        match = re.fullmatch(r"\s*(\w+)\s*(!?)=\s*(\w+(?:\s*,\s*\w+)*)\s*", part)
        if not match:
            raise ModelError(f"Metamodel: ongeldige When '{text}' bij {owner}")
        codes = [code.strip() for code in match[3].split(",")]
        conditions.append((match[1], match[2] == "!", codes))
    return text, conditions


def load_meta(path):
    """Leest het metamodel (CUBEMODEL met geneste META_TYPEs)."""
    with open(path, encoding="utf-8") as handle:
        data = yaml.load(handle, Loader=yaml.BaseLoader)
    names, references, keyed, scopes, derivations = set(), [], {}, [], []

    def allow(item, keys, where):
        if not isinstance(item, dict):
            raise ModelError(f"Metamodel: {where} verwacht sleutels met waarden")
        for key in item:
            if key not in keys:
                raise ModelError(f"Metamodel: onbekende sleutel '{key}' in {where}")

    def convert(meta_types, chain):
        result = {}
        for meta_type in meta_types:
            allow(meta_type, ["Name", "Recursive", "Key", "KeyScope", "ExactlyOne", "PROPERTY", "META_TYPE", "Derivation", "DerivedOnly", "DerivedFirst", "Cycle"], "META_TYPE")
            name = meta_type.get("Name")
            if not name or name in result:
                raise ModelError(f"Metamodel: META_TYPE zonder of met dubbele Name: {name}")
            names.add(name)
            definition = {"properties": {}, "references": {}}
            for prop in meta_type.get("PROPERTY", []):
                allow(prop, ["Name", "DataType", "Required", "Reference", "VALUE", "When", "Unique", "Pattern", "Default"], f"PROPERTY van {name}")
                key = prop.get("Name")
                data_type = prop.get("DataType", "STRING")
                if not key:
                    raise ModelError(f"Metamodel: PROPERTY zonder Name bij {name}")
                rule = {"type": data_type, "required": prop.get("Required") == "true",
                        "codes": [value.get("Code") for value in prop.get("VALUE", [])],
                        "unique": prop.get("Unique") == "true", "pattern": prop.get("Pattern"),
                        "default": prop.get("Default")}
                if "When" in prop:
                    rule["when"] = parse_when(prop["When"], f"{name}.{key}")
                if data_type == "REFERENCE":
                    references.append(prop.get("Reference"))
                    definition["references"][key] = prop.get("Reference")
                    definition["properties"].pop(key, None)
                    definition.setdefault("rules", {})[key] = rule
                elif data_type in DATA_TYPES:
                    definition["properties"][key] = rule
                    definition.setdefault("rules", {})[key] = rule
                else:
                    raise ModelError(f"Metamodel: onbekend DataType '{data_type}' bij {name}.{key}")
            key = meta_type.get("Key")
            if key:
                if key not in definition["properties"]:
                    raise ModelError(f"Metamodel: Key '{key}' is geen property van {name}")
                definition["properties"][key]["required"] = True
                definition["key"] = key
                keyed[name] = meta_type.get("KeyScope")
            if meta_type.get("KeyScope"):
                if not key:
                    raise ModelError(f"Metamodel: KeyScope zonder Key bij {name}")
                scopes.append(meta_type["KeyScope"])
            group = meta_type.get("ExactlyOne", [])
            if not isinstance(group, list) or any(item not in definition.get("rules", {}) for item in group):
                raise ModelError(f"Metamodel: ExactlyOne van {name} moet een lijst van eigen properties zijn")
            definition["exactly_one"] = group
            definition["children"] = convert(meta_type.get("META_TYPE", []), {**chain, name: definition, "": definition})
            if meta_type.get("Recursive") == "true":
                definition["children"][name] = definition
            if "Derivation" in meta_type:
                if meta_type.get("Recursive") == "true":
                    raise ModelError(f"Metamodel: Derivation kan niet bij het recursieve type {name}")
                derivations.append((name, meta_type["Derivation"], chain, definition))
            definition["derived_only"] = meta_type.get("DerivedOnly") == "true"
            if definition["derived_only"] and "Derivation" not in meta_type:
                raise ModelError(f"Metamodel: DerivedOnly zonder Derivation bij {name}")
            # pas na alle properties, zodat de volgorde in het metamodel niet uitmaakt
            for key, rule in definition.get("rules", {}).items():
                for other, _, codes in rule.get("when", ("", []))[1]:
                    allowed = definition["rules"].get(other, {}).get("codes", [])
                    if not set(codes) <= set(allowed):
                        raise ModelError(f"Metamodel: When bij {name}.{key}: {other} is geen property "
                                         f"met de waarden {', '.join(codes)}")
            known = {**definition.get("rules", {}), **definition.get("references", {})}
            for key in definition.get("cycle", {}).values():
                if key not in known:
                    raise ModelError(f"Metamodel: Cycle van {name}: '{key}' is geen property")
            definition["derived_first"] = meta_type.get("DerivedFirst") == "true"
            if "Cycle" in meta_type:
                cycle = meta_type["Cycle"]
                if not isinstance(cycle, dict) or sorted(cycle) != ["Min", "Parent", "RecursiveMin"]:
                    raise ModelError(f"Metamodel: Cycle van {name} heeft Parent, Min en RecursiveMin nodig")
                definition["cycle"] = cycle
            result[name] = definition
        return result

    if not isinstance(data, dict) or "CUBEMODEL" not in data:
        raise ModelError("Metamodel: CUBEMODEL ontbreekt")
    allow(data["CUBEMODEL"], ["Name", "Version", "ReservedPrefix", "META_TYPE"], "CUBEMODEL")
    meta = convert(data["CUBEMODEL"].get("META_TYPE", []), {})
    for target in references:
        if target not in names:
            raise ModelError(f"Metamodel: Reference naar onbekend type '{target}'")
        if target not in keyed:
            raise ModelError(f"Metamodel: Reference naar \'{target}\' zonder Key")
    for scope in scopes:
        if scope not in names:
            raise ModelError(f"Metamodel: KeyScope naar onbekend type '{scope}'")
    # pas nu zijn alle types bekend en kunnen de templates worden gecontroleerd
    for name, text, chain, definition in derivations:
        try:
            definition["derivation"] = parse(text)
            check(definition["derivation"], meta, chain)
        except TemplateError as exc:
            raise ModelError(f"Metamodel: Derivation van {name}: {exc}")
    prefixes = data["CUBEMODEL"].get("ReservedPrefix", [])
    if not isinstance(prefixes, list):
        raise ModelError("Metamodel: ReservedPrefix moet een lijst zijn")
    return meta, keyed, prefixes


MAX_ROUNDS = 20   # zoveel rondes mag het afleiden hooguit duren
DERIVED_SUFFIX = ".derived.yaml"   # zo'n model bevat de afgeleide nodes al


class Dumper(yaml.SafeDumper):
    """YAML-uitvoer met ingesprongen lijsten en blokken voor tekst met meer regels."""
    def increase_indent(self, flow=False, indentless=False):
        return super().increase_indent(flow, False)


Dumper.add_representer(str, lambda dumper, value: dumper.represent_scalar(
    "tag:yaml.org,2002:str", value, style="|" if "\n" in value else None))


class YamlModel(Model):
    def __init__(self, meta_path):
        self.meta, self.keyed, self.prefixes = load_meta(meta_path)
        self.derived = False     # True: het model is al afgeleid
        self.reset({})

    def reset(self, outputs):
        """Begint met een leeg model; outputs is {(pad van de ouder, type): uitvoer van de Derivation}."""
        super().__init__()
        self.nodes[0].values = {}
        self.outputs = outputs
        self.errors = []
        self.adding_derived = False   # True tijdens het toevoegen van afgeleide nodes
        self.unique = set()  # (type, property, waarde)
        self.types = {}      # nodenummer -> typenaam
        self.keys = {}       # (type, bereik, naam) -> nodenummer
        self.refs = {}       # nodenummer -> {doeltype: pointernode}
        self.pointers = []   # (pointernode, doeltype, pad)
        self.targets = {}    # pointernode -> doelnode
        self.named = {}      # (nodenummer, property) -> pointernode
        self.definitions = {0: {"children": self.meta}}   # nodenummer -> typedefinitie
        self.paths = {0: ""}                              # nodenummer -> pad
        self.documents = {0: {}}                          # nodenummer -> inhoud voor write()

    def read(self, path):
        self.derived = str(path).endswith(DERIVED_SUFFIX)
        with open(path, encoding="utf-8") as handle:
            # BaseLoader: alle waarden blijven tekst
            data = yaml.load(handle, Loader=yaml.BaseLoader)
        if not isinstance(data, dict):
            raise ModelError("Het model moet beginnen met typenamen")

        # Iedere ronde bouwt het model opnieuw op uit de invoer en de uitvoer van de vorige
        # ronde, tot de afleidingen niets meer veranderen.
        outputs = {}
        for _ in range(MAX_ROUNDS):
            self.reset(outputs)
            self.build(data)
            if self.derived:
                break
            outputs = self.derive()
            if outputs == self.outputs:
                break
        else:
            changed = sorted({f"{where}.{tag}".lstrip(".") for where, tag in set(outputs) | set(self.outputs)
                              if outputs.get((where, tag)) != self.outputs.get((where, tag))})
            raise ModelError(f"De afleiding komt na {MAX_ROUNDS} rondes niet tot rust: {', '.join(changed)}")

        self.check_cycles()
        # fouten tellen pas in de laatste ronde: eerder kan er nog iets ontbreken
        if self.errors:
            raise ModelError("\n".join(self.errors))
        for pointer, target in self.targets.items():
            # resolve_references zoekt op node.id
            self.nodes[target].id = self.nodes[target].id or f"#{target}"
            self.nodes[pointer].string = self.nodes[target].id
        self.resolve_references()
        for node in self.nodes:
            if not isinstance(node.values, dict):
                node.values = {}
        return self

    def build(self, data):
        """Voegt invoer en eerder afgeleide nodes toe en lost de verwijzingen op."""
        for tag, items in data.items():
            if self.meta.get(tag, {}).get("derived_only") and not self.derived:
                self.errors.append(f"'{tag}' wordt afgeleid en mag niet in het model staan")
            elif tag in self.meta:
                self.add_derived(0, self.meta, "", only=tag)
                self.add_list(0, tag, items, self.meta[tag], tag)
            else:
                self.errors.append(f"Onbekend type '{tag}'")
        self.add_derived(0, self.meta, "")

        info = {index: (target_type, where) for index, target_type, where in self.pointers}
        targets = {}

        def resolve(pointer):
            """Zoekt het doel van een verwijzing, binnen het bereik van het doeltype."""
            if pointer not in targets:
                targets[pointer] = None   # voorkomt eindeloze recursie
                target_type, where = info[pointer]
                value = self.nodes[pointer].string
                scope_type = self.keyed[target_type]
                scope = 0
                if scope_type:
                    # eerst een omsluitende node van het type, anders een verwijzing ernaar
                    scope = self.owner(pointer)
                    while scope and self.types[scope] != scope_type:
                        scope = self.owner(scope)
                    node = self.owner(pointer)
                    while not scope and node:
                        if scope_type in self.refs.get(node, {}):
                            scope = resolve(self.refs[node][scope_type])
                            break
                        node = self.owner(node)
                    if scope == 0:
                        self.errors.append(f"{where}: geen {scope_type} bekend om '{value}' in te zoeken")
                    if not scope:
                        return None
                targets[pointer] = self.keys.get((target_type, scope, value))
                if targets[pointer] is None:
                    within = f" binnen {scope_type}" if scope_type else ""
                    self.errors.append(f"{where}: verwijzing naar {target_type} '{value}' niet gevonden{within}")
            return targets[pointer]

        for pointer in info:
            target = resolve(pointer)
            if target is not None:
                self.targets[pointer] = target
                self.nodes[pointer].ref = target   # nodig voor de templates

    def write(self, path, source):
        """Schrijft het model, inclusief de afgeleide nodes, als YAML."""
        with open(path, "w", encoding="utf-8", newline="\n") as handle:
            handle.write(f"# Generated by CubeGen from {source}. Do not edit.\n\n")
            yaml.dump(self.documents[0], handle, Dumper=Dumper, sort_keys=False,
                      allow_unicode=True, width=1000)

    def derive(self):
        """Voert alle Derivation-templates uit op het model van deze ronde."""
        outputs = {}
        for parent, definition in self.definitions.items():
            for tag, child in definition["children"].items():
                if "derivation" in child:
                    context, node = {"": parent}, parent
                    while node:
                        context.setdefault(self.types[node], node)
                        node = self.owner(node)
                    text = generate(child["derivation"], self, parent, context)
                    if text.strip():
                        outputs[(self.paths[parent], tag)] = text
        return outputs

    def add_derived(self, parent, children, where, only=None):
        """Voegt de nodes toe die de vorige ronde voor deze ouder heeft afgeleid."""
        for tag, definition in children.items():
            # met DerivedFirst komen ze voor de ingevoerde nodes, anders erna
            if only is None and definition.get("derived_first") and tag in self.documents[parent]:
                continue
            if only is not None and (tag != only or not definition.get("derived_first")):
                continue
            text = self.outputs.get((where, tag))
            if text is None:
                continue
            path = f"{where}.{tag}".lstrip(".")
            try:
                items = yaml.load(text, Loader=yaml.BaseLoader)
            except yaml.YAMLError as exc:
                self.errors.append(f"{path}: afleiding levert ongeldige YAML op: {exc}")
                continue
            if items is not None:
                outer, self.adding_derived = self.adding_derived, True
                self.add_list(parent, tag, items, definition, path)
                self.adding_derived = outer

    def check_cycles(self):
        """Een type met Cycle hangt ook onder zichzelf of een nakomeling (Parent). Minstens een
        relatie in die kring moet optioneel zijn (minimum 0), anders houdt de boom nooit op."""
        for index, definition in self.definitions.items():
            cycle = definition.get("cycle")
            if not cycle or not self.nodes[index].values.get(cycle["RecursiveMin"]):
                continue
            pointer = self.named.get((index, cycle["Parent"]))
            node = self.targets.get(pointer) if pointer else index
            if node is None:
                continue          # onbekende verwijzing is al gemeld
            minimums = [self.nodes[index].values[cycle["RecursiveMin"]]]
            while node and node != index:
                minimums.append(self.nodes[node].values.get(cycle["Min"], ""))
                node = self.owner(node)
            if not node:
                self.errors.append(f"{self.paths[index]}: {cycle['Parent']} moet het type zelf "
                                   f"of een type daaronder zijn")
            elif "0" not in minimums:
                self.errors.append(f"{self.paths[index]}: minstens een relatie in de recursieve kring "
                                   f"moet optioneel zijn ({cycle['Min']} of {cycle['RecursiveMin']} 0)")

    def owner(self, index):
        """De node waar index onder hangt (0 is de root)."""
        return self.nodes[self.nodes[index].parent].parent

    def add_node(self, parent, tag, kind, string):
        """Voegt onder parent een waarde- of pointernode toe, met zo nodig de tagnode."""
        nodes = self.nodes
        tag_index = nodes[parent].first
        while tag_index > -1 and nodes[tag_index].string != tag:
            tag_index = nodes[tag_index].next
        if tag_index == -1:
            tag_index = self.new_node(type="T", string=tag, parent=parent)
            self.append_child(parent, tag_index)

        index = self.new_node(type=kind, string=string, parent=tag_index,
                              first_sequ=-1, next_sequ=-1, number=self.number)
        self.append_child(tag_index, index)
        nodes[tag_index].counter += 1
        nodes[index].sub_number = nodes[tag_index].counter
        nodes[index].values = {}
        self.number += 1

        owner = nodes[parent]
        if owner.first_sequ == -1:
            owner.first_sequ = index
        else:
            nodes[owner.last_sequ].next_sequ = index
        owner.last_sequ = index
        return index

    def add_list(self, parent, tag, items, meta, where):
        if not isinstance(items, list):
            self.errors.append(f"{where}: '{tag}' moet een lijst zijn")
            return
        mark = "+" if self.adding_derived else ""   # eigen paden voor afgeleide nodes
        for position, item in enumerate(items, 1):
            self.add_item(parent, tag, item, meta, f"{where}[{mark}{position}]")

    def add_item(self, parent, tag, item, meta, where):
        if not isinstance(item, dict):
            self.errors.append(f"{where}: verwacht properties, geen losse waarde")
            return
        index = self.add_node(parent, tag, "V", item.get("Name", ""))
        self.types[index] = tag
        self.definitions[index] = meta
        self.paths[index] = where
        document = self.documents[index] = {}
        self.documents[parent].setdefault(tag, []).append(document)
        node = self.nodes[index]
        properties = meta.get("properties", [])
        references = meta.get("references", {})
        children = meta.get("children", {})
        node.values = {name: "" for name in properties}

        for name, rule in meta.get("rules", {}).items():
            value = item.get(name)
            text, conditions = rule.get("when", ("", []))
            applies = all(((item.get(other) or meta["rules"].get(other, {}).get("default") or "") in codes)
                          != negate for other, negate, codes in conditions)
            if not applies:
                if value:
                    self.errors.append(f"{where}: {name} mag alleen bij {text}")
            elif value is None or value == "":
                if rule["default"] is not None:
                    node.values[name] = rule["default"]   # niet in documents: blijft een default
                elif rule["required"]:
                    self.errors.append(f"{where}: verplichte property '{name}' ontbreekt")
            elif not isinstance(value, str) or rule["type"] == "REFERENCE":
                continue
            elif rule["codes"] and value not in rule["codes"]:
                self.errors.append(f"{where}: '{value}' is niet toegestaan voor {name} "
                                   f"(wel: {', '.join(rule['codes'])})")
            elif not DATA_TYPES[rule["type"]](value):
                self.errors.append(f"{where}: {name} '{value}' is geen {rule['type']}")
            elif rule["pattern"] and not re.fullmatch(rule["pattern"], value):
                self.errors.append(f"{where}: {name} '{value}' past niet bij het patroon {rule['pattern']}")
            elif rule["unique"]:
                if (tag, name, value) in self.unique:
                    self.errors.append(f"{where}: {name} '{value}' is al in gebruik bij een andere {tag}")
                self.unique.add((tag, name, value))

        # namen met een gereserveerd voorvoegsel mogen alleen door afleiden ontstaan
        label = item.get("Name")
        if "Name" in properties and isinstance(label, str) and not (self.adding_derived or self.derived):
            for prefix in self.prefixes:
                if label.lower().startswith(prefix.lower()):
                    self.errors.append(f"{where}: Name '{label}' begint met het gereserveerde voorvoegsel {prefix}")

        group = meta.get("exactly_one", [])
        if group and sum(1 for name in group if item.get(name)) != 1:
            self.errors.append(f"{where}: vul precies een van {', '.join(group)} in")

        unique = meta.get("key")
        value = item.get(unique) if unique else None
        if isinstance(value, str) and value:
            scope_type, scope = self.keyed[tag], 0
            if scope_type:
                scope = self.owner(index)
                while scope and self.types[scope] != scope_type:
                    scope = self.owner(scope)
            if (tag, scope, value) in self.keys:
                within = f" binnen {scope_type}" if scope_type else ""
                self.errors.append(f"{where}: {tag} met {unique} '{value}' bestaat al{within}")
            else:
                self.keys[(tag, scope, value)] = index

        for key, value in item.items():
            if children.get(key, {}).get("derived_only") and not self.derived:
                self.errors.append(f"{where}: '{key}' wordt afgeleid en mag niet in het model staan")
            elif key in children:
                if key not in document:
                    self.add_derived(index, children, where, only=key)
                self.add_list(index, key, value, children[key], f"{where}.{key}")
            elif not isinstance(value, str):
                self.errors.append(f"{where}: onbekend kindtype of geen tekstwaarde bij '{key}'")
            elif key in properties:
                node.values[key] = document[key] = value
            elif key in references:
                document[key] = value
                pointer = self.add_node(index, key, "P", value)
                self.named[(index, key)] = pointer
                self.pointers.append((pointer, references[key], f"{where}.{key}"))
                self.refs.setdefault(index, {}).setdefault(references[key], pointer)
            else:
                self.errors.append(f"{where}: onbekende property '{key}' bij {tag}")
        self.add_derived(index, children, where)

    def substitute(self, text, context):
        """Vervangt <<TAG.Property>>; context is {tag: nodenummer}."""
        def replace(match):
            tag, dot, name = match.group(1).partition(".")
            if not dot:
                raise ModelError(f"{match.group(0)}: property ontbreekt (bedoel je <<{tag}.Name>>?)")
            if tag not in context:
                raise ModelError(f"{match.group(0)}: '{tag}' is hier niet actief")
            values = self.nodes[context[tag]].values
            if name not in values:
                raise ModelError(f"{match.group(0)}: onbekende property '{name}' bij {tag}")
            return values[name]
        return re.sub(r"<<([^<>]*)>>", replace, text)


if __name__ == "__main__":
    if len(sys.argv) < 3:
        sys.exit("Gebruik: cubegen_yaml.py metamodel.yaml model.yaml [nodefile.csv]")
    try:
        model = YamlModel(sys.argv[1]).read(sys.argv[2])
    except (ModelError, yaml.YAMLError, OSError) as exc:
        sys.exit(f"Error: {exc}")
    print(f"{len(model.nodes)} nodes ingelezen")
    if len(sys.argv) > 3:
        model.dump(sys.argv[3])
