"""Check openapi.yaml against the pinned API contract baseline, or pin a new baseline (P11.7).

python manage.py check_contract                 # CI: fail on any breaking change since the baseline
python manage.py check_contract --pin <commit>  # pin openapi.yaml as it is at <commit>

The baseline is docs/contracts/openapi-baseline.yaml, and docs/contracts/openapi-baseline.json
records the commit it was exported from, the generator version and its SHA-256 (with LF line
endings). Re-pinning is how a breaking change is approved: it goes through review like any other
change, with a new `info.version` in the contract.
"""

import json
import shutil
import subprocess
from datetime import UTC, datetime
from importlib.metadata import version
from pathlib import Path
from typing import Any

import yaml
from django.conf import settings
from django.core.management.base import BaseCommand, CommandError, CommandParser

from platform_core.contract import breaking_changes, sha256

CONTRACT = Path(settings.BASE_DIR) / "openapi.yaml"
BASELINE = Path(settings.BASE_DIR) / "docs" / "contracts" / "openapi-baseline.yaml"
MANIFEST = BASELINE.with_suffix(".json")


def _git(*args: str) -> str:
    git = shutil.which("git")
    if git is None:
        raise CommandError("git is not installed: pinning reads openapi.yaml from a commit.")
    try:
        # Fixed git subcommands; the only argument from outside is the operator's own commit name.
        return subprocess.run(  # noqa: S603
            [git, *args], cwd=settings.BASE_DIR, check=True, capture_output=True, text=True, encoding="utf-8"
        ).stdout
    except (OSError, subprocess.CalledProcessError) as error:
        detail = getattr(error, "stderr", "") or str(error)
        raise CommandError(f"git {' '.join(args)} failed: {detail.strip()}") from error


def _load(text: str, name: str) -> dict[str, Any]:
    document = yaml.safe_load(text)
    if not isinstance(document, dict) or "paths" not in document:
        raise CommandError(f"{name} is not an OpenAPI document.")
    return document


class Command(BaseCommand):
    help = "Fail if openapi.yaml breaks clients of the pinned contract baseline; --pin <commit> pins a new one."

    def add_arguments(self, parser: CommandParser) -> None:
        parser.add_argument("--pin", metavar="COMMIT", help="Pin openapi.yaml as committed at COMMIT as the baseline.")

    def handle(self, *args: Any, **options: Any) -> None:
        if options["pin"]:
            self.pin(options["pin"])
        else:
            self.compare()

    def pin(self, commit: str) -> None:
        sha = _git("rev-parse", "--verify", f"{commit}^{{commit}}").strip()
        prefix = _git("rev-parse", "--show-prefix").strip()
        text = _git("show", f"{sha}:{prefix}openapi.yaml").replace("\r\n", "\n")
        document = _load(text, f"openapi.yaml at {sha[:12]}")
        BASELINE.write_text(text, encoding="utf-8", newline="\n")
        manifest = {
            "commit": sha,
            "contract_version": document.get("info", {}).get("version"),
            "generator": f"drf-spectacular {version('drf-spectacular')}",
            "sha256": sha256(text),
            "pinned_at": datetime.now(UTC).date().isoformat(),
        }
        MANIFEST.write_text(json.dumps(manifest, indent=2) + "\n", encoding="utf-8", newline="\n")
        self.stdout.write(f"Pinned openapi.yaml at {sha[:12]} (version {manifest['contract_version']}).")

    def compare(self) -> None:
        if not BASELINE.exists() or not MANIFEST.exists():
            raise CommandError("No contract baseline. Pin one with: python manage.py check_contract --pin <commit>")
        manifest = json.loads(MANIFEST.read_text(encoding="utf-8"))
        baseline_text = BASELINE.read_text(encoding="utf-8")
        if sha256(baseline_text) != manifest.get("sha256"):
            raise CommandError(
                f"{BASELINE.name} does not match the SHA-256 in {MANIFEST.name}: the baseline was edited by hand. "
                "Pin it again with: python manage.py check_contract --pin <commit>"
            )
        baseline = _load(baseline_text, BASELINE.name)
        current = _load(CONTRACT.read_text(encoding="utf-8"), CONTRACT.name)
        changes = breaking_changes(baseline, current)
        pinned = f"{manifest['commit'][:12]}, version {manifest.get('contract_version')}"
        if changes:
            lines = "\n".join(f"  - {change}" for change in changes)
            raise CommandError(
                f"openapi.yaml breaks clients of the pinned contract ({pinned}):\n{lines}\n"
                "Make the change compatible, or, once it is approved, raise info.version and pin it again "
                "after merging: python manage.py check_contract --pin <commit>"
            )
        self.stdout.write(f"Contract OK: no breaking change since the pinned baseline ({pinned}).")
