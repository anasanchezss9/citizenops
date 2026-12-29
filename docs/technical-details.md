# CitizenOps · technical details

This file holds the detail behind the [README](../README.md): how each orchestrator runs a promotion, how the app is
built and what it calls, and how to adapt the installation to another company. Paths are relative to the repository root.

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
[`repo_template/README.md`](../repo_template/README.md).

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
- The platform team sets up where the stages run. Databricks Jobs needs nothing beyond [How to run](../README.md#how-to-run),
  because the job ships with the app. GitHub Actions needs the repository variables, the secrets of each environment, a
  runner that reaches the workspace and protection rules on the `production` environment; `scripts/seed_repo.sh`
  already sets `DATABRICKS_HOST` and creates both environments. Azure DevOps or Jenkins needs a pipeline from
  `ci-examples/` with its credentials, and the workflows in `.github/` disabled.
- The identity that runs production, the job's run-as identity or the CI service principal, needs the permissions
  listed in [How to run](../README.md#how-to-run).
- The Databricks job reads `citizenops.yml` from the bundle. CI reads the copy at the root of the asset repo, next to
  the core in `.citizenops/`, both written by `scripts/seed_repo.sh`: run the script again after changing either.

**When to choose each.**

- **Databricks Jobs** when the data team works in Databricks and has no CI/CD platform of its own, or when the
  workspace only accepts known IPs and there is no self-hosted runner. It is also the shortest setup.
- **GitHub Actions** when engineering already governs releases in GitHub (reviews, protected environments, audit) and
  wants a pull request for every promotion.
- **Azure DevOps or Jenkins** when that is the company's CI. Start from the examples and test them in your setup.

## App architecture

[Architecture](../README.md#architecture) shows the path of an asset to production. This section is for whoever maintains or
adapts the app: what runs inside the Databricks App, what it calls and with which identity.

![App architecture: the browser, sign-in, the app modules, the services they call and the stage runner](img/app-architecture.svg)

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
  principal. Dashboards always use the service principal (see [Caveats](../README.md#caveats)).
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
  YAML, at temperature 0 and up to three times; the checks on the proposal are described in [The app](../README.md#the-app).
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
