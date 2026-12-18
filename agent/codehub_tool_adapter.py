#!/usr/bin/env python3
"""Provider-neutral CodeHub tool manifest adapter.

This adapter translates Broker-owned, versioned manifests into provider tool
schemas. It deliberately exposes only read-only tools. It does not create
tasks, issue grants, widen permissions, or register anything in SAFE_TOOLS.
"""
from __future__ import annotations

import json
import re
from typing import Any

READ_ONLY_TOOL_IDS = frozenset({
    "codehub.project_status",
    "codehub.list_files",
    "codehub.read_file",
    "codehub.get_diff",
})
_MAX_EXPOSED_TOOLS = 4
_PROVIDER_NAME_RE = re.compile(r"^codehub_[a-z][a-z0-9_]{1,80}$")


class CodehubToolAdapterError(RuntimeError):
    """Stable, sanitized tool-adapter failure."""

    def __init__(self, code: str, status: int = 400):
        super().__init__(code)
        self.code = code
        self.status = status


def _copy_json(value: Any) -> Any:
    try:
        return json.loads(json.dumps(value, ensure_ascii=False, allow_nan=False))
    except (TypeError, ValueError):
        raise CodehubToolAdapterError("tool_manifest_not_json", 500) from None


def provider_tool_name(tool_id: str) -> str:
    if not isinstance(tool_id, str) or not tool_id.startswith("codehub."):
        raise CodehubToolAdapterError("codehub_tool_id_invalid")
    name = "codehub_" + tool_id.removeprefix("codehub.").replace(".", "_").replace("-", "_")
    if not _PROVIDER_NAME_RE.fullmatch(name):
        raise CodehubToolAdapterError("codehub_provider_tool_name_invalid", 500)
    return name


class CodehubToolAdapter:
    """Expose an explicitly selected, read-only subset of Broker manifests."""

    def __init__(self, broker: Any):
        if broker is None or not callable(getattr(broker, "catalog", None)) or not callable(
            getattr(broker, "execute", None)
        ):
            raise CodehubToolAdapterError("codehub_broker_interface_invalid", 500)
        self.broker = broker

    @staticmethod
    def _validate_selection(tool_ids: Any) -> list[str]:
        if (
            not isinstance(tool_ids, list)
            or not tool_ids
            or len(tool_ids) > _MAX_EXPOSED_TOOLS
            or any(not isinstance(item, str) for item in tool_ids)
            or len(set(tool_ids)) != len(tool_ids)
        ):
            raise CodehubToolAdapterError("codehub_tool_selection_invalid")
        if any(item not in READ_ONLY_TOOL_IDS for item in tool_ids):
            raise CodehubToolAdapterError("codehub_mutating_tool_not_exposable", 403)
        return list(tool_ids)

    def describe(self, tool_ids: list[str]) -> list[dict[str, Any]]:
        """Return provider-neutral function specifications from current Broker manifests."""
        selected = self._validate_selection(tool_ids)
        try:
            catalog = self.broker.catalog()
        except Exception:
            raise CodehubToolAdapterError("codehub_tool_catalog_unavailable", 503) from None
        if not isinstance(catalog, list):
            raise CodehubToolAdapterError("codehub_tool_catalog_invalid", 500)
        manifests: dict[str, dict[str, Any]] = {}
        for item in catalog:
            if not isinstance(item, dict) or not isinstance(item.get("tool_id"), str):
                raise CodehubToolAdapterError("codehub_tool_catalog_invalid", 500)
            if item["tool_id"] in manifests:
                raise CodehubToolAdapterError("codehub_tool_catalog_duplicate", 500)
            manifests[item["tool_id"]] = item

        result: list[dict[str, Any]] = []
        for tool_id in selected:
            manifest = manifests.get(tool_id)
            if (
                manifest is None
                or manifest.get("status") != "active"
                or manifest.get("mutating") is not False
                or manifest.get("risk_class") != "read"
                or manifest.get("effects") != ["read"]
            ):
                raise CodehubToolAdapterError("codehub_tool_manifest_not_read_only", 403)
            input_schema = manifest.get("input_schema")
            if not isinstance(input_schema, dict) or input_schema.get("type") != "object":
                raise CodehubToolAdapterError("codehub_tool_input_schema_invalid", 500)
            result.append({
                "name": provider_tool_name(tool_id),
                "tool_id": tool_id,
                "description": str(manifest.get("description") or ""),
                "parameters": _copy_json(input_schema),
                "version": str(manifest.get("version") or ""),
                "required_capabilities": _copy_json(manifest.get("required_capabilities", [])),
                "mutating": False,
            })
        return result

    def to_ollama_tools(self, tool_ids: list[str]) -> list[dict[str, Any]]:
        """Translate provider-neutral specs to the Ollama /api/chat tools shape."""
        return [
            {
                "type": "function",
                "function": {
                    "name": item["name"],
                    "description": item["description"],
                    "parameters": _copy_json(item["parameters"]),
                },
            }
            for item in self.describe(tool_ids)
        ]

    def resolve_tool_id(self, provider_name: str, tool_ids: list[str]) -> str:
        """Map a provider function name back to the original Broker tool ID."""
        specs = self.describe(tool_ids)
        if not isinstance(provider_name, str) or not _PROVIDER_NAME_RE.fullmatch(provider_name):
            raise CodehubToolAdapterError("codehub_provider_tool_name_invalid")
        for item in specs:
            if item["name"] == provider_name:
                return item["tool_id"]
        raise CodehubToolAdapterError("codehub_tool_not_exposed", 403)

    def execute(
        self,
        grant_token: str,
        provider_name: str,
        arguments: dict[str, Any],
        *,
        allowed_tool_ids: list[str],
    ) -> dict[str, Any]:
        """Invoke one exposed read-only operation using a host-held grant.

        The grant token is supplied by trusted runtime code and is never returned
        in the tool result or included in the provider-visible specification.
        """
        tool_id = self.resolve_tool_id(provider_name, allowed_tool_ids)
        if not isinstance(arguments, dict):
            raise CodehubToolAdapterError("codehub_tool_arguments_invalid")
        if not isinstance(grant_token, str) or len(grant_token) < 32:
            raise CodehubToolAdapterError("codehub_grant_token_invalid", 403)
        try:
            result = self.broker.execute(grant_token, tool_id, arguments)
        except Exception as exc:
            # Broker errors already contain stable codes; do not surface token or raw details.
            code = getattr(exc, "code", "codehub_tool_execution_failed")
            status = getattr(exc, "status", 502)
            raise CodehubToolAdapterError(str(code), int(status)) from None
        if not isinstance(result, dict):
            raise CodehubToolAdapterError("codehub_tool_result_invalid", 502)
        return _copy_json(result)
