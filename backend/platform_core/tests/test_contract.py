"""The API contract compatibility check (P11.7, first slice): what breaks a client and what does not."""

import copy
import json
from io import StringIO
from pathlib import Path
from typing import Any
from unittest import mock

from django.core.management import call_command
from django.core.management.base import CommandError
from django.test import SimpleTestCase

from platform_core.contract import breaking_changes, sha256
from platform_core.management.commands import check_contract


def spec() -> dict[str, Any]:
    """A small contract in drf-spectacular's style: refs, a split request schema, enums, cursor pages."""
    return {
        "openapi": "3.0.3",
        "info": {"title": "Test", "version": "1.0.0"},
        "paths": {
            "/api/v1/things/": {
                "get": {
                    "operationId": "things_list",
                    "parameters": [
                        {"in": "query", "name": "status", "schema": {"$ref": "#/components/schemas/StatusEnum"}},
                        {"in": "query", "name": "page_size", "schema": {"type": "integer"}},
                    ],
                    "security": [{"cookieAuth": []}],
                    "responses": {
                        "200": {"content": {"application/json": {"schema": {"$ref": "#/components/schemas/Thing"}}}},
                        "403": {"content": {"application/json": {"schema": {"$ref": "#/components/schemas/Error"}}}},
                    },
                },
                "post": {
                    "operationId": "things_create",
                    "requestBody": {
                        "content": {"application/json": {"schema": {"$ref": "#/components/schemas/ThingRequest"}}},
                        "required": True,
                    },
                    "security": [{"cookieAuth": []}],
                    "responses": {
                        "201": {"content": {"application/json": {"schema": {"$ref": "#/components/schemas/Thing"}}}}
                    },
                },
            },
            "/api/v1/auth/config/": {
                "get": {"operationId": "auth_config", "security": [{}], "responses": {"200": {"description": ""}}}
            },
        },
        "components": {
            "schemas": {
                "StatusEnum": {"type": "string", "enum": ["open", "closed"]},
                "Thing": {
                    "type": "object",
                    "properties": {
                        "id": {"type": "string", "format": "uuid", "readOnly": True},
                        "name": {"type": "string"},
                        "status": {"allOf": [{"$ref": "#/components/schemas/StatusEnum"}], "readOnly": True},
                        "note": {"type": "string"},
                        "tags": {"type": "array", "items": {"type": "string"}},
                    },
                    "required": ["id", "name", "status"],
                },
                "ThingRequest": {
                    "type": "object",
                    "properties": {
                        "name": {"type": "string", "maxLength": 200},
                        "note": {"type": "string", "nullable": True},
                    },
                    "required": ["name"],
                },
                "Error": {"type": "object", "properties": {"error": {"type": "object"}}, "required": ["error"]},
            }
        },
    }


def changed(edit: Any) -> list[str]:
    new = copy.deepcopy(spec())
    edit(new)
    return breaking_changes(spec(), new)


SCHEMAS = ("components", "schemas")


def schema(document: dict[str, Any], name: str) -> dict[str, Any]:
    result: dict[str, Any] = document[SCHEMAS[0]][SCHEMAS[1]][name]
    return result


def things(document: dict[str, Any]) -> dict[str, Any]:
    result: dict[str, Any] = document["paths"]["/api/v1/things/"]
    return result


class CompatibleChangeTests(SimpleTestCase):
    def test_the_same_contract_has_no_breaking_change(self) -> None:
        self.assertEqual(breaking_changes(spec(), spec()), [])

    def test_additions_clients_can_ignore_are_compatible(self) -> None:
        def add(new: dict[str, Any]) -> None:
            new["paths"]["/api/v1/other/"] = {"get": {"responses": {"200": {"description": ""}}}}
            things(new)["get"]["parameters"].append({"in": "query", "name": "q", "schema": {"type": "string"}})
            things(new)["get"]["responses"]["404"] = {"description": ""}
            schema(new, "Thing")["properties"]["roles"] = {"type": "array", "items": {"type": "string"}}
            schema(new, "ThingRequest")["properties"]["extra"] = {"type": "string"}
            schema(new, "ThingRequest")["properties"]["name"]["maxLength"] = 300
            schema(new, "ThingRequest")["required"] = []

        self.assertEqual(changed(add), [])

    def test_a_new_request_enum_value_is_compatible(self) -> None:
        # The status filter (a request) may accept more; Thing.status (a response) then may return it.
        def add(new: dict[str, Any]) -> None:
            schema(new, "StatusEnum")["enum"].append("archived")

        self.assertEqual(
            changed(add),
            [
                "GET /api/v1/things/: response 200.status: may now return 'archived'",
                "POST /api/v1/things/: response 201.status: may now return 'archived'",
            ],
        )


class BreakingChangeTests(SimpleTestCase):
    def test_removed_operations_and_success_responses(self) -> None:
        def remove(new: dict[str, Any]) -> None:
            del things(new)["post"]
            del things(new)["get"]["responses"]["200"]
            del things(new)["get"]["responses"]["403"]

        self.assertEqual(
            changed(remove),
            ["GET /api/v1/things/: response 200 removed", "POST /api/v1/things/: operation removed"],
        )

    def test_a_removed_path(self) -> None:
        self.assertEqual(
            changed(lambda new: new["paths"].pop("/api/v1/auth/config/")),
            ["GET /api/v1/auth/config/: operation removed"],
        )

    def test_a_public_operation_now_needing_sign_in(self) -> None:
        def secure(new: dict[str, Any]) -> None:
            new["paths"]["/api/v1/auth/config/"]["get"]["security"] = [{"cookieAuth": []}]

        self.assertEqual(changed(secure), ["GET /api/v1/auth/config/: now requires authentication"])

    def test_parameters_removed_or_now_required(self) -> None:
        def edit(new: dict[str, Any]) -> None:
            params = things(new)["get"]["parameters"]
            params[0]["required"] = True
            params.pop(1)
            params.append({"in": "query", "name": "from", "required": True, "schema": {"type": "string"}})

        self.assertEqual(
            changed(edit),
            [
                "GET /api/v1/things/: query parameter `status` is now required",
                "GET /api/v1/things/: query parameter `page_size` removed",
                "GET /api/v1/things/: new required query parameter `from`",
            ],
        )

    def test_request_body_narrowed(self) -> None:
        def narrow(new: dict[str, Any]) -> None:
            request = schema(new, "ThingRequest")
            request["required"] = ["name", "note"]
            request["properties"]["note"]["nullable"] = False
            request["properties"]["name"]["maxLength"] = 100

        self.assertEqual(
            changed(narrow),
            [
                "POST /api/v1/things/: request body: property `note` is now required",
                "POST /api/v1/things/: request body.name: maxLength tightened from 200 to 100",
                "POST /api/v1/things/: request body.note: no longer accepts null",
            ],
        )

    def test_a_request_enum_value_removed(self) -> None:
        def remove(new: dict[str, Any]) -> None:
            schema(new, "StatusEnum")["enum"] = ["open"]

        self.assertEqual(changed(remove), ["GET /api/v1/things/: query parameter `status`: no longer accepts 'closed'"])

    def test_response_properties_removed_optional_retyped_or_nullable(self) -> None:
        def edit(new: dict[str, Any]) -> None:
            thing = schema(new, "Thing")
            del thing["properties"]["note"]
            thing["required"] = ["id", "status"]
            thing["properties"]["tags"]["items"] = {"type": "integer"}
            thing["properties"]["id"]["nullable"] = True

        get = [
            "response 200: property `name` is no longer always present",
            "response 200: property `note` removed",
            "response 200.id: may now be null",
            "response 200.tags[]: type changed from string to integer",
        ]
        self.assertEqual(
            changed(edit),
            [f"GET /api/v1/things/: {line}" for line in get]
            + [f"POST /api/v1/things/: {line.replace('200', '201')}" for line in get],
        )

    def test_read_only_properties_are_not_part_of_the_request(self) -> None:
        # A response-only property becoming required in a shared schema does not touch requests.
        def edit(new: dict[str, Any]) -> None:
            schema(new, "ThingRequest")["properties"]["id"] = {"type": "string", "readOnly": True}
            schema(new, "ThingRequest")["required"] = ["name", "id"]

        self.assertEqual(changed(edit), [])

    def test_recursive_schemas_terminate(self) -> None:
        def recurse(new: dict[str, Any]) -> None:
            for document in (new,):
                schema(document, "Thing")["properties"]["parent"] = {"$ref": "#/components/schemas/Thing"}

        old = spec()
        schema(old, "Thing")["properties"]["parent"] = {"$ref": "#/components/schemas/Thing"}
        new = copy.deepcopy(old)
        del schema(new, "Thing")["properties"]["note"]
        self.assertEqual(
            breaking_changes(old, new),
            [
                "GET /api/v1/things/: response 200: property `note` removed",
                "POST /api/v1/things/: response 201: property `note` removed",
            ],
        )


class CommandTests(SimpleTestCase):
    def setUp(self) -> None:
        import tempfile

        self.tmp = Path(tempfile.mkdtemp())
        self.contract = self.tmp / "openapi.yaml"
        self.baseline = self.tmp / "openapi-baseline.yaml"
        self.manifest = self.tmp / "openapi-baseline.json"
        for patch in (
            mock.patch.object(check_contract, "CONTRACT", self.contract),
            mock.patch.object(check_contract, "BASELINE", self.baseline),
            mock.patch.object(check_contract, "MANIFEST", self.manifest),
        ):
            patch.start()
            self.addCleanup(patch.stop)

    def write(self, baseline: dict[str, Any], current: dict[str, Any], digest: str | None = None) -> None:
        text = json.dumps(baseline)  # JSON is YAML.
        self.baseline.write_text(text, encoding="utf-8")
        self.contract.write_text(json.dumps(current), encoding="utf-8")
        manifest = {"commit": "a" * 40, "contract_version": "1.0.0", "sha256": digest or sha256(text)}
        self.manifest.write_text(json.dumps(manifest), encoding="utf-8")

    def run_command(self) -> str:
        out = StringIO()
        call_command("check_contract", stdout=out)
        return out.getvalue()

    def test_a_compatible_contract_passes(self) -> None:
        self.write(spec(), spec())
        self.assertIn("Contract OK", self.run_command())

    def test_a_breaking_change_fails_and_names_it(self) -> None:
        current = spec()
        del current["paths"]["/api/v1/auth/config/"]
        self.write(spec(), current)
        with self.assertRaisesMessage(CommandError, "GET /api/v1/auth/config/: operation removed"):
            self.run_command()

    def test_a_hand_edited_baseline_fails(self) -> None:
        self.write(spec(), spec(), digest="0" * 64)
        with self.assertRaisesMessage(CommandError, "edited by hand"):
            self.run_command()

    def test_a_missing_baseline_fails(self) -> None:
        with self.assertRaisesMessage(CommandError, "No contract baseline"):
            self.run_command()

    def test_crlf_line_endings_hash_the_same(self) -> None:
        self.assertEqual(sha256("a: 1\r\nb: 2\r\n"), sha256("a: 1\nb: 2\n"))


class RepositoryContractTests(SimpleTestCase):
    def test_openapi_yaml_keeps_the_pinned_contract(self) -> None:
        # The same check CI runs: the committed baseline is intact and nothing breaks its clients.
        out = StringIO()
        call_command("check_contract", stdout=out)
        self.assertIn("Contract OK", out.getvalue())
