# CubeGen

CubeGen is a model-driven text generator. It reads a meta model, a model and a template, and writes text such as code or documentation.

This Python version succeeds the Perl script `CubeGen.pl`. It is a first version and supports only part of the original template language. Messages and code comments are currently in Dutch.

## Requirements

Python 3.7 or later with PyYAML. On Ubuntu:

```bash
sudo apt install python3 python3-yaml
```

## Usage

```
python3 cubegen.py <metamodel.yaml> <model.yaml> <template.cgt> [output]
```

Without `output`, the result is written to the screen. An example run, from `Systems/CubeTest`:

```bash
./generate_test.sh
```

This generates `test.txt` from `Templates/Test.cgt`.

## Files

| File | Purpose |
|---|---|
| `cubegen.py` | Generator: command line |
| `cubegen_derive.py` | Writes a model with its derived nodes |
| `cubegen_template.py` | Parses, checks and executes templates |
| `cubegen_yaml.py` | Loads and validates the meta model and the YAML model |
| `cubegen_model.py` | Node structure, and the reader for the old Cube model format |
| `CubeMetaModel.yaml` | Meta model for Cube models |

## Meta model

The meta model defines what a model may contain. It starts with `CUBEMODEL` (`Name`, `Version`) and holds nested `META_TYPE` entries.

```yaml
CUBEMODEL:
  Name: Example
  Version: "1.0"

  META_TYPE:
    - Name: TYPE
      Recursive: true
      PROPERTY:
        - Name: Name
          Required: true
```

| Key | Meaning |
|---|---|
| `META_TYPE` | A node type; nesting defines which child types are allowed |
| `Recursive: true` | The type may contain itself |
| `Key` | Property that identifies a node of this type: required, unique in the whole model and used by references |
| `KeyScope` | Type within which the `Key` is unique, instead of the whole model. A reference is searched in the enclosing node of that type or, if there is none, in the node of that type referred to by an enclosing node |
| `When` | On a property: the property is only allowed, and `Required` and `Default` only apply, if the condition holds: `Name=A,B` (one of), `Name!=A,B` (none of), combined with ` AND `. A default of `Name` counts as its value |
| `DerivedFirst` | `true` if derived nodes come before the specified ones |
| `Cycle` | On a type: `Parent`, `Min` and `RecursiveMin` name the properties of a recursive relation. The parent (default the type itself) must be the type or a descendant, and at least one relation in the cycle must have minimum `0` |
| `Default` | On a property: the value if the model does not give one |
| `Unique: true` | On a property: the value occurs only once for this type |
| `Pattern` | On a property: regular expression the value must match |
| `ReservedPrefix` | On `CUBEMODEL`: prefixes that a `Name` in the model may not start with, ignoring case; derived names may |
| `Derivation` | Template that creates the nodes of this type, see below |
| `DerivedOnly` | `true` if the nodes are only created by the `Derivation` |
| `ExactlyOne` | List of properties of which exactly one must have a value |
| `PROPERTY` | A property of the type |
| `DataType` | `STRING` (default), `INTEGER`, `DECIMAL`, `DATE` (`YYYY-MM-DD`) or `REFERENCE` |
| `Required: true` | The property must have a value |
| `VALUE` | List of permitted values, each with a `Code` and optional `Description` |
| `Reference` | Target type of a `REFERENCE` property |

### Derivation

CubeGen creates nodes of a type with `Derivation` while loading: for every node of the parent type the template is executed, and its output is read as a YAML list of child nodes. The result is validated like any other input.

The derived nodes are added to the nodes written in the model. With `DerivedOnly: true` the type cannot be written in the model.

```yaml
- Name: ATTRIBUTE_ELEMENT
  Derivation: |
    [[LOOP,Domain]][[LOOP,INFORMATION_TYPE_ELEMENT]]
    - Name: <<ATTRIBUTE.Name>>[[IF:COUNT()>1]]<<INFORMATION_TYPE_ELEMENT.Name>>[[ENDIF]]
      Element: <<INFORMATION_TYPE_ELEMENT.Name>>[[ENDLOOP,INFORMATION_TYPE_ELEMENT]][[ENDLOOP,Domain]]
```

The parent node and the nodes enclosing it can be used as `TAG`. Derivations run in rounds. Each round builds the model from the input and the output of the previous round, until the output no longer changes. A derivation can therefore use nodes and references created by other derivations, in any order. Errors are reported for the final round only. A derivation that keeps changing is reported after 20 rounds, for example one that creates a node only if it does not exist yet. Values are inserted as they are; put quotes around a value that YAML could misread. A recursive type cannot be derived.

To write the model including the derived nodes, run:

```bash
python3 cubegen_derive.py CubeMetaModel.yaml CubeModel.yaml
```

This creates `CubeModel.derived.yaml` next to the model. A file ending in `.derived.yaml` may contain derived nodes and is not derived again. Do not edit it: change the model and write it again. Comments of the model are not copied.

## Model

A model is a YAML file. A key with a list creates child nodes of that type; other keys are properties.

```yaml
BUSINESS_OBJECT_TYPE:
  - Name: Customer
    TYPE:
      - Name: Customer
        Code: CUS
```

A reference holds the `Key` value of the target node, for example `Domain: Postcode` or `ReferenceType: Customer`. The target type must have a `Key`.

## Templates

| Syntax | Meaning |
|---|---|
| `[[* text *]]` | Comment |
| `<<TAG.Property>>` | Value of a property of the node in the enclosing loop over `TAG` |
| `<<TAG.Property:F>>` | The same value, converted with format `F` |
| `[[LOOP,TAG]]` ... `[[ENDLOOP,TAG]]` | Repeat for each direct child of type `TAG` |
| `[[IF:condition]]` ... `[[ENDIF]]` | Include the text if the condition holds for the innermost loop |
| `[[IF,TAG:condition]]` ... `[[ENDIF]]` | The same for the enclosing loop over `TAG` |
| `[[LOOP,TAG.Type]]` ... `[[ENDLOOP,Type]]` | Repeat for each child of type `Type` of the node in the enclosing loop over `TAG` |
| `[[REPEAT]]` | Execute the innermost loop again for the children of the current node |
| `[[REPEAT,TAG]]` | The same for the enclosing loop over `TAG` |

Example:

```
Business objects:[[LOOP,BUSINESS_OBJECT_TYPE]][[LOOP,TYPE]]
- <<TYPE.Name>> (<<TYPE.Code>>)[[ENDLOOP,TYPE]][[ENDLOOP,BUSINESS_OBJECT_TYPE]]
End
```

Formats are case-sensitive:

| Format | Conversion | `NummerDeel` | `ORDER_REGEL` |
|---|---|---|---|
| `U` | Upper case | `NUMMERDEEL` | `ORDER_REGEL` |
| `L` | Lower case | `nummerdeel` | `order_regel` |
| `C` | Camel case with a leading capital, underscores removed | `NummerDeel` | `OrderRegel` |
| `_U` | Underscores between words, upper case | `NUMMER_DEEL` | `ORDER_REGEL` |
| `_L` | Underscores between words, lower case | `nummer_deel` | `order_regel` |

`C` lowercases only the parts that are written entirely in capitals.

Line breaks and whitespace are copied to the output as written.

A loop visits one level. For a recursive type, nest a loop for each level you want to show.

A loop over a reference property enters the target node, including its child types:

```
[[LOOP,Domain]]<<Domain.Name>>[[LOOP,INFORMATION_TYPE_ELEMENT]] <<INFORMATION_TYPE_ELEMENT.Name>>[[ENDLOOP,INFORMATION_TYPE_ELEMENT]][[ENDLOOP,Domain]]
```

A reference cannot be used as a value: `<<ATTRIBUTE.Domain>>` is an error.

If a value has more than one line, the following lines get the same indentation as the line with `<<...>>`.

## Repeat

`REPEAT` handles types that contain themselves, to any depth. It inserts the body of the loop for the children of the same type. With `:nSP` or `:nTAB` every inserted line gets `n` spaces or tabs more for each level. YAML does not allow tabs for indentation, so use `SP` there.

```
[[LOOP,TYPE]]
- Name: <<TYPE.Name>>[[IF:COUNT(TYPE)>0]]
  META_TYPE:[[REPEAT:4SP]][[ENDIF]][[ENDLOOP,TYPE]]
```

`FIRST`, `LAST` and `COUNT()` apply to each level separately.

## Conditions

| Condition | True if |
|---|---|
| `FIRST` | the node is the first one of the loop |
| `LAST` | the node is the last one of the loop |
| `COUNT()>1` | the loop has more than one node |
| `COUNT(TYPE)>1` | the node has more than one child of type `TYPE`; a reference property counts as 0 or 1 |
| `TAG.Property=value` | the property of the node in the loop over `TAG` has this value |
| `.Property=value` | the same for the current node |

`[[IF,TAG:.Property=value]]` is the same as `[[IF:TAG.Property=value]]`. Values are case-sensitive, and an empty value matches a property without a value.

`COUNT` compares with `=`, `>` or `<`. A `!` in front negates a condition, for example `!LAST`. `AND` and `OR` are not supported; nest `IF` blocks for `AND`.

```
[[LOOP,ATTRIBUTE]][[IF:FIRST]](
[[ENDIF]]  <<ATTRIBUTE.Name>>[[IF:!LAST]],
[[ENDIF]][[IF:LAST]]
)[[ENDIF]][[ENDLOOP,ATTRIBUTE]]
```

## Rules and errors

- Type and property names are case-sensitive.
- `<<TAG>>` without a property is an error.
- Loop tags and properties are checked against the meta model before generating, even if a loop has no items.
- Model errors (missing or invalid values, unknown keys, duplicate names, unresolved references) are reported together.

## Not yet supported

Loop conditions and the other commands of the Perl version, such as `VALUE`, `SEQUENCE`, `FOR`, `TEMPLATE`, `TEXT` and includes. Reverse references cannot be used in templates yet.
