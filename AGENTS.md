# Instructions for coding agents

CubeNext contains CubeGen, a model-driven text generator written in Python. It is the successor of the Perl script `CubeGen.pl`. See `CubeGen/README.md` for usage, the meta model, the model format and the template syntax.

## Layout

- `CubeGen/`: the generator and the meta model
- `Systems/<system>/`: models and generate scripts per system
- `Templates/`: templates (`.cgt`)

## Design rules

- Type and property names are case-sensitive.
- Templates refer to properties by name (`<<TYPE.Name>>`), never by position.
- The meta model defines what a model may contain. Do not hard-code type or property names in the generator. `Id` and `Name` are the exceptions.
- Errors must be clear and must not be silently ignored.

## Conventions

- Python 3.7 or later; the only external dependency is PyYAML.
- Messages and code comments are currently in Dutch. Documentation is in English.
- Shell scripts target Ubuntu, use LF line endings and must be executable.
- Keep `CubeGen/README.md` up to date when behaviour changes.

## Testing

```bash
bash CubeGen/Test/test.sh
bash Systems/CubeTest/generate_test.sh
```

`test.sh` generates `CubeGen/Test/test.txt` and compares it with `result.txt`. Change `result.txt` only when a change in output is intended.

Both scripts must finish without errors. Check `Systems/CubeTest/test.txt` for unexpected changes in the output.
