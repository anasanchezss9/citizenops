# Business-built data products

CitizenOps writes this repository. Business users send metric views, Genie spaces and AI/BI dashboards to production
from the CitizenOps app, and CitizenOps versions them here with the user as the commit author. Nobody on the business
side needs git.

```
assets/
  metric_views/<name>/    asset.json + metric_view.yaml           (YAML of the metric view, as in dev)
  genie_spaces/<name>/    a Declarative Automation Bundle:
    databricks.yml          targets staging and prod (title, folder, warehouse)
    src/space.json          serialized Genie space, as in dev
    targets/<env>/space.json  the same definition pointing to that environment (what the pull request shows)
  dashboards/<name>/      the same layout with dashboard.lvdash.json
citizenops.yml            catalogs and schemas per environment, roles, source layers, state schema
.citizenops/              CitizenOps core used by the CI (python -m citizenops)
.github/workflows/        staging on the pull request, production on the merge to main
ci-examples/              the same two stages for Azure DevOps and Jenkins
```

Genie spaces and dashboards are deployed with `databricks bundle deploy -t <env>`, so any folder can also be deployed by
hand. The bundle state lives in a shared workspace folder (`bundle_root` in `citizenops.yml`), so the Databricks job, a
CI runner or a person all update the same objects. Metric views are created with SQL until bundles support them.

## Orchestrators

CitizenOps runs the same stages with any orchestrator; a tech lead picks Databricks Jobs or GitHub Actions in the app.

- **Databricks Jobs**: the app commits to `main` and runs the job `CitizenOps · promote` with the commit sha. The job
  reads the files of that commit through the GitHub API.
- **GitHub Actions**: the app opens a pull request `citizenops/<asset>-<promotion>`. `citizenops-staging.yml` deploys it to
  staging, runs the governance rules and comments the result. When the tech lead approves in the app, CitizenOps merges
  the pull request with the `CitizenOps-Promotion` and `CitizenOps-Asset` trailers, and `citizenops-production.yml`
  publishes it in the `production` environment and certifies it.
- **Azure DevOps or Jenkins**: `ci-examples/` calls the same `python -m citizenops promote` command; the app still
  records every stage, because each stage writes its result to the state tables in Unity Catalog.

## Setup for GitHub Actions

| Kind | Name | Value |
|---|---|---|
| Variable | `DATABRICKS_HOST` | workspace URL |
| Variable | `CITIZENOPS_RUNNER` | runner label, when the workspace only accepts known IPs (for example `self-hosted`) |
| Variable | `DATABRICKS_CLIENT_ID` | service principal of the environment (recommended) |
| Secret (per environment) | `DATABRICKS_CLIENT_SECRET` | OAuth secret of that service principal |
| Secret (per environment) | `DATABRICKS_TOKEN` | alternative to the service principal, for demos |

Use a different service principal for `staging` and `production` and scope the secrets to each environment, so only
the workflow on `main` can write to production. The runner needs Python 3.10+; the core downloads a pinned Databricks
CLI when the runner doesn't have one.
