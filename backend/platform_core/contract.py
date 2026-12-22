"""API contract baseline and compatibility check (P11.7, first slice; D-063 step 1).

The baseline is a copy of `openapi.yaml` exported from an exact commit
(`docs/contracts/openapi-baseline.yaml`), recorded with that commit, the generator version and
the file's SHA-256 in `docs/contracts/openapi-baseline.json`. `breaking_changes(old, new)` lists
what in `new` would break a client written against `old`:

- an operation or path removed; a success response removed; a public operation now needing sign-in;
- a request that `old` accepted and `new` may refuse: a new required parameter, body or body
  property; a parameter removed; a type, format or nullability narrowed; an enum value removed;
  tighter length, size or range limits;
- a response `old` promised and `new` may not keep: a property removed or no longer required; a
  type or format changed; null now possible; a new enum value (clients map every value they know).

Additions that clients can ignore (new operations, optional parameters and properties, new
response properties, new error responses) are compatible. Only local `#/` references are read,
as drf-spectacular writes them.
"""

from __future__ import annotations

import hashlib
import json
from collections.abc import Iterator
from typing import Any, Literal

Direction = Literal["request", "response"]
Node = dict[str, Any]

HTTP_METHODS = ("get", "put", "post", "patch", "delete", "head", "options", "trace")
JSON = "application/json"

# Limits a request may not tighten: (keyword, True when a larger value is looser).
REQUEST_LIMITS = (
    ("maxLength", True),
    ("maxItems", True),
    ("maximum", True),
    ("minLength", False),
    ("minItems", False),
    ("minimum", False),
)


def sha256(text: str) -> str:
    """SHA-256 of the text with LF line endings, so a CRLF checkout hashes the same."""
    return hashlib.sha256(text.replace("\r\n", "\n").encode("utf-8")).hexdigest()


class _Document:
    def __init__(self, document: Node) -> None:
        self.document = document

    def resolve(self, node: Any) -> tuple[Any, str | None]:
        """The node behind a chain of references, and the last reference followed (or None)."""
        ref = None
        seen: set[str] = set()
        while isinstance(node, dict) and "$ref" in node:
            ref = node["$ref"]
            if not isinstance(ref, str) or not ref.startswith("#/"):
                raise ValueError(f"Only local references are supported: {ref!r}")
            if ref in seen:
                break
            seen.add(ref)
            target: Any = self.document
            for part in ref[2:].split("/"):
                target = target[part.replace("~1", "/").replace("~0", "~")]
            node = target
        return node, ref


def _flatten(doc: _Document, node: Any) -> tuple[Node, str | None]:
    """A schema with its references followed and a single-entry allOf merged into it."""
    resolved, ref = doc.resolve(node)
    if not isinstance(resolved, dict):
        return {}, ref
    if isinstance(resolved.get("allOf"), list) and len(resolved["allOf"]) == 1:
        inner, inner_ref = _flatten(doc, resolved["allOf"][0])
        merged = {**inner, **{k: v for k, v in resolved.items() if k != "allOf"}}
        return merged, ref or inner_ref
    return resolved, ref


class _Comparison:
    def __init__(self, old: Node, new: Node) -> None:
        self.old = _Document(old)
        self.new = _Document(new)
        self.changes: list[str] = []
        # The references being compared on the current path: a schema that contains itself stops here.
        self._open: set[tuple[str | None, str | None, Direction]] = set()

    def report(self, where: str, message: str) -> None:
        self.changes.append(f"{where}: {message}")

    # ------------------------------------------------------------------ schemas

    def schema(self, old_node: Any, new_node: Any, where: str, direction: Direction) -> None:
        old, old_ref = _flatten(self.old, old_node)
        new, new_ref = _flatten(self.new, new_node)
        key = (old_ref, new_ref, direction)
        if old_ref or new_ref:
            if key in self._open:
                return
            self._open.add(key)
        try:
            self._compare(old, new, where, direction)
        finally:
            self._open.discard(key)

    def _compare(self, old: Node, new: Node, where: str, direction: Direction) -> None:
        old_type, new_type = old.get("type"), new.get("type")
        if old_type and new_type and old_type != new_type:
            self.report(where, f"type changed from {old_type} to {new_type}")
            return
        if old.get("format") and new.get("format") and old["format"] != new["format"]:
            self.report(where, f"format changed from {old['format']} to {new['format']}")

        old_null, new_null = bool(old.get("nullable")), bool(new.get("nullable"))
        if direction == "response" and new_null and not old_null:
            self.report(where, "may now be null")
        if direction == "request" and old_null and not new_null:
            self.report(where, "no longer accepts null")

        self._enum(old, new, where, direction)
        self._alternatives(old, new, where, direction)
        if direction == "request":
            self._limits(old, new, where)
        self._properties(old, new, where, direction)
        if "items" in old and "items" in new:
            self.schema(old["items"], new["items"], f"{where}[]", direction)

    def _enum(self, old: Node, new: Node, where: str, direction: Direction) -> None:
        if "enum" not in old or "enum" not in new:
            return
        old_values, new_values = old["enum"], new["enum"]
        if direction == "request":
            removed = [v for v in old_values if v not in new_values]
            if removed:
                self.report(where, f"no longer accepts {_values(removed)}")
        else:
            added = [v for v in new_values if v not in old_values]
            if added:
                self.report(where, f"may now return {_values(added)}")

    def _alternatives(self, old: Node, new: Node, where: str, direction: Direction) -> None:
        for keyword in ("oneOf", "anyOf"):
            if keyword not in old or keyword not in new:
                continue
            old_keys = [self._key(self.old, s) for s in old[keyword]]
            new_keys = [self._key(self.new, s) for s in new[keyword]]
            if direction == "request":
                removed = [k for k in old_keys if k not in new_keys]
                if removed:
                    self.report(where, f"no longer accepts the {', '.join(removed)} form")
            else:
                added = [k for k in new_keys if k not in old_keys]
                if added:
                    self.report(where, f"may now return the {', '.join(added)} form")
            for k, old_entry in zip(old_keys, old[keyword], strict=True):
                if k in new_keys:
                    self.schema(old_entry, new[keyword][new_keys.index(k)], where, direction)

    @staticmethod
    def _key(doc: _Document, node: Any) -> str:
        resolved, ref = doc.resolve(node)
        if ref:
            return ref.rsplit("/", 1)[-1]
        return json.dumps(resolved, sort_keys=True)

    def _limits(self, old: Node, new: Node, where: str) -> None:
        for keyword, larger_is_looser in REQUEST_LIMITS:
            old_limit, new_limit = old.get(keyword), new.get(keyword)
            if new_limit is None:
                continue
            tighter = old_limit is None or (new_limit < old_limit if larger_is_looser else new_limit > old_limit)
            if tighter:
                self.report(where, f"{keyword} tightened from {old_limit} to {new_limit}")

    def _properties(self, old: Node, new: Node, where: str, direction: Direction) -> None:
        skip = "readOnly" if direction == "request" else "writeOnly"
        old_props = {k: v for k, v in (old.get("properties") or {}).items() if not _flag(self.old, v, skip)}
        new_props = {k: v for k, v in (new.get("properties") or {}).items() if not _flag(self.new, v, skip)}
        old_required = set(old.get("required") or ())
        new_required = set(new.get("required") or ())

        if direction == "response":
            for name in old_props:
                if name not in new_props:
                    self.report(where, f"property `{name}` removed")
                elif name in old_required and name not in new_required:
                    self.report(where, f"property `{name}` is no longer always present")
        else:
            for name in sorted(new_required - old_required):
                if name in new_props:
                    self.report(where, f"property `{name}` is now required")

        for name in old_props:
            if name in new_props:
                self.schema(old_props[name], new_props[name], f"{where}.{name}", direction)

    # --------------------------------------------------------------- operations

    def operations(self) -> None:
        old_paths: Node = self.old.document.get("paths") or {}
        new_paths: Node = self.new.document.get("paths") or {}
        for path, old_item in old_paths.items():
            new_item = new_paths.get(path)
            for method, old_op in _operations(old_item):
                where = f"{method.upper()} {path}"
                new_op = (new_item or {}).get(method)
                if new_op is None:
                    self.report(where, "operation removed")
                    continue
                self.operation(old_item, old_op, new_item or {}, new_op, where)

    def operation(self, old_item: Node, old_op: Node, new_item: Node, new_op: Node, where: str) -> None:
        old_security = _security(self.old, old_op)
        new_security = _security(self.new, new_op)
        if _public(old_security) and not _public(new_security):
            self.report(where, "now requires authentication")

        old_params = self._parameters(self.old, old_item, old_op)
        new_params = self._parameters(self.new, new_item, new_op)
        for key, old_param in old_params.items():
            new_param = new_params.get(key)
            label = f"{where}: {key[0]} parameter `{key[1]}`"
            if new_param is None:
                self.changes.append(f"{label} removed")
                continue
            if new_param.get("required") and not old_param.get("required"):
                self.changes.append(f"{label} is now required")
            self.schema(old_param.get("schema"), new_param.get("schema"), label, "request")
        for key, new_param in new_params.items():
            if key not in old_params and new_param.get("required"):
                self.changes.append(f"{where}: new required {key[0]} parameter `{key[1]}`")

        self._request_body(old_op, new_op, where)
        self._responses(old_op, new_op, where)

    @staticmethod
    def _parameters(doc: _Document, item: Node, op: Node) -> dict[tuple[str, str], Node]:
        params: dict[tuple[str, str], Node] = {}
        for raw in [*(item.get("parameters") or []), *(op.get("parameters") or [])]:
            param, _ = doc.resolve(raw)
            if isinstance(param, dict) and "name" in param and "in" in param:
                params[(param["in"], param["name"])] = param
        return params

    def _request_body(self, old_op: Node, new_op: Node, where: str) -> None:
        old_body, _ = self.old.resolve(old_op.get("requestBody"))
        new_body, _ = self.new.resolve(new_op.get("requestBody"))
        old_body = old_body if isinstance(old_body, dict) else None
        new_body = new_body if isinstance(new_body, dict) else None
        if new_body is None:
            return
        label = f"{where}: request body"
        if new_body.get("required") and not (old_body or {}).get("required"):
            self.changes.append(f"{label} is now required")
        if old_body is None:
            return
        old_content = old_body.get("content") or {}
        new_content = new_body.get("content") or {}
        for media in old_content:
            if media not in new_content:
                self.changes.append(f"{label} no longer accepts {media}")
        if JSON in old_content and JSON in new_content:
            self.schema(old_content[JSON].get("schema"), new_content[JSON].get("schema"), label, "request")

    def _responses(self, old_op: Node, new_op: Node, where: str) -> None:
        old_responses: Node = old_op.get("responses") or {}
        new_responses: Node = new_op.get("responses") or {}
        for status, old_raw in old_responses.items():
            label = f"{where}: response {status}"
            if status not in new_responses:
                if str(status).startswith(("2", "3")):
                    self.changes.append(f"{label} removed")
                continue
            old_response, _ = self.old.resolve(old_raw)
            new_response, _ = self.new.resolve(new_responses[status])
            old_content = (old_response or {}).get("content") or {}
            new_content = (new_response or {}).get("content") or {}
            if JSON in old_content and JSON not in new_content:
                self.changes.append(f"{label} no longer returns {JSON}")
            elif JSON in old_content:
                self.schema(old_content[JSON].get("schema"), new_content[JSON].get("schema"), label, "response")


def _operations(item: Any) -> Iterator[tuple[str, Node]]:
    if not isinstance(item, dict):
        return
    for method in HTTP_METHODS:
        if isinstance(item.get(method), dict):
            yield method, item[method]


def _security(doc: _Document, op: Node) -> list[Any] | None:
    """The operation's security requirements, else the document's; None when neither says."""
    security = op.get("security", doc.document.get("security"))
    return list(security) if security is not None else None


def _public(security: list[Any] | None) -> bool:
    """No requirement, or an empty requirement ({}) among the alternatives: callable signed out."""
    return security is not None and (not security or any(not entry for entry in security))


def _flag(doc: _Document, node: Any, keyword: str) -> bool:
    flattened, _ = _flatten(doc, node)
    return bool(flattened.get(keyword))


def _values(values: list[Any]) -> str:
    return ", ".join(repr(v) for v in values)


def breaking_changes(old: Node, new: Node) -> list[str]:
    """What in `new` would break a client of `old`, one line each, in path order."""
    comparison = _Comparison(old, new)
    comparison.operations()
    return comparison.changes
