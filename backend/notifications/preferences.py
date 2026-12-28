"""Notification preferences (P7.5 part 2, D-059, Doc 04 WF-04G).

Each rule belongs to a category, and each person chooses per category and channel.
D-059: mandatory operational and security notices cannot be switched off in-app; optional
email preferences are honoured. A choice is the person's own, in every workspace they use,
and affects only notices built after it (nothing already in the inbox or queued changes).

Per channel a category is one of:
- ALWAYS: required, shown locked and on;
- ON / OFF: optional, on or off until the person chooses;
- NEVER: not offered (Info notices are in-app only).

No stored row means the category's default, so nobody needs a row until they change one.
"""

from collections.abc import Iterable
from dataclasses import dataclass

from .models import Channel, NotificationPreference

ALWAYS = "always"
ON = "on"
OFF = "off"
NEVER = "never"


@dataclass(frozen=True)
class Category:
    code: str
    label: str
    description: str
    in_app: str
    email: str
    # Why the locked channels are on, shown beside them.
    required_because: str = ""

    def policy(self, channel: str) -> str:
        return self.in_app if channel == Channel.IN_APP else self.email

    def locked(self, channel: str) -> bool:
        return self.policy(channel) in {ALWAYS, NEVER}

    def default(self, channel: str) -> bool:
        return self.policy(channel) in {ALWAYS, ON}


CATEGORIES: dict[str, Category] = {
    c.code: c
    for c in (
        Category(
            "team_access",
            "Team & Access",
            "Requests waiting for your decision, ownership nominations and the outcome of requests you made.",
            in_app=ALWAYS,
            email=OFF,
            required_because="Someone has to decide or know about access changes.",
        ),
        Category(
            "readiness",
            "Readiness",
            "Evidence submitted for review and readiness checks sent back for changes.",
            in_app=ALWAYS,
            email=ON,
            required_because="Readiness work waits on you.",
        ),
        Category(
            "readiness_updates",
            "Readiness update requests",
            "An organizer asks your venue to update its readiness; they need your receipt.",
            in_app=ALWAYS,
            email=ALWAYS,
            required_because="The organizer needs your receipt.",
        ),
        Category(
            "competition_updates",
            "Competition updates",
            "Competitions activated, completed or canceled, and events canceled.",
            in_app=ON,
            email=NEVER,
        ),
        Category(
            "venue_events",
            "Venue event changes",
            "An event at your venue was canceled.",
            in_app=ALWAYS,
            email=ALWAYS,
            required_because="Changes to events at your venue are high priority.",
        ),
    )
}


def wanting(user_ids: Iterable[int], category: str, channel: str) -> list[int]:
    """Of these accounts (internal IDs), in order, those who get `category` on `channel` now."""
    ids = list(user_ids)
    entry = CATEGORIES[category]
    policy = entry.policy(channel)
    if policy == ALWAYS:
        return ids
    if policy == NEVER or not ids:
        return []
    stored = dict(
        NotificationPreference.objects.filter(user_id__in=ids, category=category, channel=channel).values_list(
            "user_id", "enabled"
        )
    )
    default = entry.default(channel)
    return [user_id for user_id in ids if stored.get(user_id, default)]
