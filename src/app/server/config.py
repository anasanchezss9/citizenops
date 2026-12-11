"""App configuration: citizenops.yml for the installation, environment variables for the deployment."""

from __future__ import annotations

import os
from pathlib import Path

from citizenops import settings as settings_mod

SRC = Path(__file__).resolve().parents[2]
WEB = SRC / "app" / "web"
PORT = int(os.environ.get("DATABRICKS_APP_PORT") or os.environ.get("PORT") or 8000)
IS_APP = bool(os.environ.get("DATABRICKS_APP_NAME"))

SETTINGS = settings_mod.load(os.environ.get("CITIZENOPS_CONFIG_FILE") or SRC / "citizenops.yml")
if os.environ.get("DATABRICKS_WAREHOUSE_ID"):
    SETTINGS.warehouse_id = os.environ["DATABRICKS_WAREHOUSE_ID"]
if os.environ.get("CITIZENOPS_LLM"):
    SETTINGS.llm_endpoint = os.environ["CITIZENOPS_LLM"]

JOB_ID = os.environ.get("CITIZENOPS_JOB_ID", "")
GIT_TOKEN = os.environ.get("GIT_TOKEN") or os.environ.get("GITHUB_TOKEN", "")
GIT_PUBLIC = os.environ.get("CITIZENOPS_GIT_PUBLIC", "").lower() in ("1", "true", "yes")
ORCHESTRATOR = os.environ.get("CITIZENOPS_ORCHESTRATOR", "jobs")
APP_URL = os.environ.get("CITIZENOPS_APP_URL", "")
DEPLOYS_DASHBOARD_ID = os.environ.get("CITIZENOPS_DEPLOYS_DASHBOARD_ID", "")

ROLES = SETTINGS.roles
AREAS = SETTINGS.areas or ["General"]


def persona(kind: str) -> dict:
    """Demo persona (one person plays both roles with the "View as" switch)."""
    p = ROLES.analyst if kind == "analyst" else ROLES.tech_lead
    if p:
        return {"name": p.name, "email": p.email}
    first = next((m for m in ROLES.tech_leads if "@" in m), "") if kind == "techlead" else ""
    return {"name": "Tech lead" if kind == "techlead" else "Analyst", "email": first}
