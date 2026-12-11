"""Databricks job entry point: one promotion stage at a commit of the asset repo.

Parameters: --src <bundle src folder> --promotion-id --asset --stage --sha (plus any `citizenops promote` option).
"""

import sys

args = sys.argv[1:]
src = args[args.index("--src") + 1]
del args[args.index("--src"): args.index("--src") + 2]
sys.path.insert(0, src)

from citizenops.__main__ import main  # noqa: E402

code = main(["promote", "--source", "github", "--config", f"{src}/citizenops.yml", "--orchestrator", "jobs", *args])
if code:
    raise SystemExit(code)
