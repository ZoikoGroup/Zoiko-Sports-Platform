"""P5.2, D-046, D-055: bring existing competitions and events onto the decided model before its rules.

Mapped explicitly; anything that cannot be mapped stops the upgrade with the rows to fix (nothing is
guessed). The next migration (0007) adds the rules these values satisfy.

Competitions:
- Country: the organizer's registered country (its jurisdiction, e.g. US-CA → US); else the country
  of the competition's earliest event; else stop. Subdivision: the jurisdiction when it is a known
  subdivision of that country (US-CA).
- Time zone: the zone of the earliest event in that country; else the first IANA zone listed for the
  country (zone.tab order, e.g. US → America/New_York); else stop.
- Name: at most 120 characters (D-055 2.5); a longer one stops the upgrade.
- Status: planned → draft; cancelled → canceled; active and completed keep their state and take
  their dates from their events (the first and last event's local day in the competition's zone). An
  active competition without events becomes draft (Active needs dates, D-055 1.5); a completed one
  without events stops the upgrade.

Events: cancelled → canceled; scheduled and completed are unchanged.

Reversing maps the states back (draft → planned, canceled → cancelled, the new event states to their
nearest old one) and stops if an event's venue is only a venue record (the old table needs a venue
organization).
"""

from zoneinfo import ZoneInfo

from django.db import migrations

from reference.selectors import time_zones_for


def _local_day(instant, zone):
    return instant.astimezone(ZoneInfo(zone)).date()


def to_decided_model(apps, schema_editor):
    Competition = apps.get_model("competitions", "Competition")
    Event = apps.get_model("competitions", "Event")
    Country = apps.get_model("reference", "Country")
    Subdivision = apps.get_model("reference", "Subdivision")

    countries = set(Country.objects.values_list("code", flat=True))
    subdivisions = dict(Subdivision.objects.values_list("code", "country_id"))
    Event.objects.filter(status="cancelled").update(status="canceled")

    unmatched = []
    for competition in Competition.objects.select_related("organization").order_by("pk"):
        label = f"competition {competition.public_id}"
        if len(competition.name) > 120:
            unmatched.append(f"{label}: name longer than 120 characters")
            continue
        events = list(
            Event.objects.filter(competition=competition)
            .order_by("starts_at", "pk")
            .values_list("country_id", "time_zone", "starts_at")
        )
        jurisdiction = (competition.organization.jurisdiction or "").strip().upper()
        if jurisdiction[:2] in countries:
            country = jurisdiction[:2]
        elif events:
            country = events[0][0]
        else:
            unmatched.append(f"{label}: no country (its organizer has no registered country and it has no events)")
            continue
        subdivision = jurisdiction if subdivisions.get(jurisdiction) == country else None
        zone = next((tz for code, tz, _ in events if code == country), None) or next(
            iter(time_zones_for(country)), None
        )
        if not zone:
            unmatched.append(f"{label}: no time zone is known for country {country!r}")
            continue

        status, start_date, end_date = competition.status, None, None
        if status == "planned":
            status = "draft"
        elif status == "cancelled":
            status = "canceled"
        elif status in ("active", "completed"):
            if events:
                days = [_local_day(starts_at, zone) for _, _, starts_at in events]
                start_date, end_date = min(days), max(days)
            elif status == "active":
                status = "draft"
            else:
                unmatched.append(f"{label}: completed, but it has no events to take its dates from")
                continue
        Competition.objects.filter(pk=competition.pk).update(
            country_id=country,
            subdivision_id=subdivision,
            time_zone=zone,
            status=status,
            start_date=start_date,
            end_date=end_date,
        )

    if unmatched:
        raise RuntimeError(
            "Fix these rows, then run migrate again (P5.2 competition model, D-055): " + "; ".join(unmatched)
        )


def to_previous_model(apps, schema_editor):
    Competition = apps.get_model("competitions", "Competition")
    Event = apps.get_model("competitions", "Event")
    at_records = list(Event.objects.filter(venue__isnull=True).values_list("public_id", flat=True))
    if at_records:
        raise RuntimeError(
            "These events are at venue records, which the previous model cannot hold; reschedule them at a "
            "venue organization first: " + ", ".join(str(public_id) for public_id in at_records)
        )
    Competition.objects.filter(status="draft").update(status="planned")
    Competition.objects.filter(status="canceled").update(status="cancelled")
    Competition.objects.filter(status="archived", archived_from="completed").update(status="completed")
    Competition.objects.filter(status="archived").update(status="cancelled")
    Event.objects.filter(status__in=["draft", "in_progress"]).update(status="scheduled")
    Event.objects.filter(status__in=["canceled", "abandoned"]).update(status="cancelled")


class Migration(migrations.Migration):
    dependencies = [
        ("competitions", "0005_competition_model"),
        ("reference", "0002_load_reference_data"),
    ]

    operations = [migrations.RunPython(to_decided_model, to_previous_model)]
