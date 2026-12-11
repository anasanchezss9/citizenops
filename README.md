# CitizenOps · CI/CD for business-built data products

**One button, "Send to production", for the metric views, Genie spaces and AI/BI dashboards that business teams
build themselves.** CitizenOps versions the asset in Git with the author's name, deploys it to staging with standard
Databricks bundles, runs governance rules, asks a tech lead to approve in the app, and then publishes, certifies and
tags it in production. The author never touches Git or YAML. In the demo, a metric view that fails five rules,
including one for personal data, gets an AI fix, passes 11 of 11 rules and is certified in Unity Catalog 3 min 48 s
after its first check.

## The business problem

Business teams can create a Genie space or a dashboard in minutes, but most companies need those assets versioned,
tested and approved before everyone uses them. Bundles, Git folders and CI pipelines solve that for engineers, not
for the business author. Without a path to production, the author waits for an engineer, edits production directly,
or leaves the asset where it is: drafts, copies and test versions pile up next to the official one, and nobody can
tell which one to trust.

Genie One makes the cost visible. It answers business questions from the Genie spaces, dashboards and metric views
that each person can access, so a draft or a stale copy can become the source of an answer. The Databricks
documentation recommends certifying the assets an organization trusts and restricting access to experimental ones to
keep them out of answers ([Genie Ontology](https://docs.databricks.com/aws/en/genie/genie-ontology/),
[Flag data as certified or deprecated](https://docs.databricks.com/aws/en/data-governance/unity-catalog/certify-deprecate-data)).
Business authors need a governed path from their draft to that official version.

CitizenOps puts the engineering path behind a button and keeps IT in control of what reaches production. Each asset
goes through six steps: check in dev, fix with AI, Git and staging, tech lead approval, certified in production, and
Genie One ready.

- **For the business author.** Check the asset in dev against the same rules as staging, fix a failing metric view
  with AI (re-checked on a scratch copy before it touches dev), and send it to production.
- **For the tech lead and IT.** Every version is a commit with the author's name, every stage runs on the CI the
  company already uses (Databricks Jobs, GitHub Actions, Azure DevOps or Jenkins), approval happens in the app, and
  production gets certification, owner, approver and version tags.
- **For Genie One.** "Genie One ready" means that only the approved version, in production, is shared with
  consumers. The rules check that metric views and Genie spaces are described, that every metric view field has
  synonyms, and that every source is certified or already in production. The production metric view, Genie space or
  dashboard also gets the `system.certification_status` tag, which Genie One uses to prioritize the assets an
  organization vouches for. The demo stops at certification; it doesn't show Genie One.

Everything in the demo is fictional: BricksStore is a made-up retailer and the data is synthetic.

![Check in dev, fix with AI and send to production](docs/media/citizenops-demo.gif)

## What the demo shows

| Moment | What happens |
|---|---|
| My assets | the analyst's metric views, Genie spaces and dashboards in dev, with the status of their last promotion |
| Check in dev | `mv_returns` runs the staging rules without deploying or committing: 6 of 11, five rules to fix, one of them a column tagged as personal data |
| Fix with AI | the LLM proposes a corrected YAML; CitizenOps keeps the source and measures, creates a scratch copy and re-runs the rules: 6 → 11 of 11, with the diff |
| Send to production | the analyst applies the fix to dev with her own identity, checks again and sends |
| Git and staging | the commit lands in the asset repo with her as the author; the staging job deploys it and the gate passes 11 of 11 |
| Approval | the tech lead reviews the rules and the definition and approves in the app |
| Certification | production gets the approved commit, the `system.certification_status` tag, owner, approver and version tags, and a Git tag |
| Deploys | certified versions, time from send to certified, first-pass rate in staging and the rules that block most often |

## Architecture

![Architecture: app, asset repo, orchestrator, staging gate, tech lead approval, production and state in Unity Catalog](docs/img/architecture.svg)

| Piece | Where it is | What it does |
|---|---|---|
| Core | `src/citizenops/` | one adapter per asset type (list in dev, export, adapt to the target, deploy, gate, certify), the rules, the state tables and the `python -m citizenops promote` command every orchestrator calls |
| App | `src/app/` | Python standard library server and React with htm, no build step: My assets, check, AI fix, promotion page, approvals, certified catalog, rules, deploys |
| Job | `src/jobs/promote_job.py` | one stage (staging or prod) of one asset at one commit, on serverless |
| Asset repo template | `repo_template/` | the layout CitizenOps writes, the GitHub Actions workflows and Azure DevOps and Jenkins examples |
| Deploys dashboard | `dashboards/` | AI/BI dashboard over the state views, published by the bundle |
| Configuration | `src/citizenops.yml` | company, catalogs, schemas and folders per environment, source schemas, roles, areas, LLM, language, Git repo |
| Demo setup | `scripts/` | the fictional BricksStore data and dev assets, the asset repo seed, a reset to the start of the demo and an end-to-end run through the API |
| Deploy | `databricks.yml` | bundle with the app, the promotion job and the dashboard |

## The app

**Check in dev.** The staging rules run on the dev definition with the analyst's identity, without deploying or
committing. Genie spaces also get the IQ Scan score from Genie Workbench, and a "minimum IQ" rule joins the gate.

![Check in dev: 6 of 11, five rules to fix](docs/img/app-check-in-dev.jpg)

**Fix with AI.** For a failing metric view, the installation's LLM proposes a corrected YAML. CitizenOps checks that
the source and measures are kept, creates a scratch copy in the state schema and re-runs the rules on it. The analyst
sees the summary, the rules before and after, and the diff; she applies it to dev and can undo it.

![AI fix proposal with the rules before and after and the YAML diff](docs/img/app-fix-with-ai.jpg)

**Git, staging and approval.** The promotion page follows the asset through export, Git, the staging gate, the tech
lead's approval and production. The tech lead approves in the app; the comment goes into the record.

![The commit authored by the analyst and the staging gate](docs/img/app-git-and-staging.jpg)

![The tech lead approves in the app](docs/img/app-approval.jpg)

**Certified in production.** The production object, the business owner, the approver, the version and a link to
Catalog Explorer.

![Published and certified in production](docs/img/app-certified.jpg)

**Deploys.** The same views feed the page in the app and the AI/BI dashboard.

![Deploys: certified versions, median time from send to certified, first-pass rate](docs/img/app-deploys.jpg)

## How to run

Needs a workspace with Unity Catalog, serverless, Databricks Apps and a Model Serving endpoint for the LLM, the
[Databricks CLI](https://docs.databricks.com/dev-tools/cli/install.html), and a GitHub repository for the assets with
a token that can push to it.

```bash
git clone https://github.com/anasanchezss9/citizenops.git
cd citizenops

# 1. Describe the company in src/citizenops.yml: catalog, warehouse_id, environments, source schemas, roles,
#    personas (demo_personas: true lets one person play the analyst and the tech lead) and git.repo.

# 2. The GitHub token goes in a secret scope the app reads
databricks secrets create-scope citizenops -p <profile>
databricks secrets put-secret citizenops github-token -p <profile>

# 3. App, promotion job and Deploys dashboard (~2 min)
V="--var catalog=<catalog> --var warehouse_id=<warehouse_id>"
databricks bundle deploy -p <profile> $V
databricks bundle run citizenops -p <profile> $V

# 4. Asset repo with the workflows and CI examples, and the fictional BricksStore data and dev assets
python3 -m venv .venv && .venv/bin/pip install -r src/requirements.txt requests pytest
scripts/seed_repo.sh <owner/repo> https://<workspace>.cloud.databricks.com
DATABRICKS_CONFIG_PROFILE=<profile> .venv/bin/python scripts/demo_data.py
DATABRICKS_CONFIG_PROFILE=<profile> .venv/bin/python scripts/demo_assets.py
```

Grant the app's service principal read on the dev and source schemas and full rights on the state schema. The identity
that runs production (the job owner or the CI service principal) needs the ASSIGN permission on the
`system.certification_status` governed tag: metric views are tagged with `SET TAG`, Genie spaces and dashboards with
the [workspace entity tag assignments API](https://docs.databricks.com/api/workspace/workspaceentitytagassignments).

Before presenting, `scripts/demo_reset.py` puts `mv_returns` back to the start (flawed in dev, never sent), and
`CITIZENOPS_APP=<app url> scripts/e2e.py jobs` runs the whole journey through the API: the flawed metric view, the AI
fix, the approval, then the Genie space and the dashboard. `.venv/bin/python -m pytest tests` runs the unit tests.

For the GitHub Actions orchestrator, set the variables and secrets listed in
[`repo_template/README.md`](repo_template/README.md); GitHub-hosted runners can't reach a workspace with an IP access
list, so the workflows accept a self-hosted runner through a repository variable.

## How to adapt

Nothing about BricksStore is in the code: the company lives in `src/citizenops.yml`.

- **Environments.** Each of `dev`, `staging` and `prod` has a schema and a workspace folder, and may have its own
  catalog. Staging names can carry a suffix (`[staging]`) so nobody mistakes them for production.
- **Roles.** `tech_leads` and `admins` take users or workspace groups. With `demo_personas: false`, the role comes
  from the login and nobody approves their own promotion.
- **Rules.** Each asset type has default rules (naming, descriptions, synonyms, formats, no columns with personal
  data tags, certified sources, joins backed by foreign keys, measures that run, every dependency already in
  production). Admins switch them on and off and add rules in plain language, checked by the LLM, in the app.
- **Orchestrator.** A tech lead picks Databricks Jobs or GitHub Actions in the app. Azure DevOps and Jenkins call the
  same `python -m citizenops promote --from-commit HEAD`; commit trailers tell any CI which asset and stage to run.
- **Language.** The app, the gate results and the pull request comments are in English, Portuguese or Spanish.

## How it was built with AI

Cursor with Claude was the coding agent and operated the workspace through the Databricks CLI. The loop was the same
for every step: define the story and the acceptance criterion, let the agent build and run it, and keep the step only
when the run in the workspace backed it. `scripts/e2e.py` makes the same API calls as the UI, so each change was
checked end to end on Databricks Jobs and on GitHub Actions. The demo video was recorded with Playwright on the
deployed app and assembled with ffmpeg, with the scenes cut to the narration.

## Decisions and trade-offs

- **Standard bundles per asset.** Each Genie space and dashboard lives in its own folder with a `databricks.yml`, so
  any engineer or CI can deploy the same folder by hand. Metric views are deployed with SQL until bundles support
  them.
- **The orchestrator is a choice, not the product.** Every orchestrator writes the same stage result to the state
  tables, and the app only waits for it.
- **The author's identity in dev, the service principal in production.** Exports and AI fixes run as the analyst;
  staging and production run as the job or the CI service principal.
- **The AI proposes, the rules decide.** An AI fix is only offered after it passes the rules on a scratch copy, and
  the analyst applies it herself.
- **Reuse instead of rebuild.** The IQ Scan in `src/citizenops/iq_scan/` is copied without logic changes from
  [Genie Workbench](https://github.com/databricks-solutions/databricks-genie-workbench), so the score matches the one
  people see there. In production, [GenieOps](https://github.com/vivian-xie-db/GenieOps) can monitor the certified
  Genie space, and the fixes it recommends come back through CitizenOps.

## Caveats

- Hackathon prototype (Databricks Q4 2026 hackathon), not used in a production environment.
- One workspace per installation; environments are catalogs, schemas and folders in that workspace.
- Dashboards are exported with the app's service principal, so the app needs edit access to the dev folder.
- The AI fix covers metric views; Genie benchmarks take minutes, so the accuracy rule is off by default.
- The Azure DevOps and Jenkins pipelines are untested examples.
- `src/citizenops/iq_scan/` is under the DB License of its source repository
  ([`LICENSE.md`](src/citizenops/iq_scan/LICENSE.md)).
