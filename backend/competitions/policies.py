"""Permission codes of the competitions module (granted by migration 0002_permissions).

- competition.view: list your organization's competitions.
- competition.create: create a competition for your organization.
- event.create: schedule an event of one of your competitions at a venue.

Seeded for competition_director and organizer_coordinator, like the readiness permissions
(D-047); the final role catalogue is company decision C03 (Doc 08).
"""

VIEW = "competition.view"
CREATE = "competition.create"
CREATE_EVENT = "event.create"
