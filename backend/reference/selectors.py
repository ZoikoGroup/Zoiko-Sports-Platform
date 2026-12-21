"""Read operations of the reference module (the public read interface, P5.1).

Other modules check codes here before they store them: competitions accept only an active sport
key and an active country, and take the event's operating region from the country (never from the
request). Filters by country or region select records; they never grant access.
"""

from functools import cache
from importlib import resources

from django.db.models import QuerySet

from platform_core.timeutils import supported_time_zones

from .models import Country, Dataset, OperatingRegion, ReferenceImport, Sport, Status, Subdivision

# The six operating regions as (value, label) pairs.
OPERATING_REGIONS: list[tuple[str, str]] = list(OperatingRegion.choices)


def sports(*, include_retired: bool = False) -> QuerySet[Sport]:
    """The sports catalogue by label; retired keys only when asked for (history)."""
    rows = Sport.objects.all()
    return rows if include_retired else rows.filter(status=Status.ACTIVE)


def sport(key: str) -> Sport | None:
    """A sport by key, any case ("soccer" finds SOCCER), retired or not; None if unknown."""
    return Sport.objects.filter(pk=(key or "").strip().upper()).first()


def active_sport(key: str) -> Sport | None:
    """A sport that new records may use: known and not retired."""
    found = sport(key)
    return found if found is not None and found.status == Status.ACTIVE else None


def countries(*, include_retired: bool = False) -> QuerySet[Country]:
    """Countries by name, with their M49 regions."""
    rows = Country.objects.select_related("region", "sub_region", "intermediate_region")
    return rows if include_retired else rows.filter(status=Status.ACTIVE)


def country(code: str) -> Country | None:
    """A country by ISO 3166-1 alpha-2 code, any case, retired or not; None if unknown."""
    return countries(include_retired=True).filter(pk=(code or "").strip().upper()).first()


def active_country(code: str) -> Country | None:
    """A country that new records may use: known and not retired."""
    found = country(code)
    return found if found is not None and found.status == Status.ACTIVE else None


def sport_enabled(key: str) -> bool:
    """Whether a competition may be activated with this sport: active and enabled (the pilot sports, D-055)."""
    found = active_sport(key)
    return found is not None and found.enabled


def market_enabled(code: str) -> bool:
    """Whether a competition based in this country may be activated: active and enabled (D-055: the US)."""
    found = active_country(code)
    return found is not None and found.enabled


def subdivisions(country_code: str) -> QuerySet[Subdivision]:
    """A country's active ISO 3166-2 subdivisions by name (empty where none are imported yet)."""
    return Subdivision.objects.filter(country_id=(country_code or "").upper(), status=Status.ACTIVE)


def active_subdivision(code: str, country_code: str) -> Subdivision | None:
    """An active subdivision of that country by ISO 3166-2 code, any case ("us-ca"); else None."""
    return subdivisions(country_code).filter(pk=(code or "").strip().upper()).first()


def dataset_version(dataset: str) -> str:
    """The version of the dataset's latest import ("" before the first)."""
    latest = ReferenceImport.objects.filter(dataset=dataset).order_by("-imported_at", "-id").first()
    return latest.version if latest is not None else ""


def sports_version() -> str:
    return dataset_version(Dataset.SPORTS)


def countries_version() -> str:
    return dataset_version(Dataset.COUNTRIES)


# --- Time zones (IANA, from the pinned tzdata package) -------------------------------------


@cache
def time_zone_version() -> str:
    """The IANA release behind the time-zone lists, e.g. 2026f (the first line of tzdata.zi)."""
    first = _tzdata_file("tzdata.zi").split("\n", 1)[0]
    return first.removeprefix("# version").strip()


def _tzdata_file(name: str) -> str:
    return resources.files("tzdata").joinpath("zoneinfo", name).read_text(encoding="utf-8")


@cache
def _zones_by_country() -> dict[str, tuple[str, ...]]:
    """zone.tab: each canonical zone with the one country it is listed for, in IANA's order."""
    supported = supported_time_zones()
    zones: dict[str, list[str]] = {}
    for line in _tzdata_file("zone.tab").splitlines():
        if not line or line.startswith("#"):
            continue
        code, _coordinates, name, *_ = line.split("\t")
        if name in supported:
            zones.setdefault(code, []).append(name)
    return {code: tuple(names) for code, names in zones.items()}


def time_zones_for(country_code: str) -> list[str]:
    """The IANA zones used in a country (US: America/New_York … Pacific/Honolulu); [] if none.

    A selection aid only: a country is never a time zone, and an event may use any valid zone.
    """
    return list(_zones_by_country().get((country_code or "").upper(), ()))


def time_zones() -> list[tuple[str, list[str]]]:
    """Every supported IANA zone, by name, with the countries that list it."""
    countries_of: dict[str, list[str]] = {}
    for code, names in _zones_by_country().items():
        for name in names:
            countries_of.setdefault(name, []).append(code)
    return [(name, sorted(countries_of.get(name, []))) for name in sorted(supported_time_zones())]
