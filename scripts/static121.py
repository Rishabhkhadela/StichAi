"""Pass an offline copy of compose-spec.json as the first argument."""

import json
import sys
from pathlib import Path

import jsonschema
import tree_sitter_powershell as ps
import yaml
from tree_sitter import Language, Parser

out = Path("outputs/phase12.1")
parser = Parser(Language(ps.language()))
windows = {}
for path in Path("scripts").glob("*-windows.ps1"):
    tree = parser.parse(path.read_bytes())
    windows[str(path)] = not tree.root_node.has_error

    def find(node):
        if node.is_error or node.is_missing:
            print(path, node.start_point, node.end_point, node.text[:50])
        for ch in node.children:
            find(ch)

    find(tree.root_node)
print(windows)
(out / "windows_validation.json").write_text(
    json.dumps(
        dict(
            windows_runtime="BLOCKED",
            reason="Linux host. No Windows, PowerShell or WSL2 runtime.",
            tree_sitter_powershell_syntax=windows,
        ),
        indent=2,
    )
)
schema = json.load(open(sys.argv[1]))
files = ["compose.yaml", "compose.low.yaml", "compose.staging.yaml"]
checked = []
for name in files:
    assert Path(name).exists()
    doc = yaml.safe_load(open(name))
    jsonschema.validate(doc, schema)
    for k, v in doc["services"].items():
        if k in ("redis", "postgres"):
            assert not v.get("ports")
        assert all(a.startswith("127.0.0.1:") for a in v.get("ports", []))
    checked.append(name)
print(checked)
(out / "docker_validation.json").write_text(
    json.dumps(
        dict(
            status="BLOCKED",
            reason="No Docker engine socket or CLI. No container build, Compose interpolation, startup or persistence assertion.",
            schema="https://raw.githubusercontent.com/compose-spec/compose-spec/main/schema/compose-spec.json",
            individual_yaml_schema_checks=checked,
            loopback_ports_only=True,
        ),
        indent=2,
    )
)
jsonschema.validate(
    json.load(open("datasets/evaluation/manifest.json")),
    json.load(open("datasets/evaluation/manifest.schema.json")),
)
assert all(windows.values())
