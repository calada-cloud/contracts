#!/usr/bin/env python3
"""Checks that every CRD follows common/service.yaml. Needs PyYAML."""
import pathlib
import sys

import yaml

ROOT = pathlib.Path(__file__).resolve().parent.parent


def problems(path: pathlib.Path, common: dict) -> list[str]:
    crd = yaml.safe_load(path.read_text())
    found = []
    if not crd["metadata"].get("labels", {}).get("calada.cloud/service"):
        found.append("label calada.cloud/service is missing")
    if crd["spec"]["scope"] != "Namespaced":
        found.append("scope must be Namespaced")
    if "calada" not in crd["spec"]["names"].get("categories", []):
        found.append("category calada is missing")
    for version in crd["spec"]["versions"]:
        where = version["name"]
        if "status" not in version.get("subresources", {}):
            found.append(f"{where}: status subresource is missing")
        root = version["schema"]["openAPIV3Schema"]["properties"]
        for part in ("spec", "status"):
            fields = root.get(part, {}).get("properties", {})
            for name, expected in common[part].items():
                if name not in fields:
                    if name in common["required"][part]:
                        found.append(f"{where}: {part}.{name} is missing")
                elif fields[name] != expected:
                    found.append(f"{where}: {part}.{name} differs from common/service.yaml")
    return found


def main() -> int:
    common = yaml.safe_load((ROOT / "common/service.yaml").read_text())
    failed = False
    for path in sorted((ROOT / "crds").glob("*.yaml")):
        found = problems(path, common)
        failed |= bool(found)
        print(f"{'FAIL' if found else 'ok  '} {path.relative_to(ROOT)}")
        for problem in found:
            print(f"     {problem}")
    return int(failed)


if __name__ == "__main__":
    sys.exit(main())
