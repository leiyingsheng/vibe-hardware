# Vibe Hardware

*From an idea to a KiCad board, in your own words.*

[简体中文](README.zh-CN.md) · [Entry skill](skills/hardware-design/SKILL.md) · [Sources](skills/hardware-design/references/sources.md)

This KiCad 10 toolkit combines 14 specialist guides with one coordinating skill. The guides cover design decisions from requirements through bring-up. The Python entry point creates projects, prepares editable copies, and checks populated designs. It does not synthesize arbitrary circuits or certify a board.

## Quick start

Copy selected folders under skills into ~/.codex/skills/. Keep existing installations if names collide. Use Python 3.10+, PyYAML 6 and KiCad 10 CLI on PATH. Run these commands from the repository root in a fresh workspace.

```bash
python3 -m pip install -r requirements.txt
tool=skills/hardware-design/scripts/run.py
python3 -B "$tool" new ./Example --demo
python3 -B "$tool" review Example/Example.kicad_pro ./report
python3 -B "$tool" continue Example/Example.kicad_pro ./change
python3 -B "$tool" review change/design/Example.kicad_pro ./comparison --baseline change/before.xml
PYTHONPATH=skills/hardware-design/scripts python3 -B -m unittest discover -s tests -v
```

Use new without --demo for an empty two-layer project. Add --size 80 60 for a rectangular outline in mm. The divider demo uses two equal resistors and three exposed probe pads. It is a synthetic workflow example with no assigned operating ratings.

For an existing project, init creates an optional project-local 资料/设计规则/hardware-design.yaml without replacing a file. The project field must match the file stem. Use pcb for geometry and named nets, schematic for wire groups and assembly, and apart for courtyard gaps. Check the [example profile](examples/divider/资料/设计规则/hardware-design.yaml). Keep actual project data and reports private.

Read summary.json, unchecked fields, and underlying KiCad reports. Exit 0 means screening completed. Exit 2 or a missing summary indicates incomplete analysis. The entry point expects matching root filenames, local sheets with unique basenames, and saved copper fills. Verify dependencies and measurements before release. The distribution includes five third-party MIT notices alongside the corresponding tools. See [LICENSE](LICENSE).
