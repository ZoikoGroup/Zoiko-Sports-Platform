"""Write operations of the identity module that other modules may call.

The active workspace context lives in the server-side session as its ID only;
accounts.middleware re-resolves it against the database on every request.
"""

import logging
from datetime import datetime, timedelta
from typing import Any

from django.utils import timezone
from rest_framework import status

from audit.services import record
from platform_core.errors import ApiError
from platform_core.workspace import WorkspaceContext, set_current_context

logger = logging.getLogger(__name__)

CONTEXT_SESSION_KEY = "zs.context"
# Set when a context stopped being valid mid-session, until another is chosen.
CONTEXT_ENDED_SESSION_KEY = "zs.context_ended"
# The sign-in tile, kept only while the person chooses among several workspaces
# of that type (D-052); dropped with the rest once a context is entered.
SIGN_IN_TILE_SESSION_KEY = "zs.sign_in_tile"
# When the person last re-entered their password (ISO 8601, UTC): privileged Team & Access
# actions need it within STEP_UP_WINDOW (step-up, D-062). Scoped to the context like the rest.
STEP_UP_SESSION_KEY = "zs.step_up_at"
STEP_UP_WINDOW = timedelta(minutes=5)
# Django's authentication and expiry entries survive a context switch; every
# other session value is scoped to the context and is dropped with it.
_KEPT_SESSION_PREFIXES = ("_auth_user_", "_session_expiry")


def _drop_context_scoped_state(session: Any) -> None:
    for key in list(session.keys()):
        if not key.startswith(_KEPT_SESSION_PREFIXES):
            del session[key]


def activate_context(request: Any, context: WorkspaceContext, *, rotate_session: bool = True) -> None:
    """Make `context` the request's active context, clearing state scoped to the previous one.

    The caller must have verified `context` for this user (organizations.selectors).
    The session ID is rotated unless sign-in has just rotated it.
    """
    session = request.session
    if rotate_session:
        session.cycle_key()
    _drop_context_scoped_state(session)
    session[CONTEXT_SESSION_KEY] = context.id
    request.workspace_context = context
    set_current_context(context)
    record("workspace.context_activated", actor=request.user, context=context)
    logger.info("Workspace context activated user=%s workspace=%s", request.user.public_id, context.account_type)


def forget_context(request: Any, *, ended: bool) -> None:
    """Drop the active context; `ended` records that it stopped being valid (shown to the user once chosen again)."""
    previous = request.session.pop(CONTEXT_SESSION_KEY, None)
    if ended:
        request.session[CONTEXT_ENDED_SESSION_KEY] = True
        record(
            "workspace.context_ended",
            actor=request.user,
            context=None,
            target=("workspace", previous) if previous else None,
        )
    request.workspace_context = None
    set_current_context(None)


def confirm_password(request: Any, password: str) -> datetime:
    """Step-up (D-062): the signed-in person re-enters their password; privileged actions are
    allowed until the returned instant. A wrong password is audited and refused."""
    user = request.user
    if not user.check_password(password or ""):
        record("account.step_up_failed", outcome="denied", actor=user, target=("user", user.public_id))
        raise ApiError(
            "invalid_password",
            "That password isn't right.",
            status.HTTP_400_BAD_REQUEST,
            fields={"password": ["That password isn't right."]},
        )
    now = timezone.now()
    request.session[STEP_UP_SESSION_KEY] = now.isoformat()
    record("account.step_up", actor=user, target=("user", user.public_id))
    logger.info("Step-up confirmed user=%s", user.public_id)
    return now + STEP_UP_WINDOW
