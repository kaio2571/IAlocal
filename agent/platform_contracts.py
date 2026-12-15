#!/usr/bin/env python3
"""Dependency-free validator for the versioned IAlocal Agent Platform contracts.

This module validates data shape only. It does not authenticate principals,
authorize capabilities, issue grants, apply patches, or execute commands.
"""
from __future__ import annotations

import argparse
import json
import re
import sys
import threading
from datetime import datetime
from pathlib import Path
from typing import Any
from urllib.parse import urlsplit

SCHEMA_FILENAME = "agent-platform-contracts-v0.2.0.schema.json"
DRAFT_2020_12 = "https://json-schema.org/draft/2020-12/schema"
MAX_VALIDATION_DEPTH = 64
MAX_REPORTED_ISSUES = 100

_SCHEMA_KEYWORDS = {
    "$schema", "$id", "$defs", "$ref", "title", "description", "default",
    "type", "required", "properties", "additionalProperties", "items",
    "enum", "const", "pattern", "format", "minLength", "maxLength",
    "minimum", "maximum", "exclusiveMinimum", "minItems", "maxItems",
    "uniqueItems", "oneOf", "allOf", "if", "then",
}
_SCHEMA_LOCK = threading.RLock()
_SCHEMA_CACHE: dict[tuple[str, int, int], dict[str, Any]] = {}


class ContractSchemaError(RuntimeError):
    """The installed contract schema is missing, malformed, or unsupported."""


class ContractValidationError(ValueError):
    """A contract record does not satisfy the selected versioned schema."""

    def __init__(self, issues: list[str]) -> None:
        self.issues = tuple(issues[:MAX_REPORTED_ISSUES])
        suffix = "" if len(issues) <= MAX_REPORTED_ISSUES else " (additional issues omitted)"
        super().__init__("; ".join(self.issues) + suffix)


def _schema_node_errors(node: Any, location: str = "$") -> list[str]:
    if isinstance(node, bool):
        return []
    if not isinstance(node, dict):
        return [location + ": schema node must be an object or boolean"]

    errors: list[str] = []
    unknown = sorted(set(node) - _SCHEMA_KEYWORDS)
    if unknown:
        errors.append(location + ": unsupported schema keyword(s): " + ", ".join(unknown))

    properties = node.get("properties")
    if properties is not None:
        if not isinstance(properties, dict):
            errors.append(location + ".properties: expected object")
        else:
            for name, child in properties.items():
                errors.extend(_schema_node_errors(child, location + ".properties." + str(name)))

    definitions = node.get("$defs")
    if definitions is not None:
        if not isinstance(definitions, dict):
            errors.append(location + ".$defs: expected object")
        else:
            for name, child in definitions.items():
                errors.extend(_schema_node_errors(child, location + ".$defs." + str(name)))

    for key in ("items", "additionalProperties", "if", "then"):
        child = node.get(key)
        if isinstance(child, (dict, bool)):
            errors.extend(_schema_node_errors(child, location + "." + key))
        elif child is not None and key in {"items", "additionalProperties"}:
            errors.append(location + "." + key + ": expected schema object or boolean")

    for key in ("oneOf", "allOf"):
        children = node.get(key)
        if children is not None:
            if not isinstance(children, list) or not children:
                errors.append(location + "." + key + ": expected non-empty array")
            else:
                for index, child in enumerate(children):
                    errors.extend(_schema_node_errors(child, location + "." + key + "[" + str(index) + "]"))

    return errors


def _resolve_ref(root: dict[str, Any], ref: str) -> Any:
    if not isinstance(ref, str) or not ref.startswith("#/"):
        raise ContractSchemaError("external_schema_reference_not_supported")
    current: Any = root
    for raw in ref[2:].split("/"):
        token = raw.replace("~1", "/").replace("~0", "~")
        if not isinstance(current, dict) or token not in current:
            raise ContractSchemaError("schema_reference_not_found:" + ref)
        current = current[token]
    return current


def _load_schema(schema_path: str | Path | None = None) -> dict[str, Any]:
    path = Path(schema_path) if schema_path is not None else Path(__file__).with_name(SCHEMA_FILENAME)
    if path.is_symlink():
        raise ContractSchemaError("contract_schema_symlink_rejected")
    try:
        resolved = path.resolve(strict=True)
        stat = resolved.stat()
        key = (str(resolved), stat.st_mtime_ns, stat.st_size)
        with _SCHEMA_LOCK:
            cached = _SCHEMA_CACHE.get(key)
            if cached is not None:
                return cached
        document = json.loads(resolved.read_text(encoding="utf-8"))
    except (OSError, UnicodeError, json.JSONDecodeError) as exc:
        raise ContractSchemaError("contract_schema_unavailable_or_invalid") from exc

    if not isinstance(document, dict) or document.get("$schema") != DRAFT_2020_12:
        raise ContractSchemaError("contract_schema_draft_unsupported")
    issues = _schema_node_errors(document)
    if issues:
        raise ContractSchemaError("contract_schema_uses_unsupported_features: " + "; ".join(issues[:8]))
    if document.get("properties", {}).get("schema_version", {}).get("const") != "0.2.0":
        raise ContractSchemaError("contract_schema_version_mismatch")
    if document.get("properties", {}).get("contract_version", {}).get("const") != "0.2.0":
        raise ContractSchemaError("contract_version_mismatch")
    with _SCHEMA_LOCK:
        _SCHEMA_CACHE[key] = document
    return document


def _matches_type(value: Any, expected: str) -> bool:
    if expected == "object":
        return isinstance(value, dict)
    if expected == "array":
        return isinstance(value, list)
    if expected == "string":
        return isinstance(value, str)
    if expected == "boolean":
        return isinstance(value, bool)
    if expected == "integer":
        return isinstance(value, int) and not isinstance(value, bool)
    if expected == "number":
        return isinstance(value, (int, float)) and not isinstance(value, bool)
    if expected == "null":
        return value is None
    return False


def _json_equal(left: Any, right: Any) -> bool:
    if isinstance(left, bool) or isinstance(right, bool):
        return type(left) is type(right) and left == right
    return type(left) is type(right) and left == right


def _format_valid(value: str, format_name: str) -> bool:
    if format_name == "date-time":
        if not re.fullmatch(r"\d{4}-\d{2}-\d{2}T\d{2}:\d{2}:\d{2}(?:\.\d+)?(?:Z|[+-]\d{2}:\d{2})", value):
            return False
        try:
            parsed = datetime.fromisoformat(value[:-1] + "+00:00" if value.endswith("Z") else value)
            return parsed.tzinfo is not None and parsed.utcoffset() is not None
        except ValueError:
            return False
    if format_name == "uri":
        if any(char.isspace() for char in value):
            return False
        try:
            parsed = urlsplit(value)
            return bool(parsed.scheme) and not any(ord(char) < 0x20 for char in value)
        except ValueError:
            return False
    return True


def _validate(
    value: Any,
    schema: Any,
    root: dict[str, Any],
    path: str,
    depth: int = 0,
) -> list[str]:
    if depth > MAX_VALIDATION_DEPTH:
        return [path + ": maximum schema depth exceeded"]
    if schema is True:
        return []
    if schema is False:
        return [path + ": value rejected by false schema"]
    if not isinstance(schema, dict):
        return [path + ": invalid schema node"]

    errors: list[str] = []
    ref = schema.get("$ref")
    if ref is not None:
        try:
            target = _resolve_ref(root, ref)
        except ContractSchemaError as exc:
            return [path + ": " + str(exc)]
        errors.extend(_validate(value, target, root, path, depth + 1))

    for child in schema.get("allOf", []):
        errors.extend(_validate(value, child, root, path, depth + 1))

    one_of = schema.get("oneOf")
    if one_of is not None:
        matches = sum(1 for child in one_of if not _validate(value, child, root, path, depth + 1))
        if matches != 1:
            errors.append(path + ": expected exactly one matching schema (matched " + str(matches) + ")")

    condition = schema.get("if")
    if condition is not None and not _validate(value, condition, root, path, depth + 1):
        then_schema = schema.get("then")
        if then_schema is not None:
            errors.extend(_validate(value, then_schema, root, path, depth + 1))

    expected_type = schema.get("type")
    if expected_type is not None:
        expected_types = expected_type if isinstance(expected_type, list) else [expected_type]
        if not any(_matches_type(value, item) for item in expected_types):
            errors.append(path + ": expected type " + "|".join(expected_types))
            return errors

    if "const" in schema and not _json_equal(value, schema["const"]):
        errors.append(path + ": value does not match const")
    if "enum" in schema and not any(_json_equal(value, item) for item in schema["enum"]):
        errors.append(path + ": value is not in enum")

    if isinstance(value, str):
        if "minLength" in schema and len(value) < schema["minLength"]:
            errors.append(path + ": string shorter than minLength")
        if "maxLength" in schema and len(value) > schema["maxLength"]:
            errors.append(path + ": string longer than maxLength")
        if "pattern" in schema:
            try:
                if re.search(schema["pattern"], value) is None:
                    errors.append(path + ": string does not match pattern")
            except re.error as exc:
                raise ContractSchemaError("invalid_schema_pattern") from exc
        if "format" in schema and not _format_valid(value, schema["format"]):
            errors.append(path + ": invalid " + str(schema["format"]) + " format")

    if isinstance(value, (int, float)) and not isinstance(value, bool):
        if "minimum" in schema and value < schema["minimum"]:
            errors.append(path + ": number below minimum")
        if "maximum" in schema and value > schema["maximum"]:
            errors.append(path + ": number above maximum")
        if "exclusiveMinimum" in schema and value <= schema["exclusiveMinimum"]:
            errors.append(path + ": number does not exceed exclusiveMinimum")

    if isinstance(value, list):
        if "minItems" in schema and len(value) < schema["minItems"]:
            errors.append(path + ": array shorter than minItems")
        if "maxItems" in schema and len(value) > schema["maxItems"]:
            errors.append(path + ": array longer than maxItems")
        if schema.get("uniqueItems") is True:
            encoded = [json.dumps(item, ensure_ascii=False, sort_keys=True, separators=(",", ":")) for item in value]
            if len(encoded) != len(set(encoded)):
                errors.append(path + ": array items must be unique")
        item_schema = schema.get("items")
        if item_schema is not None:
            for index, item in enumerate(value):
                errors.extend(_validate(item, item_schema, root, path + "[" + str(index) + "]", depth + 1))

    if isinstance(value, dict):
        required = schema.get("required", [])
        for name in required:
            if name not in value:
                errors.append(path + "." + name + ": required property missing")
        properties = schema.get("properties", {})
        for name, child in properties.items():
            if name in value:
                errors.extend(_validate(value[name], child, root, path + "." + name, depth + 1))
        additional = schema.get("additionalProperties", True)
        for name, item in value.items():
            if name not in properties:
                if additional is False:
                    errors.append(path + "." + name + ": additional property is not allowed")
                elif isinstance(additional, dict):
                    errors.extend(_validate(item, additional, root, path + "." + name, depth + 1))

    return errors[:MAX_REPORTED_ISSUES]


def schema_metadata(schema_path: str | Path | None = None) -> dict[str, Any]:
    schema = _load_schema(schema_path)
    return {
        "schema_version": schema["properties"]["schema_version"]["const"],
        "contract_version": schema["properties"]["contract_version"]["const"],
        "entity_types": tuple(schema["properties"]["entity_type"]["enum"]),
        "validation_does_not_authorize": True,
    }


def validate_envelope(
    envelope: Any,
    *,
    schema_path: str | Path | None = None,
) -> None:
    """Validate one versioned {schema_version, contract_version, entity_type, record} envelope."""
    schema = _load_schema(schema_path)
    issues = _validate(envelope, schema, schema, "$")
    if issues:
        raise ContractValidationError(issues)


def validate_record(
    entity_type: str,
    record: Any,
    *,
    schema_path: str | Path | None = None,
) -> None:
    """Validate a record by wrapping it in the canonical v0.2.0 envelope."""
    validate_envelope(
        {
            "schema_version": "0.2.0",
            "contract_version": "0.2.0",
            "entity_type": entity_type,
            "record": record,
        },
        schema_path=schema_path,
    )


def validate_file(
    file_path: str | Path,
    *,
    schema_path: str | Path | None = None,
) -> None:
    """Read and validate one UTF-8 JSON envelope from disk."""
    try:
        envelope = json.loads(Path(file_path).read_text(encoding="utf-8"))
    except (OSError, UnicodeError, json.JSONDecodeError) as exc:
        raise ContractValidationError(["$: input file is unavailable or invalid JSON"]) from exc
    validate_envelope(envelope, schema_path=schema_path)


def _main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Validate IAlocal Agent Platform contract records.")
    parser.add_argument("json_file", nargs="?", help="UTF-8 JSON envelope to validate")
    parser.add_argument("--schema-info", action="store_true", help="Print the installed schema version and entity types")
    args = parser.parse_args(argv)
    try:
        if args.schema_info:
            print(json.dumps(schema_metadata(), ensure_ascii=False, indent=2))
        elif args.json_file:
            validate_file(args.json_file)
            print("VALID")
        else:
            parser.error("provide a JSON file or --schema-info")
    except (ContractSchemaError, ContractValidationError) as exc:
        print(str(exc), file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(_main())
