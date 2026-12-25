#!/usr/bin/env python3
"""Checks openapi/calada.yaml: the file, its examples, and the formats it shares with the services."""
import pathlib
import sys
from collections.abc import Iterator

import yaml
from jsonschema import Draft202012Validator
from jsonschema.exceptions import best_match
from openapi_spec_validator import OpenAPIV31SpecValidator
from referencing import Registry
from referencing.jsonschema import DRAFT202012

ROOT = pathlib.Path(__file__).resolve().parent.parent
API = "urn:calada"
METHODS = {"get", "put", "post", "delete", "patch"}
RULES = ("type", "enum", "pattern", "minLength", "maxLength", "minimum", "maximum")


class Loader(yaml.SafeLoader):
    """Keeps dates as text, as in JSON, and refuses a key written twice."""

    def construct_mapping(self, node, deep=False):
        keys = [self.construct_object(key, deep=True) for key, _ in node.value]
        twice = {key for key in keys if keys.count(key) > 1}
        if twice:
            raise yaml.constructor.ConstructorError(None, None, f"written twice: {twice}", node.start_mark)
        return super().construct_mapping(node, deep)


Loader.yaml_implicit_resolvers = {
    first: [(tag, regexp) for tag, regexp in resolvers if tag != "tag:yaml.org,2002:timestamp"]
    for first, resolvers in yaml.SafeLoader.yaml_implicit_resolvers.items()
}


def load(path: str) -> dict:
    return yaml.load((ROOT / path).read_text(), Loader)


def pointer(parts: tuple) -> str:
    return "#/" + "/".join(str(part).replace("~", "~0").replace("/", "~1") for part in parts)


def walk(node, parts: tuple = ()) -> Iterator[tuple[tuple, dict]]:
    if isinstance(node, dict):
        yield parts, node
        for key, value in node.items():
            yield from walk(value, (*parts, key))
    elif isinstance(node, list):
        for index, value in enumerate(node):
            yield from walk(value, (*parts, index))


def resolve(api: dict, node: dict) -> dict:
    while "$ref" in node:
        target = api
        for part in node["$ref"].removeprefix("#/").split("/"):
            target = target[part.replace("~1", "/").replace("~0", "~")]
        node = target
    return node


def examples_of(api: dict, holder: dict) -> list:
    if "example" in holder:
        return [holder["example"]]
    return [resolve(api, example)["value"] for example in holder.get("examples", {}).values()]


def example_problems(api: dict) -> Iterator[str]:
    registry = Registry().with_resource(API, DRAFT202012.create_resource(api))
    for parts, holder in walk(api):
        is_body = len(parts) > 1 and parts[-2] == "content"
        is_parameter = "in" in holder and "schema" in holder
        if not (is_body or is_parameter):
            continue
        validator = Draft202012Validator(
            {"$ref": API + pointer((*parts, "schema"))},
            registry=registry,
            format_checker=Draft202012Validator.FORMAT_CHECKER,
        )
        examples = examples_of(api, holder)
        if not examples:
            yield f"{pointer(parts)}: no example"
        for example in examples:
            if error := best_match(validator.iter_errors(example)):
                yield f"{pointer(parts)}: {error.json_path}: {error.message}"


def status_problems(api: dict) -> Iterator[str]:
    for path, item in api["paths"].items():
        for method in METHODS & item.keys():
            for status, response in item[method]["responses"].items():
                for body in resolve(api, response).get("content", {}).values():
                    for example in examples_of(api, body):
                        if "code" in example and status not in ("default", str(example["status"])):
                            yield f"{method} {path}: status {example['status']} is in the {status} response"


def format_problems(api: dict) -> Iterator[str]:
    schemas = api["components"]["schemas"]
    common = load("common/service.yaml")["spec"]
    database = load("crds/postgres.yaml")["spec"]["versions"][0]["schema"]["openAPIV3Schema"]
    database = database["properties"]["spec"]["properties"]
    resources = common["resources"]["properties"]
    access = common["access"]["items"]["properties"]

    def or_zero(quantity: dict) -> dict:
        return {**quantity, "pattern": f"^(0|{quantity['pattern'][1:-1]})$"}

    pairs = {
        "Cpu": (schemas["Cpu"], resources["cpu"]),
        "Memory": (schemas["Memory"], resources["memory"]),
        "Storage": (schemas["Storage"], resources["storage"]),
        "MemoryTotal": (schemas["MemoryTotal"], or_zero(resources["memory"])),
        "StorageTotal": (schemas["StorageTotal"], or_zero(resources["storage"])),
        "BeneficiaryKind": (schemas["BeneficiaryKind"], access["kind"]),
        "BeneficiaryId": (schemas["BeneficiaryId"], access["name"]),
        "AccessRole": (schemas["AccessRole"], access["role"]),
        "RetainDays": (schemas["RetainDays"], common["deletion"]["properties"]["retainDays"]),
        "Version": (schemas["Version"], database["version"]),
        "Copies": (schemas["Copies"], database["replicas"]),
        "BackupSchedule": (schemas["BackupSchedule"], database["backup"]["properties"]["schedule"]),
        "BackupRetentionDays": (schemas["BackupRetentionDays"], database["backup"]["properties"]["retentionDays"]),
    }
    for name, (actual, expected) in pairs.items():
        for rule in RULES:
            if actual.get(rule) != expected.get(rule):
                yield f"{name}: {rule} is {actual.get(rule)}, the services use {expected.get(rule)}"

    creation = schemas["CreateDatabase"]["properties"]
    backup = schemas["NewBackupSettings"]["properties"]
    defaults = {
        "copies": (creation["copies"], database["replicas"]),
        "retainDays": (creation["retainDays"], common["deletion"]["properties"]["retainDays"]),
        **{name: (backup[name], expected) for name, expected in database["backup"]["properties"].items()},
    }
    for name, (actual, expected) in defaults.items():
        if actual.get("default") != expected["default"]:
            yield f"{name}: default is {actual.get('default')}, the services use {expected['default']}"


def main() -> int:
    api = load("openapi/calada.yaml")
    found = [f"{error.json_path}: {error.message}" for error in OpenAPIV31SpecValidator(api).iter_errors()]
    if not found:
        found = [*example_problems(api), *status_problems(api), *format_problems(api)]
    print(f"{'FAIL' if found else 'ok  '} openapi/calada.yaml")
    for problem in found:
        print(f"     {problem}")
    return int(bool(found))


if __name__ == "__main__":
    sys.exit(main())
