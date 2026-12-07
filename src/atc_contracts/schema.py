"""A small JSON Schema (draft 2020-12) checker for the repository's schemas.

It implements only the keywords those schemas use and raises on any other
keyword, so a schema change cannot be silently skipped. The tests and the
release bundler share it; it reads data/schemas/ from a source checkout.
"""

import json
import re
from datetime import date, datetime
from urllib.parse import urlsplit

from .files import REPO_ROOT

SCHEMAS = REPO_ROOT / "data/schemas"
ANNOTATIONS = {"$schema", "$defs", "title", "description"}
TYPES = {
    "object": lambda v: isinstance(v, dict),
    "array": lambda v: isinstance(v, list),
    "string": lambda v: isinstance(v, str),
    "integer": lambda v: type(v) is int,
    "number": lambda v: type(v) in (int, float),
    "boolean": lambda v: type(v) is bool,
    "null": lambda v: v is None,
}


def load(name: str) -> dict:
    return json.loads((SCHEMAS / name).read_text(encoding="utf-8"))


def _format(kind: str, value: str) -> bool:
    try:
        if kind == "date":
            return bool(re.fullmatch(r"\d{4}-\d{2}-\d{2}", value)) and bool(date.fromisoformat(value))
        if kind == "date-time":
            return "T" in value and datetime.fromisoformat(value).tzinfo is not None
    except ValueError:
        return False
    if kind == "uri":
        parts = urlsplit(value)
        return bool(parts.scheme and parts.netloc)
    raise ValueError(f"Unsupported format: {kind}")


def errors(instance, schema: dict, root: dict | None = None, path: str = "$") -> list[str]:
    """Return every violation of schema by instance; an empty list means valid."""
    root = schema if root is None else root
    found = []
    unknown = set(schema) - ANNOTATIONS - {
        "$ref", "type", "const", "enum", "required", "properties", "additionalProperties",
        "items", "prefixItems", "minItems", "maxItems", "minLength", "minimum", "maximum",
        "exclusiveMinimum", "pattern",
        "format", "if", "then", "else",
    }
    if unknown:
        raise ValueError(f"Unsupported schema keywords at {path}: {sorted(unknown)}")
    if "$ref" in schema:
        target = root
        for part in schema["$ref"].removeprefix("#/").split("/"):
            target = target[part]
        found += errors(instance, target, root, path)
    if "type" in schema:
        kinds = schema["type"] if isinstance(schema["type"], list) else [schema["type"]]
        if not any(TYPES[kind](instance) for kind in kinds):
            return found + [f"{path}: expected {kinds}, got {type(instance).__name__}"]
    if "const" in schema and (instance != schema["const"] or type(instance) is not type(schema["const"])):
        found.append(f"{path}: expected {schema['const']!r}")
    if "enum" in schema and not any(instance == option and type(instance) is type(option)
                                    for option in schema["enum"]):
        found.append(f"{path}: {instance!r} not in {schema['enum']}")
    if isinstance(instance, dict):
        properties = schema.get("properties", {})
        for name in schema.get("required", []):
            if name not in instance:
                found.append(f"{path}: missing {name}")
        for name, value in instance.items():
            if name in properties:
                found += errors(value, properties[name], root, f"{path}.{name}")
            elif schema.get("additionalProperties") is False:
                found.append(f"{path}: unexpected {name}")
            elif isinstance(schema.get("additionalProperties"), dict):
                found += errors(value, schema["additionalProperties"], root, f"{path}.{name}")
    if isinstance(instance, list):
        if len(instance) < schema.get("minItems", 0):
            found.append(f"{path}: fewer than {schema['minItems']} items")
        if "maxItems" in schema and len(instance) > schema["maxItems"]:
            found.append(f"{path}: more than {schema['maxItems']} items")
        prefix = schema.get("prefixItems", [])
        for index, item in enumerate(instance):
            if index < len(prefix):
                found += errors(item, prefix[index], root, f"{path}[{index}]")
            elif schema.get("items") is False:
                found.append(f"{path}[{index}]: unexpected item")
            elif "items" in schema:
                found += errors(item, schema["items"], root, f"{path}[{index}]")
    if isinstance(instance, str):
        if len(instance) < schema.get("minLength", 0):
            found.append(f"{path}: shorter than {schema['minLength']}")
        if "pattern" in schema and not re.search(schema["pattern"], instance):
            found.append(f"{path}: does not match {schema['pattern']}")
        if "format" in schema and not _format(schema["format"], instance):
            found.append(f"{path}: not a {schema['format']}")
    if type(instance) in (int, float):
        if "minimum" in schema and instance < schema["minimum"]:
            found.append(f"{path}: below {schema['minimum']}")
        if "maximum" in schema and instance > schema["maximum"]:
            found.append(f"{path}: above {schema['maximum']}")
        if "exclusiveMinimum" in schema and instance <= schema["exclusiveMinimum"]:
            found.append(f"{path}: not above {schema['exclusiveMinimum']}")
    if "if" in schema:
        branch = "then" if not errors(instance, schema["if"], root, path) else "else"
        if branch in schema:
            found += errors(instance, schema[branch], root, path)
    return found
