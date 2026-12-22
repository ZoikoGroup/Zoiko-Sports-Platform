"""P5.1, D-046: bring existing competitions and events onto the reference data before the foreign keys.

- Sport: the old free code becomes a catalogue key. A code that equals a key in lower case maps to
  it (ice_hockey → ICE_HOCKEY). The one other code the built forms produced, "football", maps to
  SOCCER (the forms' "Football" was association football; American football was never offered;
  D-062 update). Anything else stops the upgrade with the rows to fix: nothing is guessed (D-055).
- Country: every event's code must be an ISO 3166-1 country of the reference data, else the upgrade
  stops with the rows to fix.
- Region: recomputed from the country's M49 codes (the region is derived, never typed in). A country
  without an M49 region stops the upgrade.

The next migration (0004) turns both columns into foreign keys. Reversing lowers the sport keys again
so the old sport-code rule can return.
"""

from django.db import migrations

LEGACY_SPORTS = {"football": "SOCCER"}


def to_reference(apps, schema_editor):
    Competition = apps.get_model("competitions", "Competition")
    Event = apps.get_model("competitions", "Event")
    Sport = apps.get_model("reference", "Sport")
    Country = apps.get_model("reference", "Country")

    keys = set(Sport.objects.values_list("key", flat=True))
    unmatched = []
    for competition in Competition.objects.all().only("pk", "public_id", "sport"):
        old = competition.sport
        key = LEGACY_SPORTS.get(old.lower(), old.upper())
        if key not in keys:
            unmatched.append(f"competition {competition.public_id}: sport {old!r}")
        elif key != old:
            Competition.objects.filter(pk=competition.pk).update(sport=key)

    regions = dict(Country.objects.values_list("code", "operating_region"))
    for event in Event.objects.all().only("pk", "public_id", "country", "region"):
        if event.country not in regions:
            unmatched.append(f"event {event.public_id}: country {event.country!r} is not an ISO 3166-1 code")
        elif not regions[event.country]:
            unmatched.append(f"event {event.public_id}: country {event.country!r} has no M49 region")
        elif regions[event.country] != event.region:
            Event.objects.filter(pk=event.pk).update(region=regions[event.country])

    if unmatched:
        raise RuntimeError(
            "Fix these rows, then run migrate again (P5.1 reference data, D-055): " + "; ".join(unmatched)
        )


def to_codes(apps, schema_editor):
    Competition = apps.get_model("competitions", "Competition")
    for competition in Competition.objects.all().only("pk", "sport"):
        Competition.objects.filter(pk=competition.pk).update(sport=competition.sport.lower())


class Migration(migrations.Migration):
    dependencies = [
        ("competitions", "0002_permissions"),
        ("reference", "0002_load_reference_data"),
    ]

    operations = [
        migrations.RemoveConstraint(model_name="competition", name="competition_sport_format"),
        migrations.RemoveConstraint(model_name="event", name="event_country_format"),
        migrations.RunPython(to_reference, to_codes),
    ]
