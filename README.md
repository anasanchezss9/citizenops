# CitizenOps · CI/CD for business-built data products

[Leia em português](README_pt.md)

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
- **For the tech lead and IT.** Every version is a commit with the author's name, every stage runs on
  [the CI the company already uses](#pipeline-options-databricks-jobs-github-actions-or-any-ci) (Databricks Jobs,
  GitHub Actions, Azure DevOps or Jenkins), approval happens in the app, and production gets certification, owner,
  approver and version tags.
- **For Genie One.** "Genie One ready" means that only the approved version, in production, is shared with
  consumers. The rules check that metric views and Genie spaces are described, that every metric view field has
  synonyms, and that every source is certified or already in production. The production metric view, Genie space or
  dashboard also gets the `system.certification_status` tag, which Genie One uses to prioritize the assets an
  organization vouches for. The demo stops at certification; it doesn't show Genie One.

Everything in the demo is fictional: BricksStore is a made-up retailer and the data is synthetic.

![Check in dev, fix with AI and send to production](docs/media/citizenops-demo.gif)

[![Watch the 90-second pitch](docs/media/citizenops-90s-poster.png)](docs/media/citizenops-90s.mp4)

[Watch the 90-second pitch](docs/media/citizenops-90s.mp4) (narrated, 1 min 24 s): from the check in dev to the
certified version in production.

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

![Architecture: the analyst's assets in dev, the CitizenOps app (check, fix with AI, send, tech lead approval), the asset repo, the staging and production stages on Databricks Jobs or GitHub Actions, the certified version that Genie One and consumers use, GenieOps alongside, and the schemas in Unity Catalog](docs/img/architecture.svg)

The numbers in the diagram are the six steps of the demo's closing card:

| Step | Where it runs | What happens |
|---|---|---|
| 1 Check in dev | the app, with the analyst's identity | the staging rules run on the dev definition, without deploying or committing |
| 2 Fix with AI | the app and the LLM endpoint | the LLM proposes a corrected metric view, re-checked on a scratch copy; the analyst applies it to dev |
| 3 Git and staging | the asset repo, then the stage runner | Send to production commits the asset with the analyst as the author (to `main`, or to a branch with a pull request for GitHub Actions); staging deploys it with bundles (SQL for metric views) and runs the rules of its type, the plain-language rules and, for Genie spaces, the IQ Scan |
| 4 Tech lead approves | the app | the tech lead reads the gate results and the definition and approves or declines |
| 5 Certified in production | the stage runner, then the app | production deploys the approved commit, shares it with consumers and sets `system.certification_status` and the owner, approver and version tags; the app adds a Git tag |
| 6 Genie One ready | Unity Catalog | only the certified version is shared, and it carries the tag Genie One uses to prioritize trusted assets (the demo stops at certification) |

The stage runner is Databricks Jobs or GitHub Actions, picked in the app, and every run writes its result to the
`stage_runs` table that the app waits for ([Pipeline options](#pipeline-options-databricks-jobs-github-actions-or-any-ci)).
The schema names in the diagram come from the demo's `citizenops.yml`. GenieOps is drawn dashed because it is a
separate project: CitizenOps doesn't call it or MLflow.

| Piece | Where it is | What it does |
|---|---|---|
| Core | `src/citizenops/` | one adapter per asset type (list in dev, export, adapt to the target, deploy, gate, certify), the rules, the state tables and the `python -m citizenops promote` command every orchestrator calls |
| App | `src/app/` | Python standard library server and React with htm, no build step: My assets, check, AI fix, promotion page, approvals, certified catalog, rules, deploys ([App architecture](#app-architecture)) |
| Job | `src/jobs/promote_job.py` | one stage (staging or prod) of one asset at one commit, on serverless |
| Asset repo template | `repo_template/` | the layout CitizenOps writes, the GitHub Actions workflows and Azure DevOps and Jenkins examples ([Pipeline options](#pipeline-options-databricks-jobs-github-actions-or-any-ci)) |
| Deploys dashboard | `dashboards/` | AI/BI dashboard over the state views, published by the bundle |
| Configuration | `src/citizenops.yml` | company, catalogs, schemas and folders per environment, source schemas, roles, areas, LLM, language, Git repo |
| Demo setup | `scripts/` | the fictional BricksStore data and dev assets, the asset repo seed, a reset to the start of the demo and an end-to-end run through the API |
| Deploy | `databricks.yml` | bundle with the app, the promotion job and the dashboard |

## Pipeline options (Databricks Jobs, GitHub Actions, or any CI)

The business author and the tech lead see the same screens whichever option runs the pipeline. What changes is where
the staging and production stages run and where engineering follows them. Every option runs the same command,
`python -m citizenops promote`, deploys the same bundle folders and writes the same stage result to the `stage_runs`
table, which is what the app waits for. The demo ran on Databricks Jobs and on GitHub Actions, and the Deploys page
shows which one ran each stage.

**How the option is chosen.** It is one setting for the whole installation, not one per asset, and it isn't in
`citizenops.yml`. The bundle variable `orchestrator` (`jobs` or `github_actions`, `jobs` by default) sets the starting
value. A tech lead or an admin switches it on the Pipeline page of the app; the choice is saved in the `kv` state table
and replaces the bundle variable from then on. Each promotion keeps the option it was sent with, so a switch only
applies to promotions sent after it. Azure DevOps and Jenkins run with the app set to GitHub Actions, as described
below.

| Option | Staging and gate | Approval | Production and certification | Files |
|---|---|---|---|---|
| Databricks Jobs | the job `CitizenOps · promote`, at the commit the app pushed to `main` | in the app | the same job with `stage=prod`, at the same commit | `src/jobs/promote_job.py` and the job in `databricks.yml` |
| GitHub Actions | a workflow on the pull request the app opens | in the app, which merges the pull request | a workflow on the merge to `main` | `repo_template/.github/workflows/` |
| Azure DevOps or Jenkins | a pipeline on the pull request the app opens | in the app, which merges the pull request | a pipeline on the merge commit | `repo_template/ci-examples/` (untested) |

**Databricks Jobs.** Everything stays in the workspace. The app commits the asset to `main`, with the analyst as the
author, and runs the serverless job `CitizenOps · promote`, deployed by the same bundle as the app, with the
promotion, the asset, the stage and the commit sha as parameters. The job reads the asset folder at that commit
through the GitHub API, with the token from the secret scope, deploys it to staging, runs the rules and writes the
result; the promotion page links to the job run. After the approval, the app runs the same job with `stage=prod` at
the same commit, the job publishes and certifies the asset, and the app adds the Git tag. Both stages run as the job's
run-as identity (by default, whoever deployed the bundle). No runner is needed and nothing outside the workspace has to
reach it, so an IP access list doesn't get in the way.

**GitHub Actions.** The company's CI runs the stages, and the release history stays in GitHub. The app pushes a
branch `citizenops/<asset>-<promotion>` with the analyst as the author and opens a pull request; a hidden marker in
its description tells the workflow which asset and promotion it carries. `citizenops-staging.yml` runs on that pull
request in the `staging` environment: it deploys the checkout to staging, runs the rules, writes the result and
comments it on the pull request. If the gate fails, the app comments and closes the pull request, and the next attempt
opens a new one. On approval, the app merges the pull request with the `CitizenOps-Promotion` and `CitizenOps-Asset`
trailers in the merge commit. `citizenops-production.yml` runs on that push to `main` in the `production` environment,
publishes and certifies the asset and comments the result on the merged pull request. A decline closes the pull
request and deletes its branch. Each GitHub environment can hold its own service principal, so only the workflow on
`main` has production credentials. GitHub-hosted runners can't reach a workspace with an IP access list; the repository
variable `CITIZENOPS_RUNNER` points the workflows to a self-hosted runner. The variables and secrets are listed in
[`repo_template/README.md`](repo_template/README.md).

**Azure DevOps and Jenkins.** `repo_template/ci-examples/` has an `azure-pipelines.yml` and a `Jenkinsfile` with the
same two stages. The app stays on GitHub Actions, because it still opens and merges the pull requests, and the
workflows in `.github/` are disabled so the stages don't run twice. Each pipeline runs
`python -m citizenops promote --from-commit HEAD`, which reads the asset, the promotion and the stage from the
CitizenOps trailers of the commit (or of its second parent, when the CI builds a merge commit for the pull request),
and records the run with the name of the CI and a link to the build. The result goes to the build summary in Azure
DevOps and to a build artifact in Jenkins instead of a pull request comment.

**Other CI systems.** There are no examples for other CI systems. The command needs a Git checkout of the asset repo,
Python 3.10 or later and Databricks credentials, and each asset folder is a standard bundle, so another CI that builds
the repository can call the same command. In every option the asset repo is on GitHub, because the app's Git client
uses the GitHub API.

**What changes for whoever adopts it.**

- Business authors: nothing. With GitHub Actions, the promotion page also links to the pull request.
- Tech leads approve in the app in every option. With GitHub Actions, the pull request also carries the gate results
  as comments, and the approval shows up as its merge.
- The platform team sets up where the stages run. Databricks Jobs needs nothing beyond [How to run](#how-to-run),
  because the job ships with the app. GitHub Actions needs the repository variables, the secrets of each environment, a
  runner that reaches the workspace and protection rules on the `production` environment; `scripts/seed_repo.sh`
  already sets `DATABRICKS_HOST` and creates both environments. Azure DevOps or Jenkins needs a pipeline from
  `ci-examples/` with its credentials, and the workflows in `.github/` disabled.
- The identity that runs production, the job's run-as identity or the CI service principal, needs the permissions
  listed in [How to run](#how-to-run).
- The Databricks job reads `citizenops.yml` from the bundle. CI reads the copy at the root of the asset repo, next to
  the core in `.citizenops/`, both written by `scripts/seed_repo.sh`: run the script again after changing either.

**When to choose each.**

- **Databricks Jobs** when the data team works in Databricks and has no CI/CD platform of its own, or when the
  workspace only accepts known IPs and there is no self-hosted runner. It is also the shortest setup.
- **GitHub Actions** when engineering already governs releases in GitHub (reviews, protected environments, audit) and
  wants a pull request for every promotion.
- **Azure DevOps or Jenkins** when that is the company's CI. Start from the examples and test them in your setup.

## The app

**Check in dev.** The staging rules run on the dev definition, read with the analyst's identity, without deploying or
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

## App architecture

[Architecture](#architecture) shows the path of an asset to production. This section is for whoever maintains or
adapts the app: what runs inside the Databricks App, what it calls and with which identity.

![App architecture: the browser, sign-in, the app modules, the services they call and the stage runner](docs/img/app-architecture.svg)

**Frontend.** `src/app/web/` is React 18 with htm, loaded from `vendor/`, so there is no build step: one `app.js` with
hash routes, two style sheets and the DM Sans and DM Mono fonts. The labels come from `/api/i18n/<lang>`; the switch at
the top of the sidebar offers English (the default) and Portuguese, and the catalogs in `src/citizenops/locales/` also
have Spanish.

| Screen | Route | What it shows |
|---|---|---|
| My assets | `#/assets` | the dev assets of each type, with their last promotion and certified version; Check in dev, Fix with AI and Send to production. A search box filters the list in the browser by name, description or key, ignoring accents and case, with name matches first and 20 assets at a time |
| Promotion | `#/promotions/<id>` | the five steps, the rules of each stage, the commits, the pull request and the log; the tech lead approves or declines here |
| Approvals | `#/approvals` | the promotions waiting for a tech lead, then all promotions |
| Certified assets | `#/catalog` | the certified version of each asset, with owner, approver and a link to the production object |
| Deploys | `#/deploys` | the indicators and the latest stage runs, with a link to the AI/BI dashboard |
| Governance rules | `#/rules` | the rules of each asset type; tech leads and admins switch them, change their parameters and add plain-language rules |
| Pipeline | `#/settings` | the orchestrator and the environments; tech leads and admins switch the orchestrator |

**Backend.** `src/app/server/` uses `ThreadingHTTPServer` from the Python standard library, with no web framework,
started by `python -m app.server.main`. Exports, stages, checks and AI fixes run in background threads, and the
browser polls for their status.

| Module | What it does |
|---|---|
| `main.py` | serves the web files and the JSON routes, checks the role of each request and returns errors as JSON |
| `pipeline.py` | the promotion flow, Check in dev, Fix with AI, the orchestrator setting and the reads behind the Deploys page |
| `store.py` | promotions in memory for the UI, written to the `promotions` table every 1.5 s, and short caches for the dev listings, the rules and the registry |
| `gitclient.py` | GitHub REST client: repository, commits, branches, pull requests, comments, merges, tags and workflow runs |
| `roles.py` | who is a tech lead or an admin |
| `config.py` | loads `citizenops.yml` and the environment variables of the app resources |

| Route | What it does |
|---|---|
| `GET /api/me` | the user, the role, the company, the environments and the orchestrator |
| `GET /api/assets?type=` | the dev assets of one type, with their last promotion and certified version |
| `POST` and `GET /api/check` | starts Check in dev and returns its result |
| `POST` and `GET /api/fix`, `POST /api/fix/apply`, `POST /api/fix/undo` | Fix with AI: propose, read, apply to dev, undo |
| `POST /api/promote` | Send to production |
| `GET /api/promotions`, `GET /api/promotions/<id>` | the promotions, with their steps and logs |
| `POST /api/promotions/<id>/decide` | approve or decline (tech lead) |
| `GET /api/registry`, `GET /api/deploys`, `GET /api/overview` | certified assets, the Deploys page and the counters on Approvals |
| `GET` and `POST /api/rules`, `POST /api/rules/delete` | read and change the rules (changes by a tech lead or an admin) |
| `POST /api/settings` | switch the orchestrator (tech lead or admin) |

The app imports the same core, `src/citizenops/`, that the job and CI run.

**Authentication.**

- Databricks Apps signs the user in and forwards the email and an on-behalf-of token (`X-Forwarded-Email` and
  `X-Forwarded-Access-Token`), with the `sql` and `dashboards.genie` scopes that `user_api_scopes` in `databricks.yml`
  requests.
- The user's token lists and exports metric views and Genie spaces in dev, including the export for Check in dev, and
  applies or undoes an AI fix. If a call with the user's token fails, the app logs it and repeats it with its service
  principal. Dashboards always use the service principal (see [Caveats](#caveats)).
- The app's service principal runs everything else in the app: the state tables, the rules of Check in dev, the LLM
  call and the scratch copy of Fix with AI, and starting the job runs. Git calls use the GitHub token from the secret scope,
  with the analyst as the commit author.
- With `demo_personas: false`, the role comes from the login: the email, or one of the person's workspace groups, must
  be in `roles.tech_leads` or `roles.admins`, and nobody approves their own promotion. With `demo_personas: true`, the
  "View as" switch in the sidebar sends the role in an `X-Role` header and the server accepts it, so anyone who can
  open the app can act as the tech lead. Use it only for demos and workshops.

**Services.**

- **SQL warehouse and state tables.** The `sql-warehouse` resource (`DATABRICKS_WAREHOUSE_ID`) runs every statement
  through the Statement Execution API (`sql.py`), the same way in the app, the job and CI. The state lives in
  `<catalog>.<state_schema>` and is created when the app starts: `promotions` (one JSON document per promotion,
  written by the app), `stage_runs` (one row per stage run, written by the job or CI), `deployments` (the object of
  each asset in each environment), `registry` (certified versions), `rules` (rule settings and plain-language rules)
  and `kv` (the orchestrator and the saved AI fixes). The views `vw_promotions`, `vw_stage_runs` and
  `vw_rule_failures` feed the Deploys page and dashboard.
- **LLM endpoint.** The `llm` resource (`CITIZENOPS_LLM`, bundle variable `llm_endpoint`) is called through Model
  Serving for Fix with AI, with the failed rules, the columns tagged as personal data, the declared foreign keys and the
  YAML, at temperature 0 and up to three times; the checks on the proposal are described in [The app](#the-app).
  Plain-language rules call the same endpoint with `ai_query` on the warehouse.
- **Rule check.** `rules.py` holds the default rules of each asset type, and the `rules` table holds what tech leads
  and admins changed. Each adapter's `gate()` checks its fixed rules, `ai_rules()` checks the plain-language ones, and
  Genie spaces also get the IQ Scan. The same code runs at three points: Check in dev (without the rules for dev
  references and benchmark accuracy), staging (every active rule) and production (only what can break between
  environments: dependencies, governed sources, dev references, measures and queries that run, widgets bound to
  datasets).
- **Git.** The `github-token` secret resource (`GIT_TOKEN`) and `git.repo` give `gitclient.py` the asset repo, which
  it creates if it doesn't exist. Each send is one commit through the Git Data API, authored by the analyst and
  committed by the token's account. The Databricks job reads the files back at the commit with `source.py`.
- **Jobs and bundles.** The `job` resource (`CITIZENOPS_JOB_ID`, CAN MANAGE RUN) lets the app start
  `CitizenOps · promote` and see when a run ended without a result. The stage runner deploys Genie spaces and
  dashboards with `bundle.py`: it writes the asset folder to a temporary directory and runs
  `databricks bundle deploy -t <env>` and `databricks bundle summary`, with the CLI on the path or a pinned download,
  as the same identity as the SDK client. The bundle state lives under `bundle_root`, shared by the job, CI and
  people.
- **Tags.** Each adapter's `certify()` runs in the production stage, as the job or CI identity, not in the app. A
  metric view gets `GRANT SELECT` for `consumers_group` and one `SET TAG ON TABLE` per tag. A Genie space or dashboard
  gets CAN RUN for `consumers_workspace_group` through the Permissions API and its tags through Workspace Entity Tag
  Assignments (`/api/2.0/entity-tag-assignments`, entity types `geniespaces` and `dashboards`), which updates a tag a
  previous version left and retries when the API reports a concurrent change. The tags are
  `system.certification_status` = `certified`, `business_owner`, `business_area`, `approved_by` and
  `citizenops_version`. The app then adds the Git tag `<name>/v<version>`.

**Flow of a promotion.**

1. `POST /api/promote` reaches `pipeline.new_promotion()`, which refuses a second promotion of an asset already in
   flight, numbers the attempt, records the orchestrator and continues in a background thread.
2. **Export.** The adapter's `export()` reads the dev definition with the user's token and returns `asset.json` and
   the definition. For Genie spaces and dashboards, `bundle.scaffold()` adds the `databricks.yml` and one definition
   per target, which `render.py` points from dev to staging and production.
3. **Git.** `gitclient.py` commits the asset folder (for example `assets/metric_views/mv_returns/`) to `main`
   (Databricks Jobs) or to a new branch with a pull request (GitHub Actions).
4. **Staging.** The app starts the job, or waits for the workflow. The runner calls `python -m citizenops promote`,
   which reads the files at the commit (`source.py`) and calls `promote.run_stage()`: the adapter's `deploy()`, its
   `gate()` and `state.record_run()`.
5. **Wait.** The app reads `stage_runs` every 4 seconds and checks the job run or the workflow run, so a run that
   ended without a result fails the promotion instead of leaving it waiting. It gives up after 30 minutes for a job
   and 45 for a workflow.
6. **Gate result.** A failed gate rejects the promotion; a passed gate waits for a tech lead.
7. **Decision.** `POST /api/promotions/<id>/decide`. An approval merges the pull request (GitHub Actions) and starts
   the production stage, where `run_stage()` re-checks, calls the adapter's `certify()` and adds the version to
   `registry`. The app then tags the commit in Git and marks the promotion certified.
8. **Restarts.** Promotions are in the `promotions` table, so after a restart `pipeline.resume()` goes back to waiting
   for any stage that was running.

**Configuration per company.** What goes in `src/citizenops.yml` is in [How to adapt](#how-to-adapt). `config.py`
reads it when the app starts (or the file in `CITIZENOPS_CONFIG_FILE`); the job reads the same file from the bundle,
and CI reads the copy in the asset repo. Values that belong to the deployment come from `databricks.yml` as
environment variables: the warehouse (`DATABRICKS_WAREHOUSE_ID`) and the LLM endpoint (`CITIZENOPS_LLM`), which replace
the ones in the file, the job (`CITIZENOPS_JOB_ID`), the GitHub token (`GIT_TOKEN`), the starting orchestrator
(`CITIZENOPS_ORCHESTRATOR`) and the Deploys dashboard (`CITIZENOPS_DEPLOYS_DASHBOARD_ID`). `CITIZENOPS_REPO`,
`CITIZENOPS_TECH_LEADS`, `CITIZENOPS_ADMINS` and `CITIZENOPS_DEMO_PERSONAS` replace the matching keys without editing
the file. What tech leads and admins change in the app, the rules and the orchestrator, lives in the state tables,
not in the file.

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

To run the stages on GitHub Actions, Azure DevOps or Jenkins instead of the Databricks job, see
[Pipeline options](#pipeline-options-databricks-jobs-github-actions-or-any-ci).

## How to adapt

Nothing about BricksStore is in the code: the company lives in `src/citizenops.yml`.

- **Environments.** Each of `dev`, `staging` and `prod` has a schema and a workspace folder, and may have its own
  catalog. Staging names can carry a suffix (`[staging]`) so nobody mistakes them for production.
- **Roles.** `tech_leads` and `admins` take users or workspace groups. With `demo_personas: false`, the role comes
  from the login and nobody approves their own promotion.
- **Rules.** Each asset type has default rules (naming, descriptions, synonyms, formats, no columns with personal
  data tags, certified sources, joins backed by foreign keys, measures that run, every dependency already in
  production). Admins switch them on and off and add rules in plain language, checked by the LLM, in the app.
- **Orchestrator.** Databricks Jobs or GitHub Actions, picked in the app, or Azure DevOps and Jenkins from the
  examples: see [Pipeline options](#pipeline-options-databricks-jobs-github-actions-or-any-ci).
- **Language.** The app opens in English and the switch offers Portuguese. The gate results, the pull request comments
  and the LLM's answers (the AI fix and the plain-language rules) follow `language` in `citizenops.yml` (`en`, `pt` or
  `es`), not the switch.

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
- **State in Delta, not in a separate database.** Promotions with their approvals, stage runs, deployments, the
  certified registry, the rules and the app settings live in Delta tables in the state schema in Unity Catalog
  ([App architecture](#app-architecture) lists them). They are governed like any other table, with permissions, lineage
  and history for audits; the Deploys dashboard and the stage runner (the Databricks job or GitHub Actions) read them
  directly through the SQL warehouse, with no sync; and there is no extra database to provision. The rules change
  rarely, and the app caches them for 30 seconds. The cost is speed and concurrency: every state write is a SQL
  statement on the warehouse (a MERGE for a promotion) that takes seconds, and simultaneous writes can conflict, which
  the app retries. For installations with many promotions at once, the natural next step is a Lakebase (managed
  Postgres) backend for the promotion state, with writes in milliseconds and row-level concurrency control, synced back
  to Unity Catalog for the dashboard. CitizenOps doesn't have that backend today.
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
