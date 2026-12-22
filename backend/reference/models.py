"""Tables of the reference module: the controlled vocabularies other modules point at (P5.1, D-055).

- Sport: Doc 14's 24 stable keys. A key is the sport's ID: never reused, never renamed.
- Region: UN M49 regions, sub-regions and intermediate regions (codes keep their leading zeros).
- Country: ISO 3166-1 alpha-2 codes with their M49 place and the workspace's operating region.
- Subdivision: ISO 3166-2 codes (only the United States so far: the one enabled market).
- ReferenceImport: one row per dataset version loaded, with its checksum and what it changed.

Rows are imported from `reference/data/` (importer.py) and never deleted: a code that leaves a
dataset is marked retired, so old records still resolve. Time zones are not stored: they come from
the pinned IANA `tzdata` package (selectors.time_zones_for).
"""

from django.db import models
from django.db.models import Q
from django.utils import timezone

# Choice sets live at module level so each model's Meta can turn them into database CHECK
# constraints (D-046).


class Status(models.TextChoices):
    ACTIVE = "active", "Active"
    RETIRED = "retired", "Retired"


class ParticipantModel(models.TextChoices):
    TEAM = "team", "Team"
    INDIVIDUAL = "individual", "Individual"


class RegionLevel(models.TextChoices):
    REGION = "region", "Region"
    SUB_REGION = "sub_region", "Sub-region"
    INTERMEDIATE_REGION = "intermediate_region", "Intermediate region"


class OperatingRegion(models.TextChoices):
    """The six regions the Organizer workspace groups places by, derived from M49 (never typed in).

    The same values as competitions.models.Region; a test keeps the two in step.
    """

    NORTH_AMERICA = "north_america", "North America"
    SOUTH_AMERICA = "south_america", "South America"
    EUROPE = "europe", "Europe"
    AFRICA = "africa", "Africa"
    ASIA = "asia", "Asia"
    OCEANIA = "oceania", "Oceania"


class SubdivisionCategory(models.TextChoices):
    STATE = "state", "State"
    DISTRICT = "district", "District"
    OUTLYING_AREA = "outlying_area", "Outlying area"


class Dataset(models.TextChoices):
    SPORTS = "sports", "Sports"
    COUNTRIES = "countries", "Countries and M49 regions"
    SUBDIVISIONS_US = "subdivisions-us", "United States subdivisions"


class Sport(models.Model):
    key = models.CharField(primary_key=True, max_length=40, help_text="Stable key, e.g. SOCCER (Doc 14 §05).")
    label = models.CharField(max_length=80)
    aliases = models.JSONField(default=list, blank=True, help_text="Other names, for search only.")
    participant_model = models.CharField(max_length=20, choices=ParticipantModel.choices)
    status = models.CharField(max_length=20, choices=Status.choices, default=Status.ACTIVE)
    enabled = models.BooleanField(default=False, help_text="Enabled for activation (pilot sports, D-055).")
    effective_from = models.DateField()
    seed_version = models.CharField(max_length=40)
    retired_at = models.DateTimeField(null=True, blank=True)

    class Meta:
        ordering = ["label"]
        constraints = [
            models.CheckConstraint(condition=Q(key__regex=r"^[A-Z][A-Z0-9_]{1,39}$"), name="sport_key_format"),
            models.CheckConstraint(condition=Q(status__in=Status.values), name="sport_status_valid"),
            models.CheckConstraint(
                condition=Q(participant_model__in=ParticipantModel.values), name="sport_participant_model_valid"
            ),
            models.CheckConstraint(
                condition=Q(status=Status.ACTIVE, retired_at__isnull=True)
                | Q(status=Status.RETIRED, retired_at__isnull=False, enabled=False),
                name="sport_retirement_consistent",
            ),
        ]

    def __str__(self) -> str:
        return self.key


class Region(models.Model):
    code = models.CharField(primary_key=True, max_length=3, help_text="UN M49 code, e.g. 019 (leading zeros kept).")
    name = models.CharField(max_length=100)
    level = models.CharField(max_length=20, choices=RegionLevel.choices)
    parent = models.ForeignKey("self", null=True, blank=True, on_delete=models.PROTECT, related_name="children")

    class Meta:
        ordering = ["code"]
        constraints = [
            models.CheckConstraint(condition=Q(code__regex=r"^[0-9]{3}$"), name="region_code_format"),
            models.CheckConstraint(condition=Q(level__in=RegionLevel.values), name="region_level_valid"),
            models.CheckConstraint(
                condition=Q(level=RegionLevel.REGION, parent__isnull=True)
                | (~Q(level=RegionLevel.REGION) & Q(parent__isnull=False)),
                name="region_parent_by_level",
            ),
        ]

    def __str__(self) -> str:
        return f"{self.code} {self.name}"


class Country(models.Model):
    code = models.CharField(primary_key=True, max_length=2, help_text="ISO 3166-1 alpha-2, e.g. US.")
    alpha3 = models.CharField(max_length=3, unique=True)
    numeric = models.CharField(max_length=3, help_text="M49 / ISO 3166-1 numeric code, leading zeros kept.")
    name = models.CharField(max_length=100)
    # The M49 place; empty where M49 gives none (Antarctica, and Taiwan, which M49 does not list).
    region = models.ForeignKey(Region, null=True, blank=True, on_delete=models.PROTECT, related_name="+")
    sub_region = models.ForeignKey(Region, null=True, blank=True, on_delete=models.PROTECT, related_name="+")
    intermediate_region = models.ForeignKey(Region, null=True, blank=True, on_delete=models.PROTECT, related_name="+")
    operating_region = models.CharField(
        max_length=20, blank=True, choices=OperatingRegion.choices, help_text="Derived from the M49 codes."
    )
    status = models.CharField(max_length=20, choices=Status.choices, default=Status.ACTIVE)
    enabled = models.BooleanField(default=False, help_text="Enabled for live creation (D-055: the United States).")
    source_version = models.CharField(max_length=40)
    retired_at = models.DateTimeField(null=True, blank=True)

    class Meta:
        ordering = ["name"]
        verbose_name_plural = "countries"
        constraints = [
            models.CheckConstraint(condition=Q(code__regex=r"^[A-Z]{2}$"), name="country_code_format"),
            models.CheckConstraint(condition=Q(alpha3__regex=r"^[A-Z]{3}$"), name="country_alpha3_format"),
            models.CheckConstraint(condition=Q(numeric__regex=r"^[0-9]{3}$"), name="country_numeric_format"),
            models.CheckConstraint(condition=Q(status__in=Status.values), name="country_status_valid"),
            models.CheckConstraint(
                condition=Q(operating_region__in=[*OperatingRegion.values, ""]), name="country_operating_region_valid"
            ),
            models.CheckConstraint(
                condition=Q(status=Status.ACTIVE, retired_at__isnull=True)
                | Q(status=Status.RETIRED, retired_at__isnull=False, enabled=False),
                name="country_retirement_consistent",
            ),
        ]

    def __str__(self) -> str:
        return self.code


class Subdivision(models.Model):
    code = models.CharField(primary_key=True, max_length=6, help_text="ISO 3166-2 code, e.g. US-CA.")
    country = models.ForeignKey(Country, on_delete=models.PROTECT, related_name="subdivisions")
    name = models.CharField(max_length=100)
    category = models.CharField(max_length=20, choices=SubdivisionCategory.choices)
    status = models.CharField(max_length=20, choices=Status.choices, default=Status.ACTIVE)
    source_version = models.CharField(max_length=40)
    retired_at = models.DateTimeField(null=True, blank=True)

    class Meta:
        ordering = ["name"]
        constraints = [
            models.CheckConstraint(
                condition=Q(code__regex=r"^[A-Z]{2}-[A-Z0-9]{1,3}$"), name="subdivision_code_format"
            ),
            models.CheckConstraint(
                condition=Q(category__in=SubdivisionCategory.values), name="subdivision_category_valid"
            ),
            models.CheckConstraint(condition=Q(status__in=Status.values), name="subdivision_status_valid"),
            models.CheckConstraint(
                condition=Q(status=Status.ACTIVE, retired_at__isnull=True)
                | Q(status=Status.RETIRED, retired_at__isnull=False),
                name="subdivision_retirement_consistent",
            ),
        ]

    def __str__(self) -> str:
        return self.code


class ReferenceImport(models.Model):
    """One dataset version loaded into the tables: the change log Doc 14 §04 asks for."""

    dataset = models.CharField(max_length=40, choices=Dataset.choices)
    version = models.CharField(max_length=40)
    source = models.TextField()
    checksum = models.CharField(max_length=64, help_text="SHA-256 of the data file, hex.")
    record_count = models.PositiveIntegerField()
    added = models.PositiveIntegerField(default=0)
    changed = models.PositiveIntegerField(default=0)
    retired = models.PositiveIntegerField(default=0)
    imported_at = models.DateTimeField(default=timezone.now)

    class Meta:
        ordering = ["-imported_at", "-id"]
        constraints = [
            models.CheckConstraint(condition=Q(dataset__in=Dataset.values), name="reference_import_dataset_valid"),
            models.CheckConstraint(
                condition=Q(checksum__regex=r"^[0-9a-f]{64}$"), name="reference_import_checksum_format"
            ),
        ]
        indexes = [models.Index(fields=["dataset", "-imported_at"], name="reference_import_latest")]

    def __str__(self) -> str:
        return f"{self.dataset} {self.version}"
