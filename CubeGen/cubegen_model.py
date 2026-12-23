#!/usr/bin/env python3
"""CubeGen - deel 1: modelbestand inlezen (omzetting van CubeGen.pl v2.8.6)."""
import sys
from dataclasses import dataclass, field
from urllib.parse import unquote


@dataclass
class Node:
    type: str = ""
    string: str = ""
    id: str = ""
    number: object = ""
    sub_number: object = ""
    parent: int = -1
    next: int = -1
    first: int = -1
    last: int = -1
    next_sequ: object = ""
    first_sequ: object = ""
    last_sequ: int = -1
    ref: object = ""
    values: list = field(default_factory=list)
    counter: int = 0


def unescape(text):
    return unquote(text, encoding="latin-1")


class Model:
    def __init__(self):
        self.nodes = [Node(type="R", string="Root", id="ROOT", number=0, sub_number=0,
                           first_sequ=-1, next_sequ=-1, ref=0)]
        self.stack = {0: 0}
        self.depth = 0
        self.number = 1
        self.line_count = 0
        self.tag = self.name = self.id = self.rels = self.line_sign = ""

    def new_node(self, **kwargs):
        self.nodes.append(Node(**kwargs))
        return len(self.nodes) - 1

    def append_child(self, parent, child):
        node = self.nodes[parent]
        if node.first > -1:
            self.nodes[node.last].next = child
        else:
            node.first = child
        node.last = child

    def error(self, message):
        print(f"Error[{self.line_count}]: {message}")

    def read(self, path):
        with open(path, encoding="latin-1") as handle:
            for line in handle:
                self.read_line(line)
        self.resolve_references()
        return self

    def read_line(self, line):
        self.line_count += 1
        line = line.replace("\t", "")
        if line.startswith("!"):
            return

        colon = line.find(":")
        rel_sep = -1
        if colon > 1:
            rel_sep = line.find("|")
            if 1 < rel_sep < colon:
                self.rels = line[rel_sep + 1:colon]
                line = line[:rel_sep] + line[colon:]
                colon = rel_sep
            else:
                self.rels = "NONE"
            self.tag = line[1:colon]
            bracket = self.tag.find("[")
            self.id = ""
            if bracket > 1:
                if self.tag.endswith("]"):
                    self.id = self.tag[bracket + 1:-1]
                else:
                    self.error("']' not found at end of tag")
                self.tag = self.tag[:bracket]
        else:
            self.error("':' not found")

        semicolon = line.find(";")
        separator = line.find("|")
        if semicolon > 1:
            end = separator if separator > 1 else semicolon
            self.name = line[colon + 1:end]
        else:
            self.error(f"';' not found in: {line};")

        sign = line[:1]
        if sign in ("+", "=", ">"):
            self.line_sign = sign
            index = self.process_line()
            if separator > -1:
                values = line[separator + 1:semicolon]
                self.nodes[index].values = [unescape(v) for v in values.split("|")]
            if self.rels != "NONE":
                if rel_sep > -1:
                    for rel in self.rels.split("|"):
                        tag, comma, name = rel.partition(",")
                        if not comma:
                            self.error("',' not found in rel spec")
                            continue
                        self.line_sign, self.id = ">", ""
                        self.tag, self.name = tag, name
                        self.process_line()
                if sign == "=":
                    self.depth -= 2
        elif sign == "-":
            self.depth -= 2
        else:
            self.error("no +,- or =")

    def process_line(self):
        """Voegt zo nodig een tagnode toe, en altijd een waarde- of pointernode."""
        nodes = self.nodes
        parent = self.stack[self.depth]
        tag_index = nodes[parent].first
        while tag_index > -1 and nodes[tag_index].string != self.tag:
            tag_index = nodes[tag_index].next
        if tag_index == -1:
            tag_index = self.new_node()
            self.append_child(parent, tag_index)
        tag_node = nodes[tag_index]
        tag_node.parent, tag_node.string, tag_node.type = parent, self.tag, "T"
        self.depth += 1
        self.stack[self.depth] = tag_index

        index = self.new_node(first_sequ=-1, next_sequ=-1)
        self.append_child(tag_index, index)

        owner = nodes[self.stack[self.depth - 1]]
        if owner.first_sequ not in ("", -1):
            nodes[owner.last_sequ].next_sequ = index
        else:
            owner.first_sequ = index
        owner.last_sequ = index

        node = nodes[index]
        node.parent = tag_index
        node.number = self.number
        tag_node.counter += 1
        node.sub_number = tag_node.counter
        self.number += 1

        if self.id and any(n.id == self.id for n in nodes[:index]):
            print(f"Error: Duplicate id '{self.id}'")
            self.id = ""
        node.id = self.id
        node.string = unescape(self.name)
        node.type = "P" if self.line_sign == ">" else "V"

        if self.line_sign == "+" or (self.line_sign == "=" and self.rels != "NONE"):
            self.depth += 1
            self.stack[self.depth] = index
        else:
            self.depth -= 1
        return index

    def resolve_references(self):
        """Lost verwijzingen op en maakt de omgekeerde ('*') verwijzingen."""
        nodes = self.nodes
        for i in range(len(nodes)):
            node = nodes[i]
            if node.type != "P":
                continue
            owner = nodes[node.parent].parent
            tag = "*" + nodes[nodes[owner].parent].string
            node.ref = next((j for j, n in enumerate(nodes) if n.id == node.string), -1)
            if node.ref == -1:
                print(f"Error: reference '{node.string}' not found")
                continue
            target = node.ref
            tag_index = next((j for j, n in enumerate(nodes)
                              if n.string == tag and n.parent == target), -1)
            if tag_index == -1:
                tag_index = self.new_node(type="T", string=tag, parent=target)
                if nodes[target].first == -1:
                    nodes[target].first = tag_index
                else:
                    for n in nodes[:tag_index]:
                        if n.parent == target and n.next == -1:
                            n.next = tag_index
                            break
                nodes[tag_index].first = tag_index + 1
            else:
                for n in nodes:
                    if n.parent == tag_index and n.next == -1:
                        n.next = len(nodes)
                        break
            nodes[tag_index].counter += 1
            self.new_node(type="P", string=nodes[owner].id, number=self.number,
                          sub_number=nodes[tag_index].counter,
                          parent=tag_index, ref=owner)
            self.number += 1

    def dump(self, path):
        with open(path, "w", encoding="latin-1", newline="\n") as out:
            out.write("Nr;Id;Type;String;Node;SubN;Prnt;Next;Frst;NxtS;FstS;Ref;\n")
            for i, n in enumerate(self.nodes):
                row = [i, n.id, n.type, escape(n.string), n.number, n.sub_number,
                       n.parent, n.next, n.first, n.next_sequ, n.first_sequ, n.ref]
                out.write("".join(f"{v};" for v in row) + "\n")


def escape(text):
    for char in '%;"|\r\n\t<>[]':
        text = text.replace(char, f"%{ord(char):02X}")
    return text

if __name__ == "__main__":
    if len(sys.argv) < 2:
        sys.exit("Gebruik: cubegen_model.py model.txt [nodefile.csv]")
    model = Model().read(sys.argv[1])
    print(f"{len(model.nodes)} nodes ingelezen")
    if len(sys.argv) > 2:
        model.dump(sys.argv[2])