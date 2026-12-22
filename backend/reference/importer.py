"""Loads the reference datasets in `reference/data/` into the tables (P5.1, Doc 14 §04).

- Each file carries its dataset name, version and source; the import records the file's SHA-256,
  the version and how many rows it added, changed and retired (ReferenceImport).
- A file whose checksum matches the dataset's latest import is skipped, so importing is idempotent.
- Rows are never deleted. A code missing from a new file is marked retired (and no longer enabled),
  so records that point at it still resolve.
- The data is checked before anything is written (formats, region references, subdivision
  prefixes); a bad file stops the import with a clear message.

The functions take the model classes as arguments, so the data migration can pass its historical
models and the `reference` management command the current ones.
"""

import hashlib
import json
import re
from collections.abc import Iterable
from dataclasses import dataclass
from datetime import date, datetime
from pathlib import Path
from typing import Any

from django.db import transaction
from django.utils import timezone

DATA_DIR = Path(__file__).resolve().parent / "data"
# Load order: subdivisions point at countries.
FILES = {"sports": "sports.json", "countries": "countries.json", "subdivisions-us": "subdivisions-us.json"}

ACTIVE, RETIRED = "active", "retired"
SPORT_KEY = re.compile(r"^[A-Z][A-Z0-9_]{1,39}$")
COUNTRY_CODE = re.compile(r"^[A-Z]{2}$")
M49_CODE = re.compile(r"^[0-9]{3}$")
SUBDIVISION_CODE = re.compile(r"^([A-Z]{2})-[A-Z0-9]{1,3}$")
LEVEL_ORDER = {"region": 0, "sub_region": 1, "intermediate_region": 2}

# M49 codes behind the workspace's six operating regions.
AFRICA, AMERICAS, ASIA, EUROPE, OCEANIA = "002", "019", "142", "150", "009"
SOUTH_AMERICA = "005"  # intermediate region of Latin America and the Caribbean


class ReferenceDataError(ValueError):
    """A data file breaks the rules; nothing was imported."""


@dataclass(frozen=True)
class Tables:
    sport: Any
    region: Any
    country: Any
    subdivision: Any
    reference_import: Any


@dataclass
class Result:
    dataset: str
    version: str
    checksum: str
    records: int
    added: int = 0
    changed: int = 0
    retired: int = 0
    skipped: bool = False


def current_tables() -> Tables:
    from .models import Country, ReferenceImport, Region, Sport, Subdivision

    return Tables(Sport, Region, Country, Subdivision, ReferenceImport)


def operating_region(region: str | None, intermediate_region: str | None) -> str:
    """The workspace region of an M49 place: the Americas split at South America; "" without a region."""
    if region == AMERICAS:
        return "south_america" if intermediate_region == SOUTH_AMERICA else "north_america"
    return {AFRICA: "africa", ASIA: "asia", EUROPE: "europe", OCEANIA: "oceania"}.get(region or "", "")


def read(dataset: str) -> tuple[dict[str, Any], str]:
    """A dataset file's content and its SHA-256 (hex)."""
    raw = (DATA_DIR / FILES[dataset]).read_bytes()
    data = json.loads(raw)
    if data.get("dataset") != dataset:
        raise ReferenceDataError(f"{FILES[dataset]} declares dataset {data.get('dataset')!r}, expected {dataset!r}.")
    for field in ("version", "source"):
        if not data.get(field):
            raise ReferenceDataError(f"{FILES[dataset]} has no {field}.")
    return data, hashlib.sha256(raw).hexdigest()


def import_all(tables: Tables, *, dry_run: bool = False, now: datetime | None = None) -> list[Result]:
    """Imports every dataset in order; with `dry_run`, reports the changes and rolls them back."""
    now = now or timezone.now()
    with transaction.atomic():
        results = [_import(dataset, tables, now) for dataset in FILES]
        if dry_run:
            transaction.set_rollback(True)
    return results


def _import(dataset: str, tables: Tables, now: datetime) -> Result:
    data, checksum = read(dataset)
    latest = tables.reference_import.objects.filter(dataset=dataset).order_by("-imported_at", "-id").first()
    loader = {"sports": _sports, "countries": _countries, "subdivisions-us": _subdivisions}[dataset]
    if latest is not None and latest.checksum == checksum:
        return Result(dataset, data["version"], checksum, latest.record_count, skipped=True)
    result = loader(data, tables, now)
    result.checksum = checksum
    tables.reference_import.objects.create(
        dataset=dataset,
        version=data["version"],
        source=data["source"],
        checksum=checksum,
        record_count=result.records,
        added=result.added,
        changed=result.changed,
        retired=result.retired,
        imported_at=now,
    )
    return result


def _upsert(model: Any, key: str, rows: Iterable[dict[str, Any]], result: Result) -> set[str]:
    """Creates or updates each row by its primary key; returns the keys seen."""
    seen: set[str] = set()
    for row in rows:
        values = {name: value for name, value in row.items() if name != key}
        seen.add(row[key])
        existing = model.objects.filter(pk=row[key]).first()
        if existing is None:
            model.objects.create(**row)
            result.added += 1
        elif any(getattr(existing, name) != value for name, value in values.items()):
            for name, value in values.items():
                setattr(existing, name, value)
            existing.save()
            result.changed += 1
    return seen


def _retire(queryset: Any, seen: set[str], now: datetime, result: Result, *, has_enabled: bool) -> None:
    gone = queryset.filter(status=ACTIVE).exclude(pk__in=seen)
    changes: dict[str, Any] = {"status": RETIRED, "retired_at": now}
    if has_enabled:
        changes["enabled"] = False
    result.retired += gone.update(**changes)


# --- Sports -----------------------------------------------------------------------


def _sports(data: dict[str, Any], tables: Tables, now: datetime) -> Result:
    rows = data.get("sports") or []
    keys = [row.get("key", "") for row in rows]
    bad = [key for key in keys if not SPORT_KEY.match(key)]
    if bad or len(set(keys)) != len(keys):
        raise ReferenceDataError(f"sports.json: invalid or repeated keys {sorted(set(bad) or keys)}.")
    enabled = set(data.get("enabled") or [])
    if not enabled <= set(keys):
        raise ReferenceDataError(f"sports.json enables unknown keys {sorted(enabled - set(keys))}.")
    for row in rows:
        if not row.get("label") or row.get("participant_model") not in ("team", "individual"):
            raise ReferenceDataError(f"sports.json: {row['key']} needs a label and a participant model.")
    effective_from = date.fromisoformat(data["effective_from"])
    result = Result("sports", data["version"], "", len(rows))
    seen = _upsert(
        tables.sport,
        "key",
        (
            {
                "key": row["key"],
                "label": row["label"],
                "aliases": list(row.get("aliases") or []),
                "participant_model": row["participant_model"],
                "status": ACTIVE,
                "retired_at": None,
                "enabled": row["key"] in enabled,
                "effective_from": effective_from,
                "seed_version": data["version"],
            }
            for row in rows
        ),
        result,
    )
    _retire(tables.sport.objects.all(), seen, now, result, has_enabled=True)
    return result


# --- Countries and M49 regions ----------------------------------------------------------


def _countries(data: dict[str, Any], tables: Tables, now: datetime) -> Result:
    regions = sorted(data.get("regions") or [], key=lambda r: (LEVEL_ORDER.get(r.get("level"), 9), r.get("code")))
    region_codes = {region["code"] for region in regions}
    for region in regions:
        if not M49_CODE.match(region["code"]) or region["level"] not in LEVEL_ORDER:
            raise ReferenceDataError(f"countries.json: bad region {region}.")
        if (region["level"] == "region") != (region["parent"] is None) or (
            region["parent"] is not None and region["parent"] not in region_codes
        ):
            raise ReferenceDataError(f"countries.json: region {region['code']} has a wrong parent.")
    countries = data.get("countries") or []
    codes = [country.get("code", "") for country in countries]
    if len(set(codes)) != len(codes):
        raise ReferenceDataError("countries.json repeats a country code.")
    for country in countries:
        if not COUNTRY_CODE.match(country["code"]) or not M49_CODE.match(country["numeric"]) or not country["name"]:
            raise ReferenceDataError(f"countries.json: bad country {country}.")
        for field in ("region", "sub_region", "intermediate_region"):
            if country[field] is not None and country[field] not in region_codes:
                raise ReferenceDataError(
                    f"countries.json: {country['code']} points at unknown region {country[field]}."
                )
    enabled = set(data.get("enabled_for_live_creation") or [])
    if not enabled <= set(codes):
        raise ReferenceDataError(f"countries.json enables unknown countries {sorted(enabled - set(codes))}.")

    result = Result("countries", data["version"], "", len(countries))
    # Regions are shared vocabulary: added or renamed, never retired here.
    region_result = Result("regions", data["version"], "", len(regions))
    _upsert(
        tables.region,
        "code",
        ({"code": r["code"], "name": r["name"], "level": r["level"], "parent_id": r["parent"]} for r in regions),
        region_result,
    )
    seen = _upsert(
        tables.country,
        "code",
        (
            {
                "code": c["code"],
                "alpha3": c["alpha3"],
                "numeric": c["numeric"],
                "name": c["name"],
                "region_id": c["region"],
                "sub_region_id": c["sub_region"],
                "intermediate_region_id": c["intermediate_region"],
                "operating_region": operating_region(c["region"], c["intermediate_region"]),
                "status": ACTIVE,
                "retired_at": None,
                "enabled": c["code"] in enabled,
                "source_version": data["version"],
            }
            for c in countries
        ),
        result,
    )
    _retire(tables.country.objects.all(), seen, now, result, has_enabled=True)
    result.added += region_result.added
    result.changed += region_result.changed
    return result


# --- Subdivisions -------------------------------------------------------------------------


def _subdivisions(data: dict[str, Any], tables: Tables, now: datetime) -> Result:
    country = data.get("country", "")
    if not tables.country.objects.filter(pk=country).exists():
        raise ReferenceDataError(f"{data['dataset']}: unknown country {country!r}.")
    rows = data.get("subdivisions") or []
    codes = [row.get("code", "") for row in rows]
    if len(set(codes)) != len(codes):
        raise ReferenceDataError(f"{data['dataset']} repeats a subdivision code.")
    for row in rows:
        match = SUBDIVISION_CODE.match(row["code"])
        if not match or match.group(1) != country or not row.get("name"):
            raise ReferenceDataError(f"{data['dataset']}: bad subdivision {row}.")
        if row.get("category") not in ("state", "district", "outlying_area"):
            raise ReferenceDataError(f"{data['dataset']}: {row['code']} has an unknown category.")
    result = Result(data["dataset"], data["version"], "", len(rows))
    seen = _upsert(
        tables.subdivision,
        "code",
        (
            {
                "code": row["code"],
                "country_id": country,
                "name": row["name"],
                "category": row["category"],
                "status": ACTIVE,
                "retired_at": None,
                "source_version": data["version"],
            }
            for row in rows
        ),
        result,
    )
    _retire(tables.subdivision.objects.filter(country_id=country), seen, now, result, has_enabled=False)
    return result
