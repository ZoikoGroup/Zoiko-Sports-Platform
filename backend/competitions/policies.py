"""Permission codes of the competitions module (granted by migration 0002_permissions).

- competition.view: list your organization's competitions.
- competition.create: create a competition for your organization.
- event.create: schedule an event of one of your competitions at a venue.
- competition.manage_status: activate, complete, cancel and archive a competition (P5.3).
- event.manage_status: move a Draft event to Scheduled, or cancel an event before it starts (P5.3).
- event.run: the event lead's commands: start, complete, abandon, correct the actual times (P5.3,
  D-057). It stands in for the EVENT_LEAD role until the D-062 role catalogue maps it; the check
  that the person is the event's assigned lead comes with the duty roster (P12.2).

Seeded for competition_director and organizer_coordinator, like the readiness permissions
(D-047); the final role catalogue is company decision C03 (Doc 08).
"""

VIEW = "competition.view"
CREATE = "competition.create"
CREATE_EVENT = "event.create"
MANAGE_STATUS = "competition.manage_status"
MANAGE_EVENT_STATUS = "event.manage_status"
RUN_EVENT = "event.run"
