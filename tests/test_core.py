"""Unit tests of the parts that don't need a workspace: rendering, SQL parsing, rule results, i18n catalogs."""

from __future__ import annotations

import json
import re
import shutil
import subprocess
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from citizenops import bundle, i18n, render, rules, settings  # noqa: E402
from citizenops.source import LocalSource  # noqa: E402
from citizenops.__main__ import MARKER, TRAILER, from_commit  # noqa: E402
from citizenops.assets import ADAPTERS, split_key  # noqa: E402
from citizenops.promote import summary_markdown  # noqa: E402

CAT, DEV, HML = "main", "bricksstore_us_dev", "bricksstore_us_staging"

CONFIG = {
    "catalog": CAT, "state_schema": "citizenops", "warehouse_id": "w1", "source_schemas": ["bricksstore_us_refined", "lake.gold"],
    "environments": {"dev": {"schema": DEV, "folder": "/Shared/x/dev"},
                     "staging": {"schema": HML, "folder": "/Shared/x/staging", "suffix": " [staging]"},
                     "prod": {"catalog": "prod_cat", "schema": "bricksstore_us", "folder": "/Workspace/Shared/x/prod"}},
    "roles": {"tech_leads": ["lead@x.com", "Data Leads"], "demo_personas": False}}


def test_swap_three_and_two_part_names():
    text = (f"source: {CAT}.{DEV}.mv_a\njoin: `{CAT}`.`{DEV}`.`dim_x`\nsql: SELECT * FROM {DEV}.mv_b JOIN other.{DEV}.t "
            f"JOIN {CAT}.{DEV}_old.t2")
    out = render.swap(text, CAT, DEV, CAT, HML)
    assert f"{CAT}.{HML}.mv_a" in out
    assert f"`{CAT}`.`{HML}`.`dim_x`" in out
    assert f"FROM {HML}.mv_b" in out
    assert f"other.{DEV}.t" in out, "other catalogs are left alone"
    assert f"{CAT}.{DEV}_old.t2" in out, "schemas that only share a prefix are left alone"


def test_references():
    text = json.dumps({"tables": [{"identifier": f"{CAT}.{DEV}.mv_a"}], "sql": f"select 1 from {DEV}.mv_b"})
    assert render.references(text, CAT, DEV) == ["mv_a", "mv_b"]
    assert render.references(render.swap(text, CAT, DEV, CAT, HML), CAT, DEV) == []


def test_sql_sources_skips_ctes_and_qualifies():
    q = (f"WITH base AS (SELECT * FROM {CAT}.{DEV}.mv_a), x AS (SELECT 1 FROM base) "
         "SELECT * FROM base JOIN dim_cliente d ON true JOIN refined.fato f ON true -- FROM ignored.t\n"
         "WHERE name = 'FROM fake.table'")
    assert render.sql_sources(q, CAT, DEV) == [f"{CAT}.{DEV}.mv_a", f"{CAT}.{DEV}.dim_cliente", f"{CAT}.refined.fato"]


def test_slug():
    assert render.slug("BricksStore · Vendas e Devoluções") == "bricksstore_vendas_e_devolucoes"


def test_check_honours_active_and_fix():
    rs = rules.defaults()
    for r in rs:
        if r["asset_type"] == "metric_view" and r["id"] == "synonyms":
            r["active"] = False
        if r["asset_type"] == "metric_view" and r["id"] == "naming":
            r["fix"] = "Custom fix"
    c = rules.Check("metric_view", rs)
    c.add("naming", False, "d.naming", name="x", pattern="mv_.*")
    c.add("synonyms", False, "d.missing_synonyms", n=1, list="a")
    c.add("execution", False, "d.execution_fail", fix="fix.metric_view.execution_div0", ok=0, total=1, max=15, errors="e", slow="")
    c.add("pii", True, "d.no_pii", tag="t")
    assert [r["id"] for r in c.results] == ["naming", "execution", "pii"]
    assert c.results[0]["fix"] == "Custom fix"
    assert c.results[1]["fix"] == {"k": "fix.metric_view.execution_div0"}
    assert "fix" not in c.results[2]
    assert c.summary() == (False, 1, 3)


def test_optional_segments():
    en = "en"
    assert i18n.t(en, "d.execution_fail", ok=1, total=2, max=15, errors="m: boom", slow="") == \
        "1 of 2 measures ran within 15 s. Errors: m: boom."
    assert i18n.t(en, "d.execution_fail", ok=2, total=2, max=15, errors="", slow="m") == "2 of 2 measures ran within 15 s. Slow: m."
    assert i18n.t(en, "gate.sub", orch="Databricks Jobs", schema="") == "Run by Databricks Jobs"


def test_catalogs_have_the_same_keys():
    keys = {lang: set(json.loads((i18n.DIR / f"{lang}.json").read_text())) for lang in i18n.LANGS}
    for lang in ("pt", "es"):
        assert keys[lang] == keys["en"], f"{lang}: missing {sorted(keys['en'] - keys[lang])}, extra {sorted(keys[lang] - keys['en'])}"


def test_catalog_placeholders_match():
    en = i18n.catalog("en")
    for lang in ("pt", "es"):
        cat = json.loads((i18n.DIR / f"{lang}.json").read_text())
        for k, v in cat.items():
            assert set(re.findall(r"\{(\w+)\}", v)) == set(re.findall(r"\{(\w+)\}", en[k])), f"{lang} {k}"


def test_every_rule_and_detail_key_is_translated():
    en = i18n.catalog("en")
    for t, items in rules.DEFAULTS.items():
        for rid, _, params in items:
            for suffix in ("name", "desc", "fix"):
                assert f"rule.{t}.{rid}.{suffix}" in en
            for p in params:
                assert f"param.{p}" in en
    src = "\n".join(p.read_text() for p in (ROOT / "src" / "citizenops").rglob("*.py"))
    for key in set(re.findall(r'"((?:d|fix)\.[a-z_.0-9]+)"', src)):
        assert key in en, key


def test_frontend_keys_are_translated():
    en = i18n.catalog("en")
    js = (ROOT / "src" / "app" / "web" / "app.js").read_text()
    for key in set(re.findall(r'\bt\("([a-z_]+\.[a-z_.]+[a-z_])"', js)):
        assert key in en, key
    for prefix, values in {"stage.": ["dev", "staging", "prod"], "orch.": ["jobs", "github_actions"],
                           "status.": ["IN_PROGRESS", "REJECTED", "ERROR", "AWAITING_APPROVAL", "DECLINED", "PUBLISHING", "CERTIFIED"]}.items():
        for v in values:
            assert prefix + v in en
    for t in ADAPTERS:
        for k in ("type.{t}", "type.{t}.plural", "assets.where.{t}", "assets.empty.{t}", "assets.search.{t}", "assets.found.{t}",
                  "assets.no_match.{t}", "cert.title.{t}", "cert.access.{t}", "cert.open.{t}", "gate.fix_note.{t}"):
            assert k.format(t=t) in en, k.format(t=t)
    for o in ("jobs", "github_actions"):
        for k in ("step.{s}.sub.{o}", "decision.sub.{o}", "git.sub.{o}"):
            for s in ("export", "git", "staging", "approval", "prod"):
                assert k.format(s=s, o=o) in en, k.format(s=s, o=o)
        for i in range(1, 5):
            assert f"settings.{o}.step{i}" in en


@pytest.mark.skipif(shutil.which("node") is None, reason="needs node to run the front end search")
def test_asset_search_ignores_accents_and_ranks_name_matches_first():
    js = (ROOT / "src" / "app" / "web" / "app.js").read_text()
    code = re.search(r"^const fold = .*?;$", js, re.M).group(0) + "\n" + re.search(r"^function search\(.*?^}$", js, re.M | re.S).group(0)
    items = [{"title": "mv_returns", "description": "Devoluções por loja and sales channel", "key": "metric_views/mv_returns", "ref": "main.dev.mv_returns"},
             {"title": "mv_sales", "description": "Net revenue and returns by store", "key": "metric_views/mv_sales", "ref": "main.dev.mv_sales"},
             {"title": "Store performance", "description": None, "key": "dashboards/store_performance", "ref": "01f0abc"}]
    queries = ["", "  ", "devolucoes", "SALES", "store returns", "01F0ABC", "null"]
    script = f"{code}\nconst items = {json.dumps(items)};\nconsole.log(JSON.stringify({json.dumps(queries)}.map((q) => search(items, q).map((a) => a.title))));"
    out = json.loads(subprocess.run(["node", "-e", script], capture_output=True, text=True, check=True).stdout)
    assert out == [["mv_returns", "mv_sales", "Store performance"], ["mv_returns", "mv_sales", "Store performance"],
                   ["mv_returns"], ["mv_sales", "mv_returns"], ["mv_sales"], ["Store performance"], []]


META = {"owner_email": "ana@x.com", "area": "Sales", "approved_by": "lead@x.com"}
CERT_TAGS = {"system.certification_status": "certified", "business_owner": "ana@x.com", "business_area": "Sales",
             "approved_by": "lead@x.com", "citizenops_version": "3"}


def _certify(type_: str, files: dict, dep: dict, existing: set = frozenset(), aborted: int = 0, meta: dict = META):
    """certify() of one adapter against a fake workspace: SQL statements, REST calls and the tags left on the object.
    POST of a key in `existing` answers ALREADY_EXISTS; the first `aborted` tag writes answer ABORTED."""
    from types import SimpleNamespace
    from databricks.sdk.errors import Aborted, AlreadyExists
    statements, calls, tags, left = [], [], {}, {"aborted": aborted}

    def api(method, path, body=None, query=None):
        calls.append((method, path, body, query))
        if "entity-tag-assignments" not in path:
            return {}
        if left["aborted"]:
            left["aborted"] -= 1
            raise Aborted("Concurrent modification detected. Please retry.")
        if method == "POST":
            if body["tag_key"] in existing:
                raise AlreadyExists(f"Tag assignment with key {body['tag_key']} already exists")
            tags[(body["entity_type"], body["entity_id"], body["tag_key"])] = body["tag_value"]
        if method == "PATCH":
            assert query == {"update_mask": "tag_value"}
            entity_type, entity_id, _, key = path.split("/")[-4:]
            tags[(entity_type, entity_id, key)] = body["tag_value"]
        return {}

    ctx = SimpleNamespace(settings=settings.from_dict(CONFIG), api=api, log=lambda m: None,
                          sql=lambda q: statements.append(q) or [])
    details = ADAPTERS[type_].certify(ctx, "x", files, dep, meta, 3)
    return details, statements, calls, tags


def test_metric_view_certify_sets_the_tags_in_unity_catalog():
    fq = "prod_cat.bricksstore_us.mv_a"
    details, statements, _, _ = _certify("metric_view", {"metric_view.yaml": "source: t\nmeasures: []\n"}, {"object_name": fq})
    assert details["tags"] == CERT_TAGS
    for k, v in CERT_TAGS.items():
        assert f"SET TAG ON TABLE {fq} `{k}` = `{v}`" in statements


def test_genie_space_and_dashboard_certify_set_the_same_tags(monkeypatch):
    monkeypatch.setattr("citizenops.assets.base.time.sleep", lambda s: None)
    space = json.dumps({"data_sources": {"tables": [{"identifier": "prod_cat.bricksstore_us.mv_a"}]}})
    dash = json.dumps({"datasets": [{"name": "d", "query": "SELECT 1", "catalog": "prod_cat", "schema": "bricksstore_us"}]})
    cases = {"genie_space": ("geniespaces", {"asset.json": "{}", "src/space.json": space, "targets/prod/space.json": space}),
             "dashboard": ("dashboards", {"asset.json": "{}", "src/dashboard.lvdash.json": dash,
                                          "targets/prod/dashboard.lvdash.json": dash})}
    for type_, (entity_type, files) in cases.items():
        details, _, calls, tags = _certify(type_, files, {"object_id": "o1"}, existing={"citizenops_version"}, aborted=1)
        assert details["tags"] == CERT_TAGS
        assert tags == {(entity_type, "o1", k): v for k, v in CERT_TAGS.items()}, "a tag of the previous version is updated"
        assert any(c[0] == "PATCH" and c[1].endswith(f"/{entity_type}/o1/tags/citizenops_version") for c in calls)


def test_certify_skips_empty_tags():
    _, statements, _, _ = _certify("metric_view", {"metric_view.yaml": "source: t\n"}, {"object_name": "c.s.mv"}, meta={"area": "Sales"})
    assert [s.split("`")[1] for s in statements if s.startswith("SET TAG")] == \
        ["system.certification_status", "business_area", "citizenops_version"]
    _, _, _, tags = _certify("dashboard", {"asset.json": "{}", "targets/prod/dashboard.lvdash.json": "{}"}, {"object_id": "o1"},
                             meta={"area": "Sales"})
    assert sorted(k for _, _, k in tags) == ["business_area", "citizenops_version", "system.certification_status"]


def test_split_key():
    mod, name = split_key("genie_spaces/bricksstore_sales")
    assert mod.TYPE == "genie_space" and name == "bricksstore_sales"


def test_github_event_markers():
    body = 'intro\n<!-- citizenops: {"asset": "metric_views/mv_a", "promotion_id": "p1", "stage": "staging"} -->'
    assert json.loads(MARKER.search(body).group(1))["promotion_id"] == "p1"
    msg = "metric_views/mv_a: approved\n\nok\n\nCitizenOps-Promotion: p1\nCitizenOps-Asset: metric_views/mv_a"
    assert dict(TRAILER.findall(msg)) == {"Promotion": "p1", "Asset": "metric_views/mv_a"}


def test_summary_markdown_in_each_language():
    rec = {"asset_key": "metric_views/mv_a", "asset_type": "metric_view", "stage": "staging", "status": "FAILED", "n_ok": 1, "n_total": 2,
           "object_url": "https://x", "object_name": "c.s.mv_a", "promotion_id": "p1", "sha": "abc123",
           "results": {"rules": [{"id": "naming", "ok": True, "kind": "fixed", "detail": {"k": "d.naming", "p": {"name": "mv_a", "pattern": "mv_.*"}}},
                                 {"id": "pii", "ok": False, "kind": "fixed", "detail": {"k": "d.pii_exposed", "p": {"list": "nome", "tag": "classification = pii"}}},
                                 {"id": "ai_x", "ok": False, "kind": "ai", "name": "Segment", "detail": "No segment.", "fix": "Add it."}]}}
    pt = summary_markdown(rec, "pt")
    assert "Homologação" in pt and "Sem dados pessoais" in pt and "Expõe colunas marcadas com classification = pii: nome." in pt
    assert "Add it." in pt and "(AI)" in pt
    assert "Staging" in summary_markdown(rec, "en") and "Homologación" in summary_markdown(rec, "es")


def test_swap_to_another_catalog():
    text = f"source: {CAT}.{DEV}.mv_a\nsql: SELECT * FROM `{DEV}`.t JOIN {CAT}.bricksstore_us_refined.f"
    out = render.swap(text, CAT, DEV, "prod_cat", "bricksstore_us")
    assert "prod_cat.bricksstore_us.mv_a" in out
    assert "FROM `prod_cat`.`bricksstore_us`.t" in out, "two-part names get the new catalog"
    assert f"{CAT}.bricksstore_us_refined.f" in out, "source layers stay where they are"


def test_settings_per_env_catalog_and_roles(monkeypatch):
    monkeypatch.delenv("CITIZENOPS_TECH_LEADS", raising=False)
    s = settings.from_dict(CONFIG)
    assert s.env("dev").catalog == CAT and s.env("prod").catalog == "prod_cat"
    assert s.env("prod").fq("mv_a") == "prod_cat.bricksstore_us.mv_a"
    assert s.certified_sources() == {f"{CAT}.bricksstore_us_refined", "lake.gold"}
    assert s.roles.tech_leads == ["lead@x.com", "Data Leads"] and s.roles.demo_personas is False
    assert s.roles.admins == ["admins"]
    monkeypatch.setenv("CITIZENOPS_TECH_LEADS", "a@x.com, b@x.com")
    assert settings.from_dict(CONFIG).roles.tech_leads == ["a@x.com", "b@x.com"]
    assert settings.from_dict(s.to_dict()).env("prod").catalog == "prod_cat"


def test_settings_require_three_environments():
    bad = {**CONFIG, "environments": {"dev": {"schema": "d"}}}
    try:
        settings.from_dict(bad)
    except ValueError as e:
        assert "staging" in str(e)
    else:
        raise AssertionError("missing environments must fail")


def test_bundle_scaffold_renders_each_target():
    import yaml
    s = settings.from_dict(CONFIG)
    dev_text = json.dumps({"data_sources": {"tables": [{"identifier": f"{CAT}.{DEV}.mv_sales"}]}})
    files = bundle.scaffold(s, "genie_space", "bricksstore_sales", "BricksStore - Sales", "Sales", "space.json", dev_text,
                            lambda t, env: render.for_env(t, s, env))
    assert set(files) == {"databricks.yml", "src/space.json", "targets/staging/space.json", "targets/prod/space.json"}
    assert f"{CAT}.{HML}.mv_sales" in files["targets/staging/space.json"]
    assert "prod_cat.bricksstore_us.mv_sales" in files["targets/prod/space.json"]
    doc = yaml.safe_load(files["databricks.yml"])
    assert doc["bundle"]["name"] == "citizenops-genie-bricksstore-sales"
    space = doc["resources"]["genie_spaces"]["space"]
    assert space["file_path"] == "targets/${bundle.target}/space.json"
    assert doc["targets"]["staging"]["variables"] == {"title": "BricksStore - Sales [staging]", "folder": "/Workspace/Shared/x/staging"}
    assert doc["targets"]["prod"]["variables"]["folder"] == "/Workspace/Shared/x/prod"
    assert doc["workspace"]["root_path"].startswith(s.bundle_root)


def test_local_source_reads_nested_bundle_files(tmp_path):
    d = tmp_path / "assets" / "genie_spaces" / "x"
    (d / "targets" / "prod").mkdir(parents=True)
    (d / ".databricks").mkdir()
    (d / "asset.json").write_text("{}")
    (d / "targets" / "prod" / "space.json").write_text("{}")
    (d / ".databricks" / "state.json").write_text("{}")
    assert set(LocalSource(tmp_path).read("genie_spaces/x")) == {"asset.json", "targets/prod/space.json"}


def test_from_commit_reads_trailers_and_merge_parents(tmp_path):
    import subprocess
    def git(*a):
        return subprocess.run(["git", "-c", "user.name=t", "-c", "user.email=t@x", *a], cwd=tmp_path, check=True,
                              capture_output=True, text=True).stdout.strip()
    git("init", "-q", "-b", "main")
    git("commit", "-q", "--allow-empty", "-m", "setup")
    git("checkout", "-q", "-b", "citizenops/mv_a-p1")
    git("commit", "-q", "--allow-empty", "-m", "mv: promote\n\nCitizenOps-Promotion: p1\nCitizenOps-Asset: metric_views/mv_a\nCitizenOps-Stage: staging")
    head = git("rev-parse", "HEAD")
    assert from_commit("HEAD", str(tmp_path)) == {"asset": "metric_views/mv_a", "promotion_id": "p1", "stage": "staging", "sha": head}
    git("checkout", "-q", "main")
    git("commit", "-q", "--allow-empty", "-m", "other work on main")
    git("merge", "-q", "--no-ff", "citizenops/mv_a-p1", "-m", "Merge pull request 7 from citizenops/mv_a-p1")
    assert from_commit("HEAD", str(tmp_path))["stage"] == "staging", "a CI merge build falls back to the pull request commit"
    git("commit", "-q", "--allow-empty", "-m", "approved\n\nCitizenOps-Promotion: p1\nCitizenOps-Asset: metric_views/mv_a")
    assert from_commit("HEAD", str(tmp_path))["stage"] == "prod"
    git("commit", "-q", "--allow-empty", "-m", "unrelated")
    assert from_commit("HEAD", str(tmp_path)) is None
