# BricksStore · Business-built metrics that are safe to use

BricksStore (fictitious retailer) lets business teams build their own metric views, Genie spaces and
dashboards. The problem is what comes after: a draft and the official version sit side by side, a copy
goes stale, and nobody can tell which one to trust. This matters more once Genie One answers from every
asset a person can access, so a draft can become the source of an answer. The usual fix is an engineer
who versions, tests and deploys each change, and the author waits in the queue.

CitizenOps puts that engineering path behind one button, "Send to production". It versions the asset in
Git with the author's name, deploys it to staging with standard Databricks bundles, runs the governance
rules, asks a tech lead to approve in the app, and then publishes, certifies and tags the asset in Unity
Catalog. The author never touches Git or YAML. Each send is one commit, so the tech lead reviews the
rules and the definition, not a folder of copies.

Everything runs on synthetic data: the company, the assets, the data and the people are fictitious.

> **Languages.** The app opens in English; the switch at the top of the sidebar offers Portuguese (and
> Spanish in the catalogs). The Portuguese README is [README_pt.md](README_pt.md). The gate results, the
> pull request comments and the LLM's answers (AI fixes and plain-language rules) follow the `language`
> setting in `src/citizenops.yml` (`en`, `pt` or `es`), not the switch. The technical details are in
> English in [docs/technical-details.md](docs/technical-details.md).

One and a half minutes of the app ([video, MP4](docs/media/citizenops-90s.mp4), narrated in English): a
metric view that fails five rules, one of them a column tagged as personal data, gets an AI fix, passes
all 11 rules and goes through approval to certification in Unity Catalog.

## Results

Figures from the Deploys page of the demo app, on the synthetic workspace at capture time (29 Dec 2026),
and from the demo run of the metric view:

| Measure | Result |
|---|---|
| Rules on the flawed metric view | 6 of 11 pass; five fail, one for personal data |
| Rules after the AI fix | 11 of 11 pass, shown with the diff for the analyst to apply |
| Median time from send to certified | 2 min |
| Certified versions in production | 9 (4 assets listed: 2 metric views, 1 Genie space, 1 dashboard) |
| Stage runs recorded | 19; 100% passed staging on the first attempt |

These are measurements of the demo's test runs, not of a company's operation.

## Architecture

![Architecture: the analyst's assets in dev, the CitizenOps app with check, AI fix, send and approval, the LLM endpoint, the asset repo on GitHub, the stage runner in staging and production, and the consumers](docs/img/arquitetura.svg)

1. **Check in dev.** The app reads the analyst's dev definition with her identity and runs the staging
   rules without deploying or committing.
2. **Fix with AI.** The LLM proposes a corrected YAML; the app keeps the source and measures, re-runs the
   rules on a scratch copy, and offers the diff. The analyst applies it to dev.
3. **Git and staging.** Send to production commits the asset with the analyst as the author. The stage
   runner deploys it to staging with bundles and runs the gate.
4. **Approval.** The tech lead reads the gate results and the definition, and approves or declines in the
   app.
5. **Certified in production.** The stage runner deploys the approved commit, publishes it to the
   consumers' group and sets the `system.certification_status` tag with the owner, approver and version.
   The app adds a Git tag.
6. **Genie One ready.** Only the certified version is shared, so Genie One can prioritize it. The demo
   stops at certification.

The stage runner is a serverless Databricks job (`CitizenOps · promote`) by default; the same command runs
on GitHub Actions, and there are examples for Azure DevOps and Jenkins. Pipeline options, the app's modules
and routes, and how to adapt the installation are in [docs/technical-details.md](docs/technical-details.md).

## The app

**My assets.** The analyst's metric views, Genie spaces and dashboards in dev, with the status of each
asset in dev, staging and production, and the actions Check in dev, Send to production and Open.

![My assets: the metric views in dev with their staging and production status](docs/img/app-assets.png)

**Deploys.** Certified versions, median time from send to certified, first-pass rate in staging, and the
rules that block most often. The same views feed an AI/BI dashboard.

![Deploys page: 9 certified versions, median time from send to certified of 2 min, 100% passed staging on the first attempt](docs/img/app-deploys-en.png)

**Certified assets.** What is in production: the object, the business owner, the approver, the version and
a link to Catalog Explorer.

![Certified assets: two metric views, one Genie space and one dashboard in production](docs/img/app-certified-assets.png)

## How to run

Needs a workspace with Unity Catalog, serverless compute, Databricks Apps and a Model Serving endpoint for the
LLM, the [Databricks CLI](https://docs.databricks.com/dev-tools/cli/install.html), and a GitHub repository for the
assets with a token that can push to it.

```bash
# 1. Clone and describe the company in src/citizenops.yml: catalog, warehouse_id, environments,
#    source schemas, roles, personas (demo_personas: true lets one person play the analyst and the
#    tech lead) and git.repo.
git clone https://github.com/anasanchezss9/citizenops.git && cd citizenops

# 2. The GitHub token goes in a secret scope that the app reads
databricks secrets create-scope citizenops -p <profile>
databricks secrets put-secret citizenops github-token -p <profile>

# 3. App, promotion job and Deploys dashboard (about 2 minutes)
V="--var catalog=<catalog> --var warehouse_id=<warehouse_id>"
databricks bundle deploy -p <profile> $V
databricks bundle run citizenops -p <profile> $V

# 4. Asset repo with the workflows and CI examples, then the fictitious data and dev assets
python3 -m venv .venv && .venv/bin/pip install -r src/requirements.txt requests pytest
scripts/seed_repo.sh <owner/repo> https://<workspace>.cloud.databricks.com
DATABRICKS_CONFIG_PROFILE=<profile> .venv/bin/python scripts/demo_data.py
DATABRICKS_CONFIG_PROFILE=<profile> .venv/bin/python scripts/demo_assets.py

# 5. Before presenting: put the flawed metric view back to the start and run the journey through the API
DATABRICKS_CONFIG_PROFILE=<profile> .venv/bin/python scripts/demo_reset.py
CITIZENOPS_APP=<app-url> .venv/bin/python scripts/e2e.py jobs
.venv/bin/python -m pytest tests
```

Grant the app's service principal read on the dev and source schemas and full rights on the state schema. The
identity that runs production (the job owner or the CI service principal) needs the ASSIGN permission on the
`system.certification_status` governed tag. To run the stages on GitHub Actions, Azure DevOps or Jenkins, see
[docs/technical-details.md](docs/technical-details.md#pipeline-options-databricks-jobs-github-actions-or-any-ci).

## How it was built

Cursor with Claude was the coding agent, and it operated the workspace through the Databricks CLI. The loop was
the same for every step: define the story and the acceptance criterion, let the agent build and run it, and keep
the step only when the run in the workspace backed it. `scripts/e2e.py` makes the same API calls as the UI, so
each change was checked end to end on Databricks Jobs and on GitHub Actions. The demo video was recorded with
Playwright on the deployed app and assembled with ffmpeg, with the scenes cut to the narration.

The decisions that shaped the result:

- **Standard bundles per asset.** Each Genie space and dashboard lives in its own folder with a
  `databricks.yml`, so any engineer or CI can deploy the same folder by hand. Metric views are deployed with
  SQL until bundles support them.
- **The orchestrator is a choice, not the product.** Every orchestrator writes the same stage result to the
  state tables, and the app only waits for it.
- **State in Delta, not in a separate database.** Promotions, approvals, stage runs and the certified registry
  live in Unity Catalog, so they get permissions, lineage and history without another system to provision. The
  cost is speed: every write is a warehouse statement that takes seconds, and simultaneous writes can conflict,
  which the app retries. For many promotions at once, the next step would be a Lakebase backend, which CitizenOps
  does not have today.
- **The author's identity in dev, the service principal in production.** Exports and AI fixes run as the analyst;
  staging and production run as the job or CI service principal.
- **The AI proposes, the rules decide.** An AI fix is only offered after it passes the rules on a scratch copy,
  and the analyst applies it herself.
- **Reuse instead of rebuild.** The IQ Scan in `src/citizenops/iq_scan/` is copied without logic changes from
  [Genie Workbench](https://github.com/databricks-solutions/databricks-genie-workbench), so the score matches the
  one people see there.

## Caveats

- Hackathon prototype (Databricks Q4 2026 hackathon), not run in a production environment.
- One workspace per installation; environments are catalogs, schemas and folders in that workspace.
- Dashboards are exported with the app's service principal, so the app needs edit access to the dev folder.
- The AI fix covers metric views; Genie benchmarks take minutes, so the accuracy rule is off by default.
- The Azure DevOps and Jenkins pipelines are untested examples.
- `src/citizenops/iq_scan/` is under the DB License of its source repository
  ([`LICENSE.md`](src/citizenops/iq_scan/LICENSE.md)).
