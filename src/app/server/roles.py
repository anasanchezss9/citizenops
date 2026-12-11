"""Who may do what. Tech leads approve production and edit rules; admins edit rules and the orchestrator.

With roles.demo_personas the "View as" switch picks the role, so one person can record the whole journey. Otherwise
the role comes from the login: the email, or one of the person's workspace groups, must be listed in
roles.tech_leads / roles.admins, and nobody approves their own promotion.
"""

from __future__ import annotations

import time
import traceback

from databricks.sdk import WorkspaceClient

from . import config

_GROUPS: dict[str, tuple[float, set[str]]] = {}


def groups_of(email: str, token: str | None) -> set[str]:
    hit = _GROUPS.get(email.lower())
    if hit and time.time() - hit[0] < 300:
        return hit[1]
    names: set[str] = set()
    try:
        if token and config.IS_APP:
            from .pipeline import host
            me = WorkspaceClient(host=host(), token=token, auth_type="pat").current_user.me()
            names = {g.display for g in me.groups or [] if g.display}
        else:
            from .pipeline import sp
            for u in sp().users.list(filter=f'userName eq "{email}"', attributes="groups"):
                names |= {g.display for g in u.groups or [] if g.display}
    except Exception:  # noqa: BLE001
        traceback.print_exc()
    _GROUPS[email.lower()] = (time.time(), names)
    return names


def _member(email: str, token: str | None, allowed: list[str]) -> bool:
    if not email or not allowed:
        return False
    low = {a.lower() for a in allowed}
    if email.lower() in low:
        return True
    groups = [a for a in allowed if "@" not in a]
    return bool(groups) and bool({g.lower() for g in groups_of(email, token)} & low)


def is_tech_lead(email: str, token: str | None) -> bool:
    return _member(email, token, config.ROLES.tech_leads)


def is_admin(email: str, token: str | None) -> bool:
    return _member(email, token, config.ROLES.admins)
