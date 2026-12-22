"""The allowed status moves of competitions and events, as data (P5.3, D-055 1.2 and 1.3).

Each move is a named action with the statuses it starts from and the status it ends in. The
services look an action up here before doing anything else and refuse any other move with 409
`transition_not_allowed`; the API lists each record's next actions from the same table.

Competitions: Draft → Active or Canceled; Active → Completed or Canceled; Completed or Canceled →
Archived (keeping the outcome). Events: Draft → Scheduled or Canceled; Scheduled → In progress or
Canceled; In progress → Completed or Abandoned. Abandoned = started and stopped; Canceled = never
started. The guards that decide whether an allowed move may happen now (dates, enabled sport, the
events below) live in the services.
"""

from dataclasses import dataclass

from rest_framework import status

from platform_core.errors import ApiError

from .models import CompetitionStatus, EventStatus


@dataclass(frozen=True)
class Transition:
    action: str
    sources: tuple[str, ...]
    target: str


C, E = CompetitionStatus, EventStatus

COMPETITION_TRANSITIONS: tuple[Transition, ...] = (
    Transition("activate", (C.DRAFT,), C.ACTIVE),
    Transition("complete", (C.ACTIVE,), C.COMPLETED),
    Transition("cancel", (C.DRAFT, C.ACTIVE), C.CANCELED),
    Transition("archive", (C.COMPLETED, C.CANCELED), C.ARCHIVED),
)

EVENT_TRANSITIONS: tuple[Transition, ...] = (
    Transition("schedule", (E.DRAFT,), E.SCHEDULED),
    Transition("start", (E.SCHEDULED,), E.IN_PROGRESS),
    Transition("complete", (E.IN_PROGRESS,), E.COMPLETED),
    Transition("abandon", (E.IN_PROGRESS,), E.ABANDONED),
    Transition("cancel", (E.DRAFT, E.SCHEDULED), E.CANCELED),
)

# Event states nothing moves out of: a competition completes only when every event is in one.
EVENT_FINAL: tuple[str, ...] = (E.COMPLETED, E.ABANDONED, E.CANCELED)
# Event states that a competition's cancellation cancels with it (never started).
EVENT_OPEN: tuple[str, ...] = (E.DRAFT, E.SCHEDULED)

_LABELS = {"competition": dict(C.choices), "event": dict(E.choices)}
_TABLES = {"competition": COMPETITION_TRANSITIONS, "event": EVENT_TRANSITIONS}


def pairs(table: tuple[Transition, ...]) -> set[tuple[str, str]]:
    """Every allowed (from, to) pair of a table."""
    return {(source, move.target) for move in table for source in move.sources}


def allowed_actions(kind: str, current: str) -> list[str]:
    """The actions a competition or event (`kind`) in status `current` can take next, in table order."""
    return [move.action for move in _TABLES[kind] if current in move.sources]


def transition_sources(kind: str, action: str) -> tuple[str, ...]:
    """The statuses `action` can start from."""
    return next(move for move in _TABLES[kind] if move.action == action).sources


def require(kind: str, action: str, current: str) -> Transition:
    """The transition for `action`, or 409 transition_not_allowed when `current` is not a source."""
    move = next(move for move in _TABLES[kind] if move.action == action)
    if current not in move.sources:
        label = _LABELS[kind].get(current, current)
        raise ApiError(
            "transition_not_allowed",
            f"A {label.lower()} {kind} can't be moved by '{action}'.",
            status.HTTP_409_CONFLICT,
            extra={"status": current, "allowed_actions": allowed_actions(kind, current)},
        )
    return move
