/* CitizenOps: React 18 + htm front end (no build step). Every label comes from the i18n catalog (en, pt, es). */
"use strict";
const { useState, useEffect, useCallback, useContext, createContext, useRef } = React;
const html = htm.bind(React.createElement);

const Ctx = createContext({});
const go = (h) => { location.hash = h; };
const LOCALE = { en: "en-US", pt: "pt-BR", es: "es-ES" };
const UI_LANGS = ["en", "pt"];  // the switch at the top of the app: English (default) and Portuguese
const TYPES = ["metric_view", "genie_space", "dashboard"];
const ST = { IN_PROGRESS: "run", REJECTED: "fail", ERROR: "fail", AWAITING_APPROVAL: "warn", DECLINED: "fail", PUBLISHING: "run", CERTIFIED: "ok" };
const ACTIVE = ["IN_PROGRESS", "PUBLISHING", "AWAITING_APPROVAL"];

function translate(cat, key, p = {}) {
  let s = (cat && cat[key]) || key;
  s = s.replace(/\[\[([\s\S]*?)\]\]/g, (_, inner) => ((inner.match(/\{(\w+)\}/g) || []).every((m) => String(p[m.slice(1, -1)] ?? "") !== "") ? inner : ""));
  return s.replace(/\{(\w+)\}/g, (m, k) => (p[k] !== undefined && p[k] !== null ? String(p[k]) : m)).trim();
}

async function api(method, path, body) {
  const r = await fetch(path, { method, headers: { "Content-Type": "application/json", "X-Role": localStorage.getItem("role") || "analyst" }, body: body ? JSON.stringify(body) : undefined });
  const txt = await r.text();
  let d; try { d = txt ? JSON.parse(txt) : null; } catch { d = { error: txt }; }
  if (!r.ok) throw new Error((d && d.error) || `HTTP ${r.status}`);
  return d;
}
function useData(loader, deps, everyMs) {
  const [s, set] = useState({ loading: true });
  const seq = useRef(0);
  const reload = useCallback(async () => {
    const n = ++seq.current;
    try { const data = await loader(); if (n === seq.current) set({ data }); } catch (e) { if (n === seq.current) set({ error: e.message }); }
  }, deps); // eslint-disable-line
  useEffect(() => { reload(); if (!everyMs) return; const id = setInterval(reload, everyMs); return () => clearInterval(id); }, [reload]);
  return [s, reload];
}

const P = {
  metric: "M4 19V9M10 19V5M16 19v-6M22 19H2", check: "M5 12l5 5 9-10", shield: "M12 3l8 3v6c0 4.5-3.4 8.3-8 9-4.6-.7-8-4.5-8-9V6z",
  rocket: "M5 15c-1.5 1.5-2 4-2 6 2 0 4.5-.5 6-2M9 15l-3-3c1-4 4-8 11-9-1 7-5 10-9 11zM14 7.01", arrow: "M5 12h14M13 6l6 6-6 6",
  spark: "M12 3l1.8 5.2L19 10l-5.2 1.8L12 17l-1.8-5.2L5 10l5.2-1.8z", ext: "M14 4h6v6M10 14L20 4M19 13v7H4V5h7",
  book: "M4 5a2 2 0 0 1 2-2h14v16H6a2 2 0 0 0-2 2zM8 7h8", git: "M6 3v12M18 9a3 3 0 1 0 0-6 3 3 0 0 0 0 6zM6 21a3 3 0 1 0 0-6 3 3 0 0 0 0 6zM18 9c0 6-12 3-12 9",
  genie: "M12 3a6 6 0 0 1 6 6c0 3-2 4.5-2 7H8c0-2.5-2-4-2-7a6 6 0 0 1 6-6zM9 20h6", dash: "M3 3h8v8H3zM13 3h8v5h-8zM13 10h8v11h-8zM3 13h8v8H3z",
  gear: "M12 15a3 3 0 1 0 0-6 3 3 0 0 0 0 6zM19.4 15a1.7 1.7 0 0 0 .3 1.8l.1.1a2 2 0 1 1-2.8 2.8l-.1-.1a1.7 1.7 0 0 0-2.9 1.2V21a2 2 0 1 1-4 0v-.1a1.7 1.7 0 0 0-2.9-1.2l-.1.1a2 2 0 1 1-2.8-2.8l.1-.1A1.7 1.7 0 0 0 3 15H3a2 2 0 1 1 0-4h.1a1.7 1.7 0 0 0 1.2-2.9l-.1-.1a2 2 0 1 1 2.8-2.8l.1.1a1.7 1.7 0 0 0 2.9-1.2V3a2 2 0 1 1 4 0v.1a1.7 1.7 0 0 0 2.9 1.2l.1-.1a2 2 0 1 1 2.8 2.8l-.1.1a1.7 1.7 0 0 0 1.2 2.9H21a2 2 0 1 1 0 4h-.1a1.7 1.7 0 0 0-1.5 1z",
  refresh: "M20 11a8 8 0 1 0-2.3 5.7M20 4v7h-7", plus: "M12 5v14M5 12h14", trash: "M4 7h16M10 11v6M14 11v6M6 7l1 13h10l1-13M9 7V4h6v3",
  chart: "M3 3v18h18M7 15l4-4 3 3 6-7", undo: "M9 14L4 9l5-5M4 9h11a5 5 0 0 1 0 10h-3", x: "M6 6l12 12M18 6L6 18",
  search: "M11 19a8 8 0 1 0 0-16 8 8 0 0 0 0 16zM21 21l-4.35-4.35",
};
const TYPE_ICON = { metric_view: "metric", genie_space: "genie", dashboard: "dash" };
const Icon = ({ n, s = 18 }) => html`<svg width=${s} height=${s} viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="1.8" strokeLinecap="round" strokeLinejoin="round"><path d=${P[n]} /></svg>`;
const Loading = () => html`<div className="loading"><div className="spinner"></div></div>`;
const Head = ({ eyebrow, title, sub, crumbs, right }) => html`<div className="head"><div>${crumbs && html`<div className="crumbs">${crumbs}</div>`}${eyebrow && html`<div className="eyebrow">${eyebrow}</div>`}<h1>${title}</h1>${sub && html`<p>${sub}</p>`}</div>${right && html`<div className="row">${right}</div>`}</div>`;
function Chip({ st, label }) { const { t } = useContext(Ctx); return html`<span className=${"chip " + (ST[st] || "none")}><i></i>${label || t("status." + st)}</span>`; }
const Orch = ({ o }) => { const { t } = useContext(Ctx); return html`<span className=${"pill " + o}>${t("orch." + o)}</span>`; };
const when = (iso, lang) => iso ? new Date(iso).toLocaleString(LOCALE[lang], { dateStyle: "short", timeStyle: "short" }) : "–";
const fold = (s) => String(s || "").normalize("NFD").replace(/[\u0300-\u036f]/g, "").toLowerCase();
function search(items, q) {
  const words = fold(q).split(/\s+/).filter(Boolean);
  if (!words.length) return items;
  const inName = (a) => words.every((w) => fold(a.title).includes(w));
  return items.filter((a) => { const text = [a.title, a.description, a.key, a.ref].map(fold).join(" "); return words.every((w) => text.includes(w)); })
    .sort((x, y) => inName(y) - inName(x));
}
const PAGE = 20;

function ruleName(t, type, r) { return r.name || t(`rule.${type}.${r.id}.name`); }
function ruleDetail(t, r) { return r.detail && typeof r.detail === "object" ? t(r.detail.k, r.detail.p) : (r.detail || ""); }
function ruleFix(t, type, r) { if (r.fix && typeof r.fix === "object") return t(r.fix.k); return r.fix || t(`rule.${type}.${r.id}.fix`); }

function App() {
  const [hash, setHash] = useState(location.hash || "#/assets");
  const [role, setRole] = useState(localStorage.getItem("role") || "analyst");
  const [lang, setLang] = useState(UI_LANGS.includes(localStorage.getItem("lang")) ? localStorage.getItem("lang") : "");
  const [cat, setCat] = useState(null);
  const [me, setMe] = useState(null);
  const [pend, setPend] = useState(0);
  const [msg, setMsg] = useState(null);
  useEffect(() => { const f = () => { setHash(location.hash || "#/assets"); window.scrollTo(0, 0); }; addEventListener("hashchange", f); return () => removeEventListener("hashchange", f); }, []);
  const loadMe = useCallback(() => api("GET", "/api/me").then((m) => { setMe(m); if (!lang) setLang(m.language || "en"); }).catch(() => {}), [lang]);
  useEffect(() => { loadMe(); }, [role]); // eslint-disable-line
  useEffect(() => { if (!lang) return; api("GET", `/api/i18n/${lang}`).then(setCat); document.documentElement.lang = lang; localStorage.setItem("lang", lang); }, [lang]);
  useEffect(() => { const f = () => api("GET", "/api/promotions?scope=pending").then((r) => setPend(r.promotions.length)).catch(() => {}); f(); const id = setInterval(f, 5000); return () => clearInterval(id); }, []);
  const t = useCallback((k, p) => translate(cat, k, p), [cat]);
  const toast = useCallback((text, err) => { setMsg({ text: String(text).startsWith("ui.") ? translate(cat, text) : text, err }); clearTimeout(toast.h); toast.h = setTimeout(() => setMsg(null), 4500); }, [cat]);
  if (!cat || !me) return html`<${Loading} />`;
  const demo = me.demo_personas;
  const r = demo ? role : me.role;
  const switchRole = (x) => { localStorage.setItem("role", x); setRole(x); go(x === "techlead" ? "#/approvals" : "#/assets"); };
  const parts = hash.replace(/^#\//, "").split("/");
  const views = { assets: Assets, promotions: Promotion, approvals: Approvals, catalog: Catalog, rules: Rules, settings: Settings, deploys: Deploys };
  const View = views[parts[0]] || Assets;
  const nav = [
    (!demo || r === "analyst") && ["assets", "nav.assets", "metric"], r === "techlead" && ["approvals", "nav.approvals", "shield"],
    ["catalog", "nav.catalog", "book"], ["deploys", "nav.deploys", "chart"], ["rules", "nav.rules", "shield"], ["settings", "nav.settings", "gear"],
  ].filter(Boolean);
  const initials = (n) => n.split(" ").map((x) => x[0]).join("").slice(0, 2);
  const person = (k, p, sub) => html`<button className=${r === k ? "on" : ""} onClick=${() => switchRole(k)}><span className="avatar">${initials(p.name)}</span><span className="who"><b>${p.name}</b><span>${sub}</span></span></button>`;
  document.title = `CitizenOps · ${me.company}`;
  return html`<${Ctx.Provider} value=${{ t, toast, role: r, me, lang, reloadMe: loadMe }}>
    <div className="shell">
      <aside className="side">
        <div className="brand"><div className="mark"><${Icon} n="rocket" s=${21} /></div><div><b>CitizenOps</b><span>${me.company} · ${t("app.tagline")}</span></div></div>
        <div className="lang" role="group" aria-label=${t("ui.language")}>${me.languages.filter((l) => UI_LANGS.includes(l)).map((l) => html`<button key=${l} className=${lang === l ? "on" : ""} onClick=${() => setLang(l)}>${l.toUpperCase()}</button>`)}</div>
        <nav className="nav">${nav.map(([id, k, ic]) => html`<a key=${id} href=${"#/" + id} className=${parts[0] === id ? "active" : ""}><${Icon} n=${ic} /> ${t(k)}${id === "approvals" && pend ? html`<span className="count">${pend}</span>` : null}</a>`)}</nav>
        ${demo ? html`<div className="role"><small>${t("ui.view_as")}</small><div className="opts">
          ${person("analyst", me.analyst, t("ui.analyst_sub"))}${person("techlead", me.techlead, t("ui.techlead_sub"))}</div></div>`
          : html`<div className="role"><small>${t("ui.signed_in")}</small><div className="opts"><button className="on"><span className="avatar">${initials(me.name)}</span><span className="who"><b>${me.name}</b><span>${t(r === "techlead" ? "ui.techlead_sub" : "ui.analyst_sub")}</span></span></button></div></div>`}
      </aside>
      <main className="main"><${View} key=${hash + r} args=${parts.slice(1)} /></main>
    </div>
    ${msg && html`<div className=${"toast" + (msg.err ? " err" : "")}>${msg.text}</div>`}
  <//>`;
}

// ---------------------------------------------------------------------------
function Tabs({ value, onChange, counts }) {
  const { t } = useContext(Ctx);
  return html`<div className="tabs">${TYPES.map((k) => html`<button key=${k} className=${value === k ? "on" : ""} onClick=${() => onChange(k)}><${Icon} n=${TYPE_ICON[k]} s=${16} /> ${t("type." + k + ".plural")}${counts && counts[k] != null ? html`<span className="n">${counts[k]}</span>` : null}</button>`)}</div>`;
}

function EnvHml({ last }) {
  const { t } = useContext(Ctx);
  if (!last) return html`<span className="chip none"><i></i>${t("env.never_sent")}</span>`;
  if (last.status === "IN_PROGRESS") return html`<${Chip} st="IN_PROGRESS" />`;
  if (last.status === "ERROR" && last.n_total == null) return html`<${Chip} st="ERROR" />`;
  if (last.n_total == null) return html`<span className="chip none"><i></i>–</span>`;
  const ok = !["REJECTED", "ERROR"].includes(last.status);
  return html`<span className=${"chip " + (ok ? "ok" : "fail")}><i></i>${t(ok ? "env.passed" : "env.rejected", { ok: last.n_ok, total: last.n_total })}</span>`;
}

function FixPanel({ f, onApply, onUndo, onDiscard, busy }) {
  const { t } = useContext(Ctx);
  if (f.status === "running") return html`<div className="sug mt"><div className="row"><div className="spinner sm"></div><b>${t("fix.running")}</b></div>${f.log && f.log.length > 0 && html`<div className="log mt-s">${f.log.join("\n")}</div>`}</div>`;
  if (f.status === "error") return html`<div className="note mt">${t("fix.error", { error: f.error })}</div>`;
  const after = f.after || {};
  return html`<div className="sug mt fix">
    <div className="row between"><div><b><${Icon} n="spark" s=${15} /> ${t("fix.title")}</b><div className="small muted">${t("fix.model", { model: f.model })}</div></div>
      <span className=${"chip " + (after.passed ? "ok" : "warn")}><i></i>${t("fix.result", { before: f.before.n_ok, after: after.n_ok, total: after.n_total })}</span></div>
    ${f.summary && html`<div className="mt-s">${f.summary}</div>`}
    ${f.changes && f.changes.length > 0 && html`<div className="mt-s"><b className="small">${t("fix.changes")}</b><ul className="small soft">${f.changes.map((c, i) => html`<li key=${i}>${c}</li>`)}</ul></div>`}
    <details className="mt-s" open=${f.status === "ready"}><summary className="small"><b>${t("fix.diff")}</b></summary>
      <pre className="diff mt-s">${f.diff.map(([op, line], i) => html`<div key=${i} className=${op === "+" ? "add" : op === "-" ? "del" : ""}>${op === " " ? "  " : op + " "}${line}</div>`)}</pre></details>
    ${f.status === "ready" || f.status === "undone" ? html`<div className="row mt">${f.status === "undone" && html`<span className="small muted">${t("fix.undone")}</span>`}
        <button className="btn ok" disabled=${busy} onClick=${onApply}><${Icon} n="check" s=${15} /> ${t("fix.apply")}</button>
        <button className="btn" disabled=${busy} onClick=${onDiscard}>${t("fix.discard")}</button></div>`
      : f.status === "applied" ? html`<div className="row between mt"><span className="chip ok"><i></i>${t("fix.applied")}</span>
        <button className="btn sm" disabled=${busy} onClick=${onUndo}><${Icon} n="undo" s=${14} /> ${t("fix.undo")}</button></div>` : null}
  </div>`;
}

function DevCheck({ a, type, onClose }) {
  const { t, toast } = useContext(Ctx);
  const [run, setRun] = useState(0);
  const [c, setC] = useState({ status: "running" });
  const [f, setF] = useState(null);
  const [busy, setBusy] = useState(false);
  const q = `ref=${encodeURIComponent(a.ref)}`;
  useEffect(() => {
    let stop = false, id;
    setC({ status: "running" });
    const tick = async () => { try { const r = await api("GET", `/api/check?${q}`); if (stop) return; setC(r); if (r.status === "running") id = setTimeout(tick, 2000); } catch (e) { if (!stop) setC({ status: "error", error: e.message }); } };
    api("POST", "/api/check", { type, ref: a.ref }).then(() => { id = setTimeout(tick, 1500); }).catch((e) => setC({ status: "error", error: e.message }));
    return () => { stop = true; clearTimeout(id); };
  }, [a.ref, run]); // eslint-disable-line
  const pollFix = useCallback(async () => {
    try { const r = await api("GET", `/api/fix?${q}`); setF(r.status === "none" ? null : r); if (r.status === "running") setTimeout(pollFix, 2500); } catch (e) { /* ignore */ }
  }, [q]);
  useEffect(() => { if (type === "metric_view") pollFix(); }, [a.ref]); // eslint-disable-line
  async function act(path, done) {
    setBusy(true);
    try { const r = await api("POST", path, { ref: a.ref }); setF(r.status === "none" ? null : r); if (done) done(r); } catch (e) { toast(e.message, true); }
    setBusy(false);
  }
  const fix = () => act("/api/fix", () => setTimeout(pollFix, 2000));
  const apply = () => act("/api/fix/apply", () => { toast(t("fix.applied")); setRun(run + 1); });
  const undo = () => act("/api/fix/undo", () => { toast(t("fix.undone")); setRun(run + 1); });
  const done = c.status === "done", res = c.results || {};
  const canFix = type === "metric_view" && done && !c.passed && (!f || ["error", "undone"].includes(f.status) || (f.status === "applied"));
  return html`<div className="card check">
    <div className="row between"><div className="row"><${Icon} n="shield" /><div><h3>${t("check.title")} · <span className=${type === "metric_view" ? "mono" : ""}>${a.title}</span></h3><div className="small muted">${t("check.sub")}</div></div></div>
      <div className="row">${done && html`<${Score} ok=${c.passed} n=${c.n_ok} total=${c.n_total} />`}<button className="btn sm" onClick=${onClose} aria-label=${t("check.close")}><${Icon} n="x" s=${14} /></button></div></div>
    ${c.status === "running" && html`<div className="row mt"><div className="spinner sm"></div><span className="soft">${t("check.running")}</span></div>`}
    ${c.status === "error" && html`<div className="note mt">${c.error}</div>`}
    ${done && html`<div className=${"banner mt " + (c.passed ? "ok" : "")} style=${{ background: c.passed ? "var(--pass)" : "var(--fail)" }}>${c.passed ? t("check.passed") : t("check.failed", { n: c.n_total - c.n_ok })}</div>`}
    ${done && html`<${RuleList} type=${type} rules=${res.rules || []} />`}
    ${done && res.iq && html`<${IqCard} iq=${res.iq} />`}
    ${f && html`<${FixPanel} f=${f} busy=${busy} onApply=${apply} onUndo=${undo} onDiscard=${() => setF(null)} />`}
    <div className="row mt">
      ${canFix && (!f || f.status !== "applied") && html`<button className="btn primary" disabled=${busy} onClick=${fix}><${Icon} n="spark" s=${15} /> ${t("fix.button")}</button>`}
      ${done && html`<button className="btn" onClick=${() => setRun(run + 1)}><${Icon} n="refresh" s=${14} /> ${t("check.again")}</button>`}
    </div>
  </div>`;
}

function Assets() {
  const { t, toast, me, lang } = useContext(Ctx);
  const [type, setType] = useState(localStorage.getItem("type") || "metric_view");
  const [area, setArea] = useState({});
  const [busy, setBusy] = useState(null);
  const [checking, setChecking] = useState(null);
  const [refresh, setRefresh] = useState(0);
  const [q, setQ] = useState("");
  const [limit, setLimit] = useState(PAGE);
  const [s, reload] = useData(() => api("GET", `/api/assets?type=${type}${refresh ? "&refresh=1" : ""}`), [type, refresh], 15000);
  const pick = (k) => { localStorage.setItem("type", k); setType(k); setChecking(null); setQ(""); setLimit(PAGE); };
  const fresh = s.data && s.data.type === type, all = fresh ? s.data.assets : [];
  const found = search(all, q), shown = found.slice(0, limit), searching = fold(q).trim() !== "";
  async function promote(a) {
    setBusy(a.ref);
    try { const p = await api("POST", "/api/promote", { type, ref: a.ref, name: a.name, area: area[a.ref] || (a.last && a.last.area) || me.areas[0] }); toast(t("ui.sent")); go(`#/promotions/${p.id}`); }
    catch (e) { toast(e.message, true); setBusy(null); }
  }
  const dev = me.envs.dev;
  return html`<div className="stack">
    <${Head} eyebrow=${t("ui.analyst_sub")} title=${t("assets.title")} sub=${t("assets.sub")} right=${html`<span className="small muted">${t("ui.orchestrated_by")}</span> <${Orch} o=${me.orchestrator} />`} />
    <${Tabs} value=${type} onChange=${pick} />
    <div className="search">
      <label className="field"><${Icon} n="search" s=${17} /><input type="search" value=${q} placeholder=${t("assets.search." + type)} aria-label=${t("assets.search." + type)}
        onChange=${(e) => { setQ(e.target.value); setLimit(PAGE); }} /></label>
      <span className="small muted">${searching && fresh ? t("assets.found." + type, { n: found.length, total: all.length }) : t("assets.where." + type, { schema: `${dev.catalog}.${dev.schema}`, folder: dev.folder })}</span>
      <button className="btn sm" onClick=${() => setRefresh(refresh + 1)}><${Icon} n="refresh" s=${14} /> ${t("ui.refresh")}</button></div>
    ${s.error ? html`<div className="card">${s.error}</div>` : !fresh ? html`<${Loading} />` : html`<div className="stack">
      ${all.length === 0 && html`<div className="card empty">${t("assets.empty." + type)}</div>`}
      ${all.length > 0 && found.length === 0 && html`<div className="card empty">${t("assets.no_match." + type, { q: q.trim() })}</div>`}
      ${shown.map((a) => {
        const u = a.last, active = u && ACTIVE.includes(u.status);
        return html`<${React.Fragment} key=${a.ref}><div className="card agent">
          <div>
            <div className="row"><${Icon} n=${TYPE_ICON[type]} /><h3 className=${type === "metric_view" ? "mono" : ""}>${a.title}</h3></div>
            <div className="small muted mono mt-s">${a.key}</div>
            ${a.description && html`<div className="soft small mt-s">${a.description}</div>`}
            <div className="envs">
              <div className="env"><small>${t("stage.dev")}</small><span className="chip ok"><i></i>${t("env.editing")}</span></div><span className="arrow"><${Icon} n="arrow" /></span>
              <div className="env"><small>${t("stage.staging")}</small><${EnvHml} last=${u} /></div><span className="arrow"><${Icon} n="arrow" /></span>
              <div className="env"><small>${t("stage.prod")}</small>${u && ["AWAITING_APPROVAL", "PUBLISHING"].includes(u.status) ? html`<${Chip} st=${u.status} />` : a.certified ? html`<span className="chip ok"><i></i>${t("env.certified", { v: a.certified.version })}</span>` : html`<span className="chip none"><i></i>${t("env.not_published")}</span>`}</div>
            </div>
            ${u && html`<div className="small mt-s"><a href=${`#/promotions/${u.id}`}>${t("assets.see_attempt", { n: u.attempt, at: when(u.created_at, lang) })}</a> · <${Orch} o=${u.orchestrator} /></div>`}
          </div>
          <div className="row" style=${{ flexDirection: "column", alignItems: "stretch", minWidth: "240px" }}>
            <label className="small muted">${t("assets.area")}</label>
            <select className="input" value=${area[a.ref] || (u && u.area) || me.areas[0]} onChange=${(e) => setArea({ ...area, [a.ref]: e.target.value })}>${me.areas.map((x) => html`<option key=${x}>${x}</option>`)}</select>
            <button className="btn" onClick=${() => setChecking(checking === a.ref ? null : a.ref)}><${Icon} n="shield" s=${16} /> ${t("check.button")}</button>
            <button className="btn primary" disabled=${active || busy === a.ref} onClick=${() => promote(a)}><${Icon} n="rocket" s=${16} /> ${u && ["REJECTED", "ERROR", "DECLINED"].includes(u.status) ? t("assets.send_again") : t("assets.send")}</button>
            ${a.certified && a.certified.object_url && html`<a className="btn" href=${a.certified.object_url} target="_blank"><${Icon} n="ext" s=${15} /> ${t("assets.open_prod")}</a>`}
            <a className="btn" href=${a.url} target="_blank"><${Icon} n="ext" s=${15} /> ${t("assets.open_dev")}</a>
          </div>
        </div>
        ${checking === a.ref && html`<${DevCheck} a=${a} type=${type} onClose=${() => setChecking(null)} />`}<//>`;
      })}
      ${found.length > shown.length && html`<div className="row" style=${{ justifyContent: "center" }}><button className="btn" onClick=${() => setLimit(limit + PAGE)}>${t("assets.more", { n: found.length - shown.length })}</button></div>`}</div>`}
  </div>`;
}

// ---------------------------------------------------------------------------
function Steps({ p }) {
  const { t, me } = useContext(Ctx);
  return html`<div className="steps">${me.steps.map((k, i) => {
    const e = p.steps[k] || {};
    const icon = e.status === "ok" ? "✓" : e.status === "failed" ? "✕" : e.status === "waiting" ? "…" : i + 1;
    return html`<div key=${k} className=${"step " + (e.status || "")}><div className="ball">${icon}</div><b>${t("step." + k)}</b><span>${t("step." + k + ".sub." + p.orchestrator)}</span></div>`;
  })}</div>`;
}

function RuleList({ type, rules }) {
  const { t } = useContext(Ctx);
  return html`<div className="mt">${rules.map((x) => html`<div key=${x.id} className="req">
    <span className="ic" style=${{ background: x.ok ? "var(--pass)" : "var(--fail)" }}>${x.ok ? "✓" : "✕"}</span>
    <div style=${{ flex: 1 }}><b>${ruleName(t, type, x)}</b>${x.kind === "ai" && html` <span className="tag">${t("gate.ai_rule")}</span>`}<div className="small soft">${ruleDetail(t, x)}</div>
      ${!x.ok && html`<div className="small mt-s" style=${{ color: "var(--navy)" }}><b>${t("gate.how_to_fix")}</b> ${ruleFix(t, type, x)}</div>`}</div></div>`)}</div>`;
}

const Score = ({ ok, n, total }) => html`<div className=${"big " + (ok ? "ok" : "fail")} style=${{ fontSize: "34px" }}>${n}<span className="small muted" style=${{ fontSize: "15px" }}> / ${total}</span></div>`;

function IqCard({ iq }) {
  const { t } = useContext(Ctx);
  return html`<div className="sug mt"><div className="row between"><b>${t("iq.title")}</b><span className=${"chip " + (iq.score >= 7 ? "ok" : "warn")}><i></i>${t("iq.score", { score: iq.score, total: iq.total })}</span></div>
    <div className="iq mt-s">${iq.checks.map((c) => html`<span key=${c.label} className=${"chip " + (c.ok ? "ok" : "none")} title=${c.detail}><i></i>${c.label}</span>`)}</div></div>`;
}

function RulesCard({ p, stage }) {
  const { t, lang } = useContext(Ctx);
  const r = p[stage]; if (!r) return null;
  const res = r.results || {};
  const rules = res.rules || [];
  const fails = rules.filter((x) => !x.ok);
  const values = res.values || [];
  return html`<div className="card">
    <div className="row between"><div className="row"><${Icon} n="shield" /><div><h3>${t("gate.title." + stage)}</h3>
      <div className="small muted">${t("gate.sub", { orch: t("orch." + (r.orchestrator || p.orchestrator)), schema: r.object_name || "" })}${r.run_ref ? html` · <a href=${r.run_ref} target="_blank">${t("gate.open_run")}</a>` : null}</div></div></div>
      <${Score} ok=${r.passed} n=${r.n_ok} total=${r.n_total} /></div>
    ${res.error && html`<div className="note mt">${res.error}</div>`}
    <${RuleList} type=${p.asset_type} rules=${rules} />
    ${res.iq && html`<${IqCard} iq=${res.iq} />`}
    ${fails.length > 0 && stage === "staging" && html`<div className="note mt">${t("gate.fix_note." + p.asset_type)}</div>`}
    ${values.length > 0 && values[0].measure !== undefined && html`<table className="mt"><thead><tr><th>${t("gate.measure")}</th><th>${t("gate.value")}</th><th>${t("gate.time")}</th></tr></thead><tbody>
      ${values.map((v) => html`<tr key=${v.measure}><td>${v.measure}</td><td>${v.value == null ? "–" : v.pct ? (100 * v.value).toLocaleString(LOCALE[lang], { maximumFractionDigits: 2 }) + "%" : v.value.toLocaleString(LOCALE[lang], { maximumFractionDigits: 2 })}</td><td>${v.seconds} s</td></tr>`)}</tbody></table>`}
    ${values.length > 0 && values[0].dataset !== undefined && html`<table className="mt"><thead><tr><th>${t("gate.dataset")}</th><th>${t("gate.time")}</th></tr></thead><tbody>
      ${values.map((v) => html`<tr key=${v.dataset}><td>${v.dataset}</td><td>${v.seconds} s</td></tr>`)}</tbody></table>`}
    ${res.benchmark && html`<div className="small soft mt">${t("gate.benchmark", { pct: Math.round(100 * res.benchmark.accuracy), ok: res.benchmark.num_correct, total: res.benchmark.num_questions })}</div>`}
  </div>`;
}

function Decision({ p, reload }) {
  const { t, toast, role, me } = useContext(Ctx);
  const [comment, setComment] = useState("");
  const [busy, setBusy] = useState(false);
  if (role !== "techlead") return html`<div className="card row between"><div className="row"><${Icon} n="shield" /><div><h3>${t("decision.waiting_title")}</h3><div className="small muted">${t("decision.waiting_sub", { name: me.demo_personas ? me.techlead.name : t("ui.a_tech_lead") })}</div></div></div><${Chip} st="AWAITING_APPROVAL" /></div>`;
  async function decide(decision) {
    setBusy(true);
    try { await api("POST", `/api/promotions/${p.id}/decide`, { decision, comment: comment || t("decision.default_comment") }); toast(t(decision === "approve" ? "decision.approved_toast" : "decision.declined_toast")); await reload(); }
    catch (e) { toast(e.message, true); }
    setBusy(false);
  }
  return html`<div className="card" style=${{ borderColor: "#E0A63A", borderWidth: "1.5px" }}>
    <div className="row"><${Icon} n="shield" /><h3>${t("decision.title")}</h3></div>
    <div className="soft mt-s">${t("decision.sub." + p.orchestrator, { owner: p.owner_name, area: p.area, pr: p.git && p.git.pr ? "#" + p.git.pr.number : "" })}</div>
    <textarea className="input mt" rows="2" placeholder=${t("decision.default_comment")} value=${comment} onChange=${(e) => setComment(e.target.value)} aria-label=${t("decision.comment")}></textarea>
    <div className="row mt"><button className="btn ok" disabled=${busy} onClick=${() => decide("approve")}><${Icon} n="check" s=${16} /> ${t("decision.approve")}</button><button className="btn no" disabled=${busy} onClick=${() => decide("decline")}>${t("decision.decline")}</button></div>
  </div>`;
}

function Certified({ p }) {
  const { t, lang } = useContext(Ctx);
  const r = p.prod || {}, c = p.certified || {}, a = p.approval || {};
  return html`<div className="card row" style=${{ gap: "22px", alignItems: "flex-start" }}>
    <div className="seal">${t("cert.seal")}</div>
    <div style=${{ flex: 1 }}><h3>${t("cert.title." + p.asset_type)}</h3>
      <table className="mt"><tbody>
        <tr><td className="muted">${t("cert.object")}</td><td><b className="mono">${r.object_name}</b></td></tr>
        <tr><td className="muted">${t("cert.owner")}</td><td><b>${p.owner_name}</b> · ${p.area}</td></tr>
        <tr><td className="muted">${t("cert.approved_by")}</td><td>${a.name} · ${when(a.at, lang)}</td></tr>
        <tr><td className="muted">${t("cert.version")}</td><td>v${c.version}${p.git && p.git.tag ? html` · <a href=${p.git.tag.url} target="_blank">${p.git.tag.name}</a>` : null}</td></tr>
        <tr><td className="muted">${t("cert.access")}</td><td>${t("cert.access." + p.asset_type)}</td></tr>
      </tbody></table>
      <div className="row mt">${r.object_url && html`<a className="btn primary" href=${r.object_url} target="_blank"><${Icon} n="ext" s=${15} /> ${t("cert.open." + p.asset_type)}</a>`}</div>
    </div></div>`;
}

function GitCard({ p }) {
  const { t, lang } = useContext(Ctx);
  const g = p.git; if (!g || !g.repo) return null;
  return html`<div className="card"><div className="row between"><div className="row"><${Icon} n="git" /><div><h3>${t("git.title")}</h3><div className="small muted">${t("git.sub." + p.orchestrator)}</div></div></div>
    <div className="row">${g.pr && html`<a className="btn" href=${g.pr.url} target="_blank">${t("git.pr", { n: g.pr.number })} · ${t("git.pr_state." + (g.pr.state || "open"))}</a>`}
      ${g.tag && html`<a className="btn" href=${g.tag.url} target="_blank">${t("git.tag")} ${g.tag.name}</a>`}
      <a className="btn" href=${g.folder_url || g.repo.url} target="_blank"><${Icon} n="ext" s=${15} /> ${g.repo.full_name}</a></div></div>
    <div className="mt">${(g.commits || []).map((c) => html`<div key=${c.sha} className="commit"><a href=${c.url} target="_blank"><code>${c.short}</code></a><div>${c.message}${g.approved_sha === c.sha ? html` <span className="chip ok"><i></i>${t("git.in_prod")}</span>` : null}</div><span className="small muted">${c.author} · ${when(c.at, lang)}</span></div>`)}</div></div>`;
}

function Promotion({ args }) {
  const { t, me, lang } = useContext(Ctx);
  const id = args[0];
  const [s, reload] = useData(() => api("GET", `/api/promotions/${id}`), [id], 3000);
  if (s.loading) return html`<${Loading} />`;
  if (s.error) return html`<div className="card">${s.error}</div>`;
  const p = s.data;
  return html`<div className="stack">
    <${Head} crumbs=${html`<a href="#/assets">${t("nav.assets")}</a> / ${t("promo.attempt", { n: p.attempt })}`}
      eyebrow=${`${t("type." + p.asset_type)} · ${p.owner_name} · ${p.area} · ${when(p.created_at, lang)}`} title=${p.title}
      right=${html`<${Orch} o=${p.orchestrator} /><span className=${"chip " + (ST[p.status] || "none")} style=${{ fontSize: "13px", padding: "5px 12px" }}><i></i>${t("status." + p.status)}</span>`} />
    <div className="card"><${Steps} p=${p} /></div>
    ${p.error && html`<div className="note">${p.error}</div>`}
    ${p.status === "CERTIFIED" && html`<${Certified} p=${p} />`}
    ${p.status === "AWAITING_APPROVAL" && html`<${Decision} p=${p} reload=${reload} />`}
    ${p.status === "DECLINED" && p.approval && html`<div className="banner" style=${{ background: "var(--fail)" }}>${t("promo.declined", { name: p.approval.name, comment: p.approval.comment })}</div>`}
    ${p.prod && p.status !== "CERTIFIED" && html`<${RulesCard} p=${p} stage="prod" />`}
    <${RulesCard} p=${p} stage="staging" />
    <${GitCard} p=${p} />
    ${p.definition && html`<div className="card"><details><summary><b>${t("promo.definition")}</b> · <span className="mono">${p.main_file}</span></summary><pre className="sql mt-s" style=${{ maxHeight: "420px", overflow: "auto" }}>${p.definition}</pre></details></div>`}
    <div className="card"><h3>${t("promo.log")}</h3>
      ${me.steps.map((k) => { const e = p.steps[k] || {}; if (!e.log || !e.log.length) return null;
        return html`<details key=${k} className="mt-s" open=${e.status === "running"}><summary>${t("step." + k)} · ${t("stepst." + (e.status || "pending"))}</summary>
          ${e.run_url && html`<a className="small" href=${e.run_url} target="_blank">${t(p.orchestrator === "jobs" ? "promo.open_job" : "promo.open_workflow")}</a>`}<div className="log">${e.log.join("\n")}</div></details>`; })}
    </div>
  </div>`;
}

// ---------------------------------------------------------------------------
function List({ scope, empty }) {
  const { t, lang } = useContext(Ctx);
  const [s] = useData(() => api("GET", `/api/promotions?scope=${scope}`), [scope], 5000);
  if (s.loading) return html`<${Loading} />`;
  const ps = s.data.promotions;
  if (!ps.length) return html`<div className="card empty">${empty}</div>`;
  return html`<div className="card" style=${{ padding: 0, overflow: "hidden" }}><table><thead><tr><th>${t("list.asset")}</th><th>${t("list.type")}</th><th>${t("list.owner")}</th><th>${t("list.attempt")}</th><th>${t("list.rules")}</th><th>${t("list.orch")}</th><th>${t("list.when")}</th><th>${t("list.status")}</th></tr></thead><tbody>
    ${ps.map((p) => html`<tr key=${p.id} className="click" onClick=${() => go(`#/promotions/${p.id}`)}><td><b>${p.title}</b><div className="small muted mono">${p.asset_key}</div></td><td>${t("type." + p.asset_type)}</td><td>${p.owner_name}<div className="small muted">${p.area}</div></td><td>${p.attempt}</td><td>${p.n_total != null ? `${p.n_ok} / ${p.n_total}` : "–"}</td><td><${Orch} o=${p.orchestrator} /></td><td className="small">${when(p.created_at, lang)}</td><td><${Chip} st=${p.status} /></td></tr>`)}
  </tbody></table></div>`;
}

function Approvals() {
  const { t } = useContext(Ctx);
  const [s] = useData(() => api("GET", "/api/overview"), [], 8000);
  const o = s.data;
  return html`<div className="stack">
    <${Head} eyebrow=${t("ui.techlead_sub")} title=${t("approvals.title")} sub=${t("approvals.sub")} />
    ${o && html`<div className="kpis">${[["certified", "ok"], ["pending", "warn"], ["rejected", "fail"], ["in_flight", "run"], ["registry", "ok"]].map(([k]) => html`<div key=${k} className="card"><b>${o[k]}</b><span>${t("kpi." + k)}</span></div>`)}</div>`}
    <${List} scope="pending" empty=${t("approvals.empty")} />
    <h3 className="mt">${t("approvals.all")}</h3><${List} scope="all" empty=${t("approvals.none")} />
  </div>`;
}

function Catalog() {
  const { t, lang, me } = useContext(Ctx);
  const person = (email) => [me.analyst, me.techlead].find((p) => p && p.email === email)?.name || email;
  const [type, setType] = useState("");
  const [s] = useData(() => api("GET", "/api/registry"), [], 10000);
  if (s.loading) return html`<${Loading} />`;
  const all = (s.data && s.data.assets) || [];
  const counts = Object.fromEntries(TYPES.map((k) => [k, all.filter((a) => a.asset_type === k).length]));
  const items = type ? all.filter((a) => a.asset_type === type) : all;
  return html`<div className="stack">
    <${Head} eyebrow=${t("catalog.eyebrow")} title=${t("catalog.title")} sub=${t("catalog.sub")} />
    <div className="row"><button className=${"btn sm" + (type === "" ? " dark" : "")} onClick=${() => setType("")}>${t("catalog.all")} (${all.length})</button>
      ${TYPES.map((k) => html`<button key=${k} className=${"btn sm" + (type === k ? " dark" : "")} onClick=${() => setType(k)}><${Icon} n=${TYPE_ICON[k]} s=${14} /> ${t("type." + k + ".plural")} (${counts[k]})</button>`)}</div>
    ${items.length === 0 ? html`<div className="card empty">${t("catalog.empty")}</div>` : html`<div className="card" style=${{ padding: 0, overflowX: "auto" }}><table><thead><tr><th>${t("list.asset")}</th><th>${t("list.type")}</th><th>${t("cert.owner")}</th><th>${t("cert.approved_by")}</th><th>${t("cert.version")}</th><th>${t("catalog.certified_at")}</th><th></th></tr></thead><tbody>
      ${items.map((a) => html`<tr key=${a.asset_key}><td><b>${a.title}</b><div className="small muted mono" style=${{ wordBreak: "break-all" }}>${a.object_name}</div>${a.description && html`<div className="small soft">${a.description}</div>`}</td><td>${t("type." + a.asset_type)}</td><td>${a.owner_name}<div className="small muted">${a.area}</div></td><td>${person(a.approved_by)}</td><td>v${a.version}</td><td className="small">${when(a.certified_at, lang)}</td><td>${a.object_url && html`<a className="btn sm" href=${a.object_url} target="_blank"><${Icon} n="ext" s=${14} /> ${t("catalog.open")}</a>`}</td></tr>`)}
    </tbody></table></div>`}
  </div>`;
}

function Deploys() {
  const { t, lang } = useContext(Ctx);
  const [s] = useData(() => api("GET", "/api/deploys"), [], 15000);
  if (s.loading) return html`<${Loading} />`;
  if (s.error) return html`<div className="note">${s.error}</div>`;
  const d = s.data, max = Math.max(1, ...d.top_rules.map((r) => r.n));
  const kpis = [[d.certified, "deploys.certified"], [d.lead_time == null ? "–" : t("deploys.minutes", { n: d.lead_time }), "deploys.lead_time"],
    [d.first_pass == null ? "–" : Math.round(d.first_pass * 100) + "%", "deploys.first_pass"], [d.runs, "deploys.runs"]];
  return html`<div className="stack">
    <${Head} eyebrow=${t("deploys.eyebrow")} title=${t("deploys.title")} sub=${t("deploys.sub")}
      right=${d.dashboard_url && html`<a className="btn dark" href=${d.dashboard_url} target="_blank"><${Icon} n="chart" s=${15} /> ${t("deploys.open")}</a>`} />
    <div className="kpis k4">${kpis.map(([v, k]) => html`<div key=${k} className="card"><b>${v}</b><span>${t(k)}</span></div>`)}</div>
    ${d.promotions === 0 ? html`<div className="card empty">${t("deploys.none")}</div>` : html`<div className="grid2">
      <div className="card"><h3>${t("deploys.top_rules")}</h3>
        ${d.top_rules.map((r) => html`<div key=${r.rule} className="mt-s"><div className="row between small"><span>${r.rule}</span><b>${t("deploys.fails", { n: r.n })}</b></div>
          <div className="bar"><i style=${{ width: (100 * r.n / max) + "%" }}></i></div></div>`)}</div>
      <div className="card" style=${{ padding: 0, overflowX: "auto" }}><table><thead><tr><th>${t("list.asset")}</th><th>${t("deploys.stage")}</th><th>${t("deploys.result")}</th><th></th></tr></thead><tbody>
        ${d.recent.map((r, i) => html`<tr key=${i}><td><b>${r.title || "–"}</b><div className="small muted">${r.owner_name} · ${t("type." + r.asset_type)}</div></td>
          <td>${t("stage." + r.stage)}<div className="small muted"><${Orch} o=${r.orchestrator} /></div></td>
          <td><span className=${"chip " + (r.n_ok === r.n_total ? "ok" : "fail")}><i></i>${r.n_ok}/${r.n_total}</span></td>
          <td className="small muted">${when(r.finished_at, lang)}</td></tr>`)}
      </tbody></table></div></div>`}
  </div>`;
}

// ---------------------------------------------------------------------------
function Rules() {
  const { t, toast } = useContext(Ctx);
  const [type, setType] = useState("metric_view");
  const [s, reload] = useData(() => api("GET", "/api/rules"), [], 0);
  const [draft, setDraft] = useState(null);
  const [busy, setBusy] = useState(false);
  if (s.loading) return html`<${Loading} />`;
  if (s.error) return html`<div className="card">${s.error}</div>`;
  const { rules, can_edit } = s.data;
  const mine = rules.filter((r) => r.asset_type === type || r.asset_type === "all");
  const fixed = mine.filter((r) => r.kind === "fixed"), ai = mine.filter((r) => r.kind === "ai");
  async function save(r) { setBusy(true); try { await api("POST", "/api/rules", r); toast(t("rules.saved")); await reload(); setDraft(null); } catch (e) { toast(e.message, true); } setBusy(false); }
  async function del(r) { setBusy(true); try { await api("POST", "/api/rules/delete", { asset_type: r.asset_type, id: r.id }); toast(t("rules.deleted")); await reload(); } catch (e) { toast(e.message, true); } setBusy(false); }
  return html`<div className="stack">
    <${Head} eyebrow=${t("rules.eyebrow")} title=${t("rules.title")} sub=${t("rules.sub")} />
    ${!can_edit && html`<div className="note">${t("rules.readonly")}</div>`}
    <${Tabs} value=${type} onChange=${setType} />
    <div className="card"><h3>${t("rules.fixed")}</h3><div className="small muted">${t("rules.fixed_sub")}</div>
      <div className="mt">${fixed.map((r) => html`<div key=${r.id} className="req">
        <button className=${"switch" + (r.active ? " on" : "")} disabled=${!can_edit || busy} onClick=${() => save({ ...r, active: !r.active })} aria-label=${ruleName(t, type, r)}></button>
        <div style=${{ flex: 1 }}><b>${ruleName(t, type, r)}</b><div className="small soft">${t(`rule.${type}.${r.id}.desc`)}</div>
          ${Object.keys(r.params || {}).length > 0 && html`<div className="mt-s">${Object.entries(r.params).map(([k, v]) => html`<label key=${k} className="param">${t("param." + k)}
            <input className="input" disabled=${!can_edit || busy} defaultValue=${v} onBlur=${(e) => { const nv = typeof v === "number" ? Number(e.target.value) : e.target.value; if (nv !== v) save({ ...r, params: { ...r.params, [k]: nv } }); }} /></label>`)}</div>`}
          ${r.updated_by && r.updated_by !== "citizenops-app" && html`<div className="small muted mt-s">${t("rules.updated_by", { who: r.updated_by })}</div>`}</div></div>`)}</div></div>
    <div className="card genie"><div className="row between"><div><h3>${t("rules.ai")} <span className="tag">${t("gate.ai_rule")}</span></h3><div className="small muted">${t("rules.ai_sub")}</div></div>
      ${can_edit && !draft && html`<button className="btn primary" onClick=${() => setDraft({ asset_type: type, name: "", criterion: "", fix: "" })}><${Icon} n="plus" s=${15} /> ${t("rules.new")}</button>`}</div>
      ${ai.length === 0 && !draft && html`<div className="empty">${t("rules.ai_empty")}</div>`}
      ${ai.map((r) => html`<div key=${r.id} className="sug mt">
        <div className="row between"><div className="row"><button className=${"switch" + (r.active ? " on" : "")} disabled=${!can_edit || busy} onClick=${() => save({ ...r, active: !r.active })} aria-label=${r.name}></button><b>${r.name}</b>
          <span className="pill">${r.asset_type === "all" ? t("rules.all_types") : t("type." + r.asset_type)}</span></div>
          ${can_edit && html`<button className="btn sm no" disabled=${busy} onClick=${() => del(r)}><${Icon} n="trash" s=${14} /> ${t("rules.delete")}</button>`}</div>
        <div className="small soft mt-s"><b>${t("rules.criterion")}</b> ${r.criterion}</div>${r.fix && html`<div className="small soft mt-s"><b>${t("gate.how_to_fix")}</b> ${r.fix}</div>`}</div>`)}
      ${draft && html`<div className="sug mt">
        <label className="small muted">${t("rules.applies_to")}</label>
        <select className="input" value=${draft.asset_type} onChange=${(e) => setDraft({ ...draft, asset_type: e.target.value })}>${[...TYPES, "all"].map((k) => html`<option key=${k} value=${k}>${k === "all" ? t("rules.all_types") : t("type." + k)}</option>`)}</select>
        <label className="small muted mt-s" style=${{ display: "block" }}>${t("rules.name")}</label><input className="input" value=${draft.name} onChange=${(e) => setDraft({ ...draft, name: e.target.value })} />
        <label className="small muted mt-s" style=${{ display: "block" }}>${t("rules.criterion")}</label><textarea className="input" rows="3" placeholder=${t("rules.criterion_ph")} value=${draft.criterion} onChange=${(e) => setDraft({ ...draft, criterion: e.target.value })}></textarea>
        <label className="small muted mt-s" style=${{ display: "block" }}>${t("gate.how_to_fix")}</label><input className="input" value=${draft.fix} onChange=${(e) => setDraft({ ...draft, fix: e.target.value })} />
        <div className="row mt"><button className="btn primary" disabled=${busy} onClick=${() => save(draft)}>${t("rules.save")}</button><button className="btn" onClick=${() => setDraft(null)}>${t("rules.cancel")}</button></div></div>`}
    </div>
  </div>`;
}

function Settings() {
  const { t, toast, role, me, reloadMe } = useContext(Ctx);
  const [busy, setBusy] = useState(false);
  const canAdmin = role === "techlead" || me.can_admin;
  async function pick(o) {
    if (!canAdmin) return toast(t("ui.err.techlead_only"), true);
    if (o === me.orchestrator) return;
    setBusy(true); try { await api("POST", "/api/settings", { orchestrator: o }); await reloadMe(); toast(t("settings.saved", { orch: t("orch." + o) })); } catch (e) { toast(e.message, true); } setBusy(false);
  }
  const card = (o, link, linkLabel) => html`<div className=${"card" + (me.orchestrator === o ? " on" : "")} onClick=${() => !busy && pick(o)} role="button" aria-pressed=${me.orchestrator === o}>
    <div className="row between"><h3>${t("orch." + o)}</h3>${me.orchestrator === o ? html`<span className="chip ok"><i></i>${t("settings.active")}</span>` : html`<span className="chip none"><i></i>${t("settings.inactive")}</span>`}</div>
    <div className="small soft mt-s">${t("settings." + o + ".sub")}</div>
    <ol>${[1, 2, 3, 4].map((i) => html`<li key=${i}>${t(`settings.${o}.step${i}`)}</li>`)}</ol>
    <div className="small muted mt">${t("settings." + o + ".when")}</div>
    ${link && html`<a className="btn sm mt" href=${link} target="_blank" onClick=${(e) => e.stopPropagation()}><${Icon} n="ext" s=${14} /> ${linkLabel}</a>`}
  </div>`;
  return html`<div className="stack">
    <${Head} eyebrow=${t("settings.eyebrow")} title=${t("settings.title")} sub=${t("settings.sub")} />
    ${!canAdmin && html`<div className="note">${t("settings.readonly")}</div>`}
    <div className="orch">${card("jobs", me.job_url, t("settings.open_job"))}${card("github_actions", me.actions_url, t("settings.open_actions"))}</div>
    <div className="card"><h3>${t("settings.envs")}</h3><table className="mt"><thead><tr><th>${t("settings.env")}</th><th>${t("settings.schema")}</th><th>${t("settings.folder")}</th></tr></thead><tbody>
      ${["dev", "staging", "prod"].map((k) => html`<tr key=${k}><td><b>${t("stage." + k)}</b></td><td className="mono">${me.envs[k].catalog}.${me.envs[k].schema}</td><td className="mono">${me.envs[k].folder}</td></tr>`)}</tbody></table>
      <div className="row mt">${me.repo_url && html`<a className="btn sm" href=${me.repo_url} target="_blank"><${Icon} n="git" s=${14} /> ${me.repo}</a>`}</div></div>
  </div>`;
}

ReactDOM.createRoot(document.getElementById("root")).render(html`<${App} />`);
