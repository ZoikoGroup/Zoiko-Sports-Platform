"""Delegation rules of Team & Access (P12.3, D-058, D-062): who may give which role.

Pure functions over role codes; the services load the roles and apply the result.

- An owner (ORG_OWNER) grants and removes every role offered for the organization's kind
  except ownership itself, which moves only by an ownership transfer (or a Zoiko operator).
- An access administrator (ACCESS_ADMIN) gives only the five roles D-058 lets it delegate,
  and changes only members who hold nothing else.
- Nobody changes their own access (checked by the services, which know who is who).
- A privileged role given by an owner waits for a second owner (or Security) to approve it,
  after the owner has re-entered their password (step-up, D-062).

Endpoints still state their permission rule (membership.manage, invitation.manage); these
rules narrow what a permitted member may do.
"""

from collections.abc import Collection, Iterable
from dataclasses import dataclass

OWNER = "org_owner"
ACCESS_ADMIN = "access_admin"
# A fallback role for an owner who hands over ownership while holding no other role.
VIEWER = "org_viewer"

# Privileged grants need step-up and a second authorized owner (D-058).
PRIVILEGED = frozenset({"access_admin", "schedule_reviewer", "readiness_reviewer", "venue_lead", "event_lead"})
# What an access administrator may give (D-058), within the organization's kind.
ADMIN_DELEGABLE = frozenset(
    {"org_viewer", "comp_manager", "venue_contributor", "team_coordinator", "event_participant"}
)


@dataclass(frozen=True)
class Grantor:
    """The roles the acting member holds in the organization (empty if not an active member)."""

    roles: frozenset[str]

    @property
    def is_owner(self) -> bool:
        return OWNER in self.roles

    @property
    def is_admin(self) -> bool:
        return ACCESS_ADMIN in self.roles


def grantable(grantor: Grantor, offered: Iterable[str]) -> list[str]:
    """The roles (in catalogue order) this member may give to someone else."""
    if grantor.is_owner:
        return [code for code in offered if code != OWNER]
    if grantor.is_admin:
        return [code for code in offered if code in ADMIN_DELEGABLE]
    return []


def may_change(grantor: Grantor, target_roles: Collection[str]) -> bool:
    """May this member change or end the access of a member holding `target_roles`?"""
    if grantor.is_owner:
        return True
    return grantor.is_admin and set(target_roles) <= ADMIN_DELEGABLE


def added_privileged(previous: Collection[str], codes: Iterable[str]) -> list[str]:
    """The privileged roles `codes` adds to `previous`, in order."""
    return [code for code in codes if code in PRIVILEGED and code not in previous]


def needs_approval(grantor: Grantor, previous: Collection[str], codes: Iterable[str]) -> bool:
    """Does giving `codes` to someone holding `previous` wait for a second owner?"""
    return grantor.is_owner and bool(added_privileged(previous, codes))
