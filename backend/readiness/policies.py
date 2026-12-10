"""Permission codes of the readiness module (granted by migration 0002_permissions).

- readiness.view: see the readiness of venues hosting your organization's events.
- readiness.request_update: ask such a venue to update its readiness.
- readiness.review: accept a venue's submitted check, or send it back (P12.10, migration 0003).
- readiness.setup: set up the checklist of an event's venue (P12.12, migration 0004).
- readiness.venue_view: a venue sees its own readiness, every check (shared and private) and the
  organizers' update requests (P12.11, migration 0005).
- readiness.submit: a venue submits evidence for one of its checks (P12.11, migration 0005).

The organizer's permissions are seeded for competition_director and organizer_coordinator
(D-047); the venue's for venue_manager and venue_staff (D-050).
"""

VIEW = "readiness.view"
REQUEST_UPDATE = "readiness.request_update"
REVIEW = "readiness.review"
SETUP = "readiness.setup"
VENUE_VIEW = "readiness.venue_view"
SUBMIT = "readiness.submit"
