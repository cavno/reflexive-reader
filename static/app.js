// 五阶反身阅读器 · 前端
const $ = (s, el = document) => el.querySelector(s);
const $$ = (s, el = document) => [...el.querySelectorAll(s)];

const S = {
  orders: [], labels: {}, config: {}, jobs: [], jobsLoaded: false, _histPromise: null, navSeq: 0,
  job: null, tab: "synth", versionSel: {}, rwVer: null, poll: null, paneKey: "", src: "file", file: null,
  view: "empty", quick: "all", lib: null, orgOpen: false,
  health: {}, checking: new Set(), hrows: null, cmp: null, pdfStatus: null, sibCount: new Map(), docTitle: new Map(),
  session: { role: "guest" },
};
const COLORS = ["var(--o0)", "var(--o1)", "var(--o2)", "var(--o3)", "var(--o4)"];
const CN_NUM = ["零", "一", "二", "三", "四"];

// ------------------------------------------------------------------ utils
const esc = (v) => String(v ?? "").replace(/[&<>"']/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c]));
const L = (k) => S.labels[k] || k;
const isEmpty = (v) => v === null || v === undefined || v === "" || (Array.isArray(v) && !v.length) || (typeof v === "object" && !Array.isArray(v) && !Object.keys(v).length);
const isScalar = (v) => v === null || ["string", "number", "boolean"].includes(typeof v);
const fmtTime = (t) => new Date(t * 1000).toLocaleString("zh-CN", { month: "2-digit", day: "2-digit", hour: "2-digit", minute: "2-digit" });
const pct = (x) => `${Math.round((Number(x) || 0) * 100)}`;

async function api(path, opts = {}) {
  const r = await fetch(path, { cache: "no-store", ...opts });
  if (!r.ok) {
    let msg = `HTTP ${r.status}`; let j = null;
    try { j = await r.json(); msg = j.detail || msg; } catch { /* ignore */ }
    // 管理员的登录失效了（过期、改了密码、被“全部退出”）：提示重新登录
    if (r.status === 401 && j?.login && isAdmin()) { S.session = { ...S.session, role: "guest" }; openLogin("登录已失效，请重新登录。"); }
    const err = new Error(msg); err.status = r.status; err.data = j;
    throw err;
  }
  return r.json();
}

// ------------------------------------------------------------------ 访问权限：访客 / 管理员
const isAdmin = () => S.session?.role === "admin";
const canSource = () => isAdmin() || !!S.session?.can_view_source;

function loginForm(id) {
  const last = LS.get("loginUser", "");
  return `<form class="login-form" id="${id}" data-login-form="1" autocomplete="on" novalidate>
    <div class="field"><label for="${id}-u"><span>用户名</span></label><input type="text" id="${id}-u" name="username" autocomplete="username" value="${esc(last)}" required></div>
    <div class="field"><label for="${id}-p"><span>密码</span></label><input type="password" id="${id}-p" name="password" autocomplete="current-password" required></div>
    <div class="notice err login-err" role="alert"></div>
    <div class="dlg-actions">
      <button class="btn small" type="submit">登录</button>
      ${id === "login-dlg-form" ? `<button class="btn ghost small" type="button" data-login-cancel="1">取消</button>` : ""}
    </div>
  </form>`;
}

function focusLogin(form) {
  const u = form.querySelector("[name=username]"); const p = form.querySelector("[name=password]");
  (u.value ? p : u).focus();
}

function openLogin(msg = "") {
  const dlg = $("#login-dlg");
  if (!dlg.open) {
    $("#login-dlg-body").innerHTML = loginForm("login-dlg-form");
    dlg.showModal();
  }
  const form = $("#login-dlg-form");
  form.querySelector(".login-err").textContent = msg;
  focusLogin(form);
}

async function doLogin(form) {
  const err = form.querySelector(".login-err");
  const user = form.querySelector("[name=username]"); const pass = form.querySelector("[name=password]");
  if (!user.value.trim() || !pass.value) { err.textContent = "请输入用户名和密码。"; focusLogin(form); return; }
  const btn = form.querySelector("[type=submit]");
  btn.disabled = true; btn.textContent = "登录中…"; err.textContent = "";
  try {
    const r = await fetch("/api/login", { method: "POST", headers: { "content-type": "application/json" },
      body: JSON.stringify({ username: user.value.trim(), password: pass.value }) });
    const j = await r.json().catch(() => ({}));
    if (!r.ok) throw new Error(j.detail || `HTTP ${r.status}`);
    LS.set("loginUser", user.value.trim());
    location.reload(); // 角色变了：整页重新加载，所有视图按管理员权限重建
  } catch (e) {
    // 失败：保留用户名，只清空密码，方便直接重试
    err.textContent = e.message;
    pass.value = ""; pass.focus();
    btn.disabled = false; btn.textContent = "登录";
  }
}

async function doLogout() {
  try { await fetch("/api/logout", { method: "POST" }); } catch { /* ignore */ }
  location.reload();
}

function renderAccount() {
  const el = $("#acct");
  const s = S.session || {};
  if (s.role === "admin") {
    const setLink = `<a class="linkish" href="#settings" id="settings-link">⚙ 设置</a>`;
    el.innerHTML = s.via === "local"
      ? `<span class="who"><span class="role">管理员</span>本机访问</span>${setLink}
         <span class="hint">尚未配置管理员账号，只有本机（127.0.0.1 / SSH 隧道）拥有管理权限；从其他电脑访问只能浏览。配置方法见部署文档“访问权限”一节。</span>`
      : `<span class="who"><span class="role">管理员</span>${esc(s.user)}</span>${setLink}<button class="linkish" type="button" id="logout-btn">退出登录</button>`;
  } else {
    el.innerHTML = `<span class="who"><span class="role guest">访客</span>只读浏览</span>${s.admins_configured ? `<button class="linkish" type="button" id="login-btn">管理员登录</button>` : ""}`;
  }
}

function renderGuestIntro() {
  if (isAdmin() || $("#guest-intro")) return;
  $("#new-section").insertAdjacentHTML("afterend", `<div class="guest-intro admin-hide" id="guest-intro">
    你正在以<b>访客</b>身份浏览：可以检索、阅读资料库中已公开的剖析报告，并导出 Markdown / JSON / HTML / PDF / Word（导出不消耗任何模型额度）。
    上传文件、选择模型、开始剖析需要管理员登录。</div>`);
}

function renderPrivateLogin() {
  document.body.classList.add("guest", "private-locked");
  $("#main").innerHTML = `<section class="login-page">
    <div class="kicker">五阶反身阅读器</div>
    <h2>请先登录</h2>
    <p class="muted login-tip">本站目前不对访客开放（PUBLIC_ACCESS=0）。本站不开放注册，账号由服务器管理员设置。</p>
    ${loginForm("login-page-form")}
  </section>`;
  focusLogin($("#login-page-form"));
}

function mini(v, color) {
  const n = Math.max(0, Math.min(1, Number(v) || 0));
  return `<span class="mini" style="--w:${n * 100}%;${color ? `--c:${color}` : ""}"><i></i>${n.toFixed(2)}</span>`;
}
function orderTag(level) {
  const lv = Number(level);
  return `<b class="tag" style="background:${COLORS[lv] || "var(--ink-3)"}">${CN_NUM[lv] ?? lv}阶</b>`;
}

// ------------------------------------------------------------------ generic renderer
function renderScalar(k, v) {
  if (typeof v === "boolean") return v ? "是" : "否";
  if (typeof v === "number" && v >= 0 && v <= 1 && !Number.isInteger(v)) return mini(v);
  if (["target_order", "order"].includes(k) && Number.isInteger(v)) return orderTag(v);
  if (k === "severity") return `<span class="tag ${esc(v)}">${esc(v)}</span>`;
  if (k === "type" && (v === "增强" || v === "调节")) return `<span class="tag ${v === "增强" ? "R" : "B"}">${v === "增强" ? "R 增强" : "B 调节"}</span>`;
  return esc(v);
}

function renderCell(k, v) {
  if (Array.isArray(v)) {
    if (v.every(isScalar)) {
      if (k === "path") return v.map(esc).join(" → ");
      if (k === "orders") return v.map(orderTag).join(" ");
      return v.length ? `<ul>${v.map((x) => `<li>${renderScalar(k, x)}</li>`).join("")}</ul>` : `<span class="muted">—</span>`;
    }
    return renderValue(k, v);
  }
  if (v && typeof v === "object") return renderValue(k, v);
  return isEmpty(v) ? `<span class="muted">—</span>` : renderScalar(k, v);
}

function renderTable(arr) {
  const keys = [];
  arr.forEach((o) => Object.keys(o).forEach((k) => !keys.includes(k) && keys.push(k)));
  return `<div class="tbl-wrap"><table><thead><tr>${keys.map((k) => `<th>${esc(L(k))}</th>`).join("")}</tr></thead><tbody>${
    arr.map((o) => `<tr>${keys.map((k) => `<td>${renderCell(k, o[k])}</td>`).join("")}</tr>`).join("")
  }</tbody></table></div>`;
}

function renderCards(arr, titleKey) {
  return `<div class="cards">${arr.map((o) => {
    const tk = titleKey && o[titleKey] !== undefined ? titleKey : Object.keys(o)[0];
    const rows = Object.entries(o).filter(([k]) => k !== tk);
    return `<div class="card"><div class="ttl">${renderCell(tk, o[tk])}</div>${
      rows.map(([k, v]) => `<div class="row"><span>${esc(L(k))}</span>${renderCell(k, v)}</div>`).join("")
    }</div>`;
  }).join("")}</div>`;
}

function renderValue(k, v) {
  if (isEmpty(v)) return `<p class="muted">（无）</p>`;
  if (isScalar(v)) return typeof v === "string" ? `<p>${esc(v)}</p>` : `<p>${renderScalar(k, v)}</p>`;
  if (Array.isArray(v)) {
    if (v.every(isScalar)) return `<ul>${v.map((x) => `<li>${renderScalar(k, x)}</li>`).join("")}</ul>`;
    if (v.every((x) => x && typeof x === "object" && !Array.isArray(x))) {
      const keys = new Set(); let longText = 0; let nested = false;
      v.forEach((o) => Object.entries(o).forEach(([kk, vv]) => {
        keys.add(kk);
        if (typeof vv === "string" && vv.length > 90) longText++;
        if (vv && typeof vv === "object" && !(Array.isArray(vv) && vv.every(isScalar))) nested = true;
      }));
      if (!nested && keys.size <= 6 && longText < v.length * 1.5) return renderTable(v);
      return renderCards(v);
    }
    return v.map((x) => renderValue(k, x)).join("");
  }
  return `<dl class="kv">${Object.entries(v).map(([kk, vv]) => `<dt>${esc(L(kk))}</dt><dd>${isScalar(vv) ? renderCell(kk, vv) : renderValue(kk, vv)}</dd>`).join("")}</dl>`;
}

const section = (title, body) => `<section class="sec"><h4>${esc(title)}</h4>${body}</section>`;

function renderEvidence(ev) {
  if (isEmpty(ev)) return "";
  return section(L("evidence"), `<div class="quotes">${ev.map((e) => `<blockquote>“${esc(e.quote)}”<footer>${esc(e.location || "")}${e.supports ? ` · ${esc(e.supports)}` : ""}</footer></blockquote>`).join("")}</div>`);
}

// ------------------------------------------------------------------ mermaid
let mermaidMod = null;
function loadScript(src) {
  return new Promise((resolve, reject) => {
    const s = document.createElement("script");
    s.src = src; s.onload = resolve; s.onerror = () => reject(new Error(`无法加载 ${src}`));
    document.head.appendChild(s);
  });
}
async function runMermaid(root) {
  const nodes = $$(".mermaid", root);
  if (!nodes.length) return;
  try {
    if (!mermaidMod) {
      if (!window.mermaid) {
        try { await loadScript("/static/vendor/mermaid.min.js"); }
        catch { await loadScript("https://cdn.jsdelivr.net/npm/mermaid@11/dist/mermaid.min.js"); }
      }
      mermaidMod = window.mermaid;
      mermaidMod.initialize({ startOnLoad: false, theme: "base", securityLevel: "strict",
        themeVariables: { fontFamily: "Noto Sans SC, sans-serif", primaryColor: "#fbf8f1", primaryBorderColor: "#b9ad98", lineColor: "#6d6152", fontSize: "13px" } });
    }
    await mermaidMod.run({ nodes });
  } catch (e) {
    nodes.forEach((n) => { n.innerHTML = `<p class="muted">图表渲染失败（${esc(e.message || e)}）。</p>`; });
  }
}
const mm = (s) => String(s ?? "").replace(/["\n\r]/g, "'").replace(/[<>{}\[\]|]/g, " ").slice(0, 60);

function cldDiagram(links) {
  if (!links?.length) return "";
  const ids = new Map();
  const id = (n) => { if (!ids.has(n)) ids.set(n, `v${ids.size}`); return ids.get(n); };
  const lines = ["flowchart LR"];
  links.forEach((l) => {
    const pol = l.polarity === "-" ? "−" : "+";
    const d = l.delay === "long" ? " ⧗" : "";
    lines.push(`  ${id(l.from)}["${mm(l.from)}"] -->|"${pol}${d}"| ${id(l.to)}["${mm(l.to)}"]`);
  });
  return `<div class="diagram"><pre class="mermaid">${esc(lines.join("\n"))}</pre><div class="legend">+ 同向变化　− 反向变化　⧗ 长时滞</div></div>`;
}

function argumentDiagram(props, args) {
  if (!props?.length || !args?.length) return "";
  const known = new Map(props.map((p) => [String(p.id).trim(), p]));
  const pick = (s) => { const m = String(s).match(/[A-Za-z]+\d+/); return m && known.has(m[0]) ? m[0] : null; };
  const edges = [];
  args.forEach((a) => {
    const c = pick(a.conclusion);
    if (!c) return;
    (a.premises || []).forEach((p) => { const pid = pick(p); if (pid && pid !== c) edges.push([pid, c, a.inference || ""]); });
  });
  if (edges.length < 2) return "";
  const used = new Set(edges.flat().slice(0));
  const lines = ["flowchart BT"];
  known.forEach((p, k) => { if (used.has(k)) lines.push(`  ${k}["${k}: ${mm(p.statement)}"]`); });
  edges.forEach(([a, b, inf]) => lines.push(`  ${a} -->|"${mm(inf)}"| ${b}`));
  return `<div class="diagram"><pre class="mermaid">${esc(lines.join("\n"))}</pre><div class="legend">箭头：前提 → 结论（标注推理类型）</div></div>`;
}

// ------------------------------------------------------------------ order panes
function versionBar(level, slot) {
  const vs = slot.versions || [];
  if (vs.length < 2) return "";
  const sel = S.versionSel[level] ?? vs.length - 1;
  return `<div class="versions">版本：${vs.map((v, i) => `<button data-ver="${level}:${i}" class="${i === sel ? "on" : ""}">${
    level === 4 ? `第 ${v.round} 轮审计` : i === 0 ? "初版" : `第 ${v.round} 轮修订`}</button>`).join("")}</div>`;
}

// ------------------------------------------------------------------ 严格分阶：原文在场判定
const PRES = { 显性: { cls: "x", mark: "●" }, 隐性: { cls: "i", mark: "◐" }, 缺席: { cls: "a", mark: "○" } };
function presBadge(lv) {
  const p = PRES[lv];
  return p ? `<span class="pres pres-${p.cls}" title="原文在场判定：${esc(lv)}">${p.mark} ${esc(lv)}</span>` : "";
}
// 某阶的在场判定：本阶自己的判定 > 严格分阶跳过 > 零阶画像；旧记录没有时为 null
function presenceOf(job, level) {
  const slot = job.orders?.[String(level)];
  if (slot?.skipped) return "缺席";
  const lv = slot?.current?.presence?.level;
  if (lv) return lv;
  return level > 0 ? job.orders?.["0"]?.current?.order_profile?.[`o${level}`]?.presence || null : null;
}
function quoteList(quotes) {
  const qs = (quotes || []).filter(Boolean);
  return qs.length ? `<div class="pq">${qs.map((q) => `<q>${esc(q)}</q>`).join("")}</div>` : "";
}
function presenceBox(p) {
  if (!p?.level) return "";
  return `<div class="presbox pres-${PRES[p.level]?.cls || ""}"><div class="ph">原文在场判定 ${presBadge(p.level)}</div>${
    p.basis ? `<p>${esc(p.basis)}</p>` : ""}${quoteList(p.quotes)}</div>`;
}
function absentCard(slot) {
  const sk = slot.skipped || {};
  return `<div class="absent-card"><div class="ab-h">○ 本阶：原文缺席</div>
    <p>严格分阶：零阶判定原文没有本阶的内容，因此<b>没有调用模型、没有生成本阶分析</b>——不为了五阶齐全而强行补写或附会。</p>
    ${sk.reason ? `<p><b>判定依据：</b>${esc(sk.reason)}</p>` : ""}${quoteList(sk.quotes)}
    <p class="muted">若第四阶的反身审计在原文中找到了本阶可定位的依据，会推翻该判定并补做本阶（届时此处显示补做结果）。</p></div>`;
}

function banner(order, score, scoreLabel, presence) {
  const c = COLORS[order.level];
  return `<div class="order-banner" style="--c:${c}">
    <div class="big">${order.level}</div>
    <div><h3>${esc(order.title)}</h3>
      <div class="iv">固定 <b>${esc(order.invariant)}</b>　·　开放 <b>${esc(order.variable)}</b></div>
      <div class="q">${esc(order.question)}</div></div>
    <div class="meter">${presence === "缺席" ? `<div class="v">缺席</div><small>原文在本阶缺席</small>`
      : score === undefined ? (presence ? presBadge(presence) : "") : `<div class="v">${pct(score)}%</div><small>${esc(scoreLabel)}</small>${presence ? presBadge(presence) : ""}`}</div>
  </div>`;
}

function revisionNote(out, version) {
  const parts = [];
  if (version?.directives?.length) parts.push(`<div><b>接收到的指令：</b>${version.directives.map((d) => esc(d.directive)).join("；")}</div>`);
  if (version?.upstream_changed?.length) parts.push(`<div><b>上游已修订：</b>${version.upstream_changed.map((x) => `第${x}阶`).join("、")}</div>`);
  if (out.revision_notes) parts.push(`<div><b>修订说明：</b>${esc(out.revision_notes)}</div>`);
  return parts.length ? `<div class="revnote">${parts.join("")}</div>` : "";
}

const SPECIAL = {
  causal_links: (v) => section("因果回路图", cldDiagram(v)) + section(L("causal_links"), renderTable(v)),
  feedback_loops: (v) => section(L("feedback_loops"), renderCards(v, "id")),
  adler_critiques: (v) => section(L("adler_critiques"), `<div class="critique">${
    ["uninformed", "misinformed", "illogical", "incomplete"].map((k) => `<div class="card"><h6>${L(k)}</h6>${renderValue(k, v[k])}</div>`).join("")}</div>`),
  revision_directives: (v) => section(L("revision_directives"), isEmpty(v) ? `<p class="muted">无修订指令——本轮审计认为前三阶已足够。</p>` :
    v.map((d) => `<div class="dir">${orderTag(d.target_order)}<span class="tag ${esc(d.severity)}">${esc(d.severity)}</span><span>${esc(d.directive)}</span><span class="why">${esc(d.reason)}</span></div>`).join("")),
  converged: (v) => section(L("converged"), `<p>${v ? "✓ 已收敛" : "✗ 未收敛，需继续迭代"}</p>`),
  genres: (v) => section(L("genres"), `<div class="chips">${v.map((g) => `<span class="chip w">${esc(g.genre)} ${pct(g.weight)}%</span>`).join("")}</div>`),
  key_terms: (v) => section(L("key_terms"), `<div class="chips">${v.map((t) => `<span class="chip">${esc(t)}</span>`).join("")}</div>`),
  dominant_orders: (v) => section(L("dominant_orders"), `<p>${(v || []).map(orderTag).join(" ")}</p>`),
  order_profile: (v) => section("五阶在场画像", `<div class="matrix">${[1, 2, 3, 4].map((i) => {
    const o = v?.[`o${i}`] || {};
    return `<div class="mrow ${o.presence === "缺席" ? "absent" : ""}" style="--c:${COLORS[i]}"><span class="o">${CN_NUM[i]}阶 · ${esc(S.orders[i]?.name || "")}${o.presence ? `<br>${presBadge(o.presence)}` : ""}</span>${mini(o.score, COLORS[i])}<span>${esc(o.rationale || "")}${quoteList(o.quotes)}</span></div>`;
  }).join("")}</div>`),
  analyst_extensions: (v) => isEmpty(v) ? "" : `<section class="sec ext"><h4>${esc(L("analyst_extensions"))}</h4><p class="muted ext-note">以下是分析者超出原文的重建、补位或建议，不代表原文内容。</p>${renderValue("analyst_extensions", v)}</section>`,
};

const SKIP = new Set(["summary", "text_engagement", "evidence", "revision_notes", "_warnings", "propositions", "arguments",
  "classification_confidence", "thesis", "central_question", "title", "presence", "order_structure",
  "author", "medium", "adler_kind", "subject_domain"]); // 后四项在零阶“定位”中已展示

// opt.idx：指定版本（导出历史版本用）；opt.exp：导出模式（不含版本切换按钮）
function renderOrderPane(job, level, opt = {}) {
  const order = S.orders[level];
  const slot = job.orders?.[String(level)];
  if (!slot) return `<div class="pane"><p class="muted">本阶尚未完成。</p></div>`;
  if (slot.skipped && opt.idx === undefined) {
    return `<div class="pane">${banner(order, undefined, "", "缺席")}${absentCard(slot)}</div>`;
  }
  const vs = slot.versions || [];
  const idx = opt.idx ?? (opt.exp ? vs.length - 1 : S.versionSel[level] ?? vs.length - 1);
  const version = vs[idx] || { output: slot.current };
  const out = version.output || {};
  const vbar = opt.exp ? "" : versionBar(level, slot);
  let html = "";
  if (level === 0) {
    html += banner(order, out.classification_confidence, "分类置信度");
    html += vbar + revisionNote(out, version);
    html += `<p class="lede">${esc(out.thesis || "")}</p>`;
    if (out.order_structure) html += `<p class="structure"><b>阶次结构判定：</b>${esc(out.order_structure)}</p>`;
    html += section(L("central_question"), `<p>${esc(out.central_question || "")}</p>`);
    html += section("定位", renderValue("", { title: out.title, author: out.author, medium: out.medium, adler_kind: out.adler_kind, subject_domain: out.subject_domain }));
  } else {
    html += banner(order, out.text_engagement?.score, "文本在本阶的运作强度", out.presence?.level);
    html += vbar + revisionNote(out, version);
    if (slot.overturned && idx === vs.length - 1) html += `<div class="revnote"><b>⟲ 推翻缺席判定：</b>本阶曾被判为原文缺席，第 ${esc(slot.overturned.round)} 轮反身审计复核后要求补做（${esc((slot.overturned.directives || []).map((d) => d.directive).join("；"))}）。</div>`;
    html += presenceBox(out.presence);
    html += `<p class="lede">${esc(out.summary || "")}</p>`;
    if (out.text_engagement?.note) html += `<p class="muted" style="font-size:13.5px">强度判断：${esc(out.text_engagement.note)}</p>`;
  }
  if (level === 1) {
    const diag = argumentDiagram(out.propositions, out.arguments);
    if (diag) html += section("论证图", diag);
    if (!isEmpty(out.propositions)) html += section(L("propositions"), renderTable(out.propositions));
    if (!isEmpty(out.arguments)) html += section(L("arguments"), renderCards(out.arguments, "id"));
  }
  const tail = ["gaps", "analyst_extensions"];
  Object.entries(out).forEach(([k, v]) => {
    if (SKIP.has(k) || tail.includes(k)) return;
    html += SPECIAL[k] ? SPECIAL[k](v) : section(L(k), renderValue(k, v));
  });
  tail.forEach((k) => { if (!isEmpty(out[k])) html += SPECIAL[k] ? SPECIAL[k](out[k]) : section(L(k), renderValue(k, out[k])); });
  html += renderEvidence(out.evidence);
  (out._warnings || []).forEach((w) => { html += `<div class="notice err">${esc(w)}</div>`; });
  return `<div class="pane">${html}</div>`;
}

function renderSynthesis(job) {
  const s = job.synthesis;
  if (!s) {
    const done = Object.keys(job.orders || {}).length;
    return `<div class="pane"><p class="muted">${job.status === "error" ? "分析中断，综合未生成。可查看已完成的阶次。" : `综合将在全部阶次与反身迭代完成后生成（已完成 ${done}/5 阶）。`}</p></div>`;
  }
  const verdict = s.order_structure_verdict || job.orders?.["0"]?.current?.order_structure;
  let html = verdict ? `<p class="structure"><b>阶次结构判定：</b>${esc(verdict)}</p>` : "";
  html += `<p class="lede">${esc(s.executive_summary)}</p>`;
  if (!isEmpty(s.order_matrix)) {
    html += section(L("order_matrix"), `<div class="matrix">${s.order_matrix.map((r) => {
      const pr = r.order > 0 ? (presenceOf(job, r.order) || r.presence) : "";
      return `<div class="mrow ${pr === "缺席" ? "absent" : ""}" style="--c:${COLORS[r.order]}">
      <span class="o">${CN_NUM[r.order]}阶 · ${esc(S.orders[r.order]?.name || "")}${pr ? `<br>${presBadge(pr)}` : ""}</span>${mini(r.text_strength, COLORS[r.order])}<span>${esc(r.key_finding)}</span></div>`;
    }).join("")}</div>`);
  }
  if (!isEmpty(s.cross_order_insights)) {
    html += section(L("cross_order_insights"), `<div class="cards">${s.cross_order_insights.map((c) => `<div class="card"><div class="ttl">${(c.orders || []).map(orderTag).join(" ")}</div>${esc(c.insight)}</div>`).join("")}</div>`);
  }
  if (!isEmpty(s.tensions)) html += section(L("tensions"), renderValue("tensions", s.tensions));
  if (s.evolution_story) html += section(L("evolution_story"), `<p>${esc(s.evolution_story)}</p>`);
  if (!isEmpty(s.reading_questions)) {
    html += section(L("reading_questions"), s.reading_questions.map((q) => `<div class="dir" style="grid-template-columns:auto 1fr">${orderTag(q.order)}<span>${esc(q.question)}</span></div>`).join(""));
  }
  if (!isEmpty(s.next_actions)) html += section(L("next_actions"), renderValue("next_actions", s.next_actions));
  return `<div class="pane">${html}</div>`;
}

function renderRounds(job) {
  const r4 = job.orders?.["4"]?.versions || [];
  let html = `<div class="timeline">`;
  html += `<div class="tl" style="--c:var(--o1)"><h5>初始分析</h5><div class="meta">零阶 → 一阶 → 二阶 → 三阶 依次完成，每阶以前序各阶为输入。</div></div>`;
  (job.rounds || []).forEach((r) => {
    const audit = r4.find((v) => v.round === r.round)?.output || {};
    html += `<div class="tl" style="--c:var(--o4)"><h5>第 ${r.round} 轮反身审计 ${r.converged ? "· 已收敛" : ""}</h5>
      <div class="meta">${esc(audit.summary || "")}</div>
      ${r.directives?.length ? r.directives.map((d) => `<div class="dir">${orderTag(d.target_order)}<span class="tag ${esc(d.severity)}">${esc(d.severity)}</span><span>${esc(d.directive)}</span><span class="why">${esc(d.reason)}</span></div>`).join("") : `<p class="muted">无修订指令。</p>`}
    </div>`;
    if (r.revised_orders?.length) {
      html += `<div class="tl" style="--c:var(--o2)"><h5>回写修订</h5><div class="meta">从第 ${r.revised_orders[0]} 阶起向上重跑：${r.revised_orders.map(orderTag).join(" ")}。各阶的修订说明见对应标签页的“第 ${r.round} 轮修订”版本。</div></div>`;
    }
    if (r.stop_reason) html += `<div class="tl" style="--c:var(--ink)"><h5>终止</h5><div class="meta">${esc(r.stop_reason)}</div></div>`;
  });
  if (!job.rounds?.length) html += `<p class="muted">尚未进入反身迭代。</p>`;
  html += `</div>`;
  return `<div class="pane">${section("反身迭代：分析如何修订自身", html)}</div>`;
}

async function renderSource(job) {
  if (!canSource()) {
    return `<div class="pane">${section(`原文（${(job.document?.char_count || 0).toLocaleString()} 字符）`, `<p class="muted">原文全文不对访客公开。报告中引用的原文片段（证据、在场依据）仍可在各阶标签页中查看。</p>`)}</div>`;
  }
  let text = job.document?.excerpt || "";
  try { const r = await fetch(`/api/jobs/${job.id}/text`); if (r.ok) text = await r.text(); } catch { /* ignore */ }
  return `<div class="pane">${section(`原文（${(job.document?.char_count || text.length).toLocaleString()} 字符）`, `<div class="source-text">${esc(text)}</div>`)}</div>`;
}

// ------------------------------------------------------------------ 论文级五阶反身深度改写渲染
function rewriteVersionsOf(rw) {
  if (!rw || typeof rw !== "object") return [];
  const hist = Array.isArray(rw.versions) ? rw.versions.filter((v) => v && v.result && typeof v.result === "object") : [];
  const list = hist.map((v, i) => ({
    ...v,
    version: Number(v.version) || (i + 1),
    latest: false,
  }));
  if (rw.result && typeof rw.result === "object" && Object.keys(rw.result).length) {
    // 若新版本正在排队/运行，已有最新完成版的元数据位于 _prev_meta 中，避免被新模型名覆盖显示
    const curMeta = (["queued", "running"].includes(rw.status) && rw._prev_meta && typeof rw._prev_meta === "object")
      ? rw._prev_meta : rw;
    const lastVer = list.length ? Math.max(...list.map((x) => x.version || 0)) : 0;
    const rawCurVer = Number(curMeta.version) || 0;
    const curVer = rawCurVer > lastVer ? rawCurVer : (lastVer + 1);
    list.push({
      version: curVer,
      finished_at: curMeta.finished_at || rw.finished_at || rw.updated_at,
      provider: curMeta.provider ?? rw.provider,
      model: curMeta.model ?? rw.model,
      language: curMeta.language || rw.language || "",
      focus: curMeta.focus ?? "",
      source_models: curMeta.source_models || rw.source_models || [],
      usage: curMeta.usage || {},
      fidelity: curMeta.fidelity || rw.fidelity || null,
      result: rw.result,
      latest: true,
    });
  } else if (list.length) {
    list[list.length - 1].latest = true;
  }
  return list;
}

function formatRwFidelityChip(fid) {
  if (!fid || typeof fid !== "object" || !fid.context_label) return "";
  const parts = [fid.context_label];
  if (fid.est_tokens) parts.push(`~${tok(fid.est_tokens)} tok`);
  if (fid.volumes_count > 1) parts.push(`${fid.volumes_count} 卷`);
  if (fid.verified_spans) parts.push(`回查原文 ${fid.verified_spans} 段`);
  const tip = [
    fid.context_label,
    fid.est_tokens ? `估算约 ${Number(fid.est_tokens).toLocaleString()} tokens${fid.lang_hint ? `（${fid.lang_hint}）` : ""}` : "",
    fid.volumes_count > 1 ? `自然分卷 ${fid.volumes_count} 卷` : "",
    fid.verified_spans ? `阶段二逐章回查 100% 原始核验正文 ${fid.verified_spans} 段` : "",
    fid.reused_volume_dossiers ? `复用前置剖析分卷档案 ${fid.reused_volume_dossiers} 卷` : "",
  ].filter(Boolean).join(" ｜ ");
  const cls = fid.lossless ? "chip ok" : (fid.quasi_lossless ? "chip w" : "chip");
  return `<span class="${cls}" title="${esc(tip)}">${esc(parts.join(" · "))}</span>`;
}

function renderRewriteParas(text) {
  const raw = String(text || "").trim();
  if (!raw) return "";
  return raw.split(/\n{2,}/).map((p) => p.trim()).filter(Boolean).map((p) => {
    const safe = esc(p)
      .replace(/\*\*([^*]+)\*\*/g, "<strong>$1</strong>")
      .replace(/\n/g, "<br>");
    return `<p>${safe}</p>`;
  }).join("");
}

function empBadge(status) {
  const s = String(status || "").trim();
  if (s === "原文已有证据支撑") return `<span class="rw-emp emp-src">● ${esc(s)}</span>`;
  if (s === "基于原文的理论推演") return `<span class="rw-emp emp-inf">◐ ${esc(s)}</span>`;
  if (s === "待实证检验命题") return `<span class="rw-emp emp-hyp">○ ${esc(s)}</span>`;
  return s ? `<span class="rw-emp">${esc(s)}</span>` : "";
}

function renderRewriteBlock(rw, opt = {}) {
  const mode = opt.mode || "job";
  const prefix = mode === "compare" ? "cmp-rw" : "rw";
  const exp = !!opt.exp;
  const includeAppendix = opt.includeAppendix !== false;
  const standalone = !!opt.standalone;
  const live = ["queued", "running"].includes(rw?.status);
  const isErr = rw?.status === "error";
  const canManage = !!opt.canManage && !exp;
  const elig = opt.elig || null;
  const all = rewriteVersionsOf(rw);
  const nextVerNum = all.length ? (Math.max(...all.map((v) => v.version || 0)) + 1) : 1;

  let statusHtml = "";
  if (!exp && live) {
    const modelStr = rw.provider || rw.model ? `${providerLabel(rw.provider)} · ${modelLabel(rw.model, isCliId(rw.provider))}` : "";
    const verCue = all.length ? `（正在生成新版本 v${nextVerNum}，下方保留已有 v${all[0].version}${all.length > 1 ? `–v${all[all.length - 1].version}` : ""}）` : "";
    statusHtml = `<div class="rw-prog">
      <div class="top">
        <span>⏳ ${esc(rw.stage || "正在执行三阶段全量上下文深度改写…")}${esc(verCue)}</span>
        <span class="rw-prog-r">${modelStr ? `<span class="chip">${esc(modelStr)}</span>` : ""}${canManage ? `<button class="btn ghost small" id="${prefix}-cancel-btn" type="button">停止改写</button>` : ""}</span>
      </div>
      <div class="pbar live"><i style="width:100%"></i></div>
      <div class="muted" style="font-size:12px;margin-top:8px">三阶段全量精写引擎：阶段 1 通读全文（超窗自动构建全篇编号分卷地图）与全部审计批判规划全覆盖蓝图 → 阶段 2 逐章独立满额深写（超窗实时回查每章 100% 原文）→ 阶段 3 核验幕后审计台账与四阶自审。长篇论著通常需要 3–10 分钟，上方实时汇报每章进度，完成后保留为独立版本。</div>
    </div>`;
  } else if (!exp && isErr) {
    const rawDetail = rw.error_detail && isAdmin()
      ? `<details class="err-detail"><summary>查看原始诊断输出</summary><pre>${esc(rw.error_detail)}</pre></details>` : "";
    statusHtml = `<div class="rw-prog err">
      <div class="top">
        <span>⚠ ${esc(rw.stage || "深度改写中断")}</span>
        <span>${rw.error_kind ? `${hsChip({ status: rw.error_kind })} ` : ""}${esc(rw.error || "")}</span>
      </div>
      ${canManage ? `<div style="margin-top:10px;display:flex;gap:8px;flex-wrap:wrap">${elig?.eligible ? `<button class="btn small" id="${prefix}-regen-btn" type="button">↻ ${all.length ? `重新生成新版本 v${nextVerNum}…` : "重新发起深度改写"}</button>` : ""}${!all.length ? `<button class="btn ghost small danger" id="${prefix}-del-all-btn" type="button">清除失败状态</button>` : ""}</div>` : ""}
      ${rawDetail}
    </div>`;
  }

  if (!all.length) {
    if (statusHtml) return statusHtml;
    if (mode === "job" && canManage && elig?.eligible) {
      return `<div class="rw-empty">
        <div class="kicker">五阶内核独立深度改写 · 三阶段全量精写引擎</div>
        <h3>全量覆盖原文广度，逐章纵深重铸高势能新作</h3>
        <p>默认在当前剖析模型（<b>${esc(cmpName(S.job))}</b>）下执行（也可自由选择其他就绪执笔模型）。先全量通读原文与全部审计批判建立零遗漏篇章蓝图，再逐章独立满额精写，绝不缩水为局部摘录或五阶八股答辩腔。后续可随时换模型生成多版本保留，不会覆盖旧版。</p>
        <ul class="rw-rules">
          <li><b>全量上下文、逐章满额精写：</b>清点原文从头至尾的全部核心论域与思想脉络，逐章独立展开，兼顾全篇广度与纵深。</li>
          <li><b>体裁本位、五阶内核化骨无形：</b>以全部审计批评为隐形硬约束，按思想张力自由成章，正文直接立言无答辩腔。</li>
          <li><b>零伪造 + 幕后透明：</b>绝不编造原文之外的事实/数据/引文；审计兑现、推演边界与四阶自审清晰附于文后手记。</li>
        </ul>
        <div style="margin-top:14px"><button class="btn rw-accent" id="rw-regen-btn" type="button">✦ 启动独立深度改写</button></div>
      </div>`;
    }
    return `<p class="muted">尚未生成深度改写稿。</p>`;
  }

  const idx = opt.verIdx == null ? all.length - 1 : Math.max(0, Math.min(all.length - 1, opt.verIdx));
  const cur = all[idx];
  const res = cur.result || {};
  const prov = cur.provider || rw.provider;
  const mod = cur.model || rw.model;
  const secsAll = (res.sections || []).filter((x) => x && typeof x === "object");
  const bodyChars = secsAll.reduce((sum, s) => sum + String(s.content || "").length, 0);

  const vbar = !exp ? `<div class="versions rw-versions">
    <span>${all.length > 1 ? `改写版本（共 ${all.length} 版 · 切换可分别阅读、导出或删除）：` : "改写版本（共 1 版）："}</span>
    ${all.map((v, i) => {
      const vp = v.provider || rw.provider;
      const vm = modelLabel(v.model || rw.model, isCliId(vp));
      const tip = `v${v.version}${v.latest ? "（最新）" : ""} · ${providerLabel(vp)} · ${vm}${v.finished_at ? ` · ${fmtFull(v.finished_at)}` : ""}${v.focus ? ` · 侧重：${v.focus}` : ""}`;
      return `<button type="button" class="${i === idx ? "on" : ""}" data-rw-ver="${mode}:${i}" title="${esc(tip)}">v${v.version}${v.latest ? "（最新）" : ""} · ${esc(vm)}${v.finished_at ? ` · ${fmtTime(v.finished_at)}` : ""}</button>`;
    }).join("")}
    ${all.length === 1 && canManage && elig?.eligible ? `<span class="rw-ver-hint">点“重新改写”可换模型生成 v${nextVerNum}，不覆盖当前版本</span>` : ""}
  </div>` : "";

  const metaChips = [];
  metaChips.push(`<span class="chip rw-ver-chip">v${cur.version}${cur.latest ? " · 最新" : " · 历史版本"}${all.length > 1 ? ` / 共 ${all.length} 版` : ""}</span>`);
  if (prov || mod) metaChips.push(`<span class="chip">执笔：${esc(providerLabel(prov))} · ${esc(modelLabel(mod, isCliId(prov)))}</span>`);
  if (secsAll.length && bodyChars > 0) metaChips.push(`<span class="chip">正文 ${secsAll.length} 章 · 约 ${bodyChars.toLocaleString()} 字</span>`);
  const rwFidChip = formatRwFidelityChip(cur.fidelity);
  if (rwFidChip) metaChips.push(rwFidChip);
  if (cur.source_models?.length) {
    const names = cur.source_models.map((m, i) => `${LETTERS[i] || ""} ${modelLabel(m.model, isCliId(m.provider))}`).join(" / ");
    metaChips.push(`<span class="chip w" title="${esc(names)}">综合 ${cur.source_models.length} 个对比模型：${esc(names)}</span>`);
  }
  if (cur.finished_at) metaChips.push(`<span class="chip">完成于 ${esc(fmtFull(cur.finished_at))}</span>`);
  const u = cur.usage || {};
  if (u.input_tokens || u.output_tokens) {
    metaChips.push(`<span class="chip">入 ${tok(u.input_tokens)} / 出 ${tok(u.output_tokens)} 令牌</span>`);
  }
  if (cur.focus) metaChips.push(`<span class="chip tagc">侧重：${esc(cur.focus)}</span>`);

  const verQuery = (base) => (base ? `${base}${base.includes("?") ? "&" : "?"}version=${cur.version}` : "");
  const mdHref = verQuery(opt.mdBase || opt.mdUrl || "");
  const jsonHref = verQuery(opt.jsonBase || "");

  const delBtns = canManage && !live
    ? (all.length > 1
      ? `<button class="btn ghost small danger" id="${prefix}-del-ver-btn" data-ver="${cur.version}" type="button" title="仅删除当前正在查看的改写版本 v${cur.version}，保留其余 ${all.length - 1} 个版本">删除此版本 (v${cur.version})</button><button class="btn ghost small danger" id="${prefix}-del-all-btn" type="button" title="彻底清空全部 ${all.length} 个深度改写版本">清空全部版本</button>`
      : `<button class="btn ghost small danger" id="${prefix}-del-btn" type="button" title="删除当前深度改写稿">删除改写</button>`)
    : "";

  const actBar = exp ? "" : `<div class="rw-bar">
    <button class="btn ghost small" id="${prefix}-copy-btn" type="button" title="复制当前版本（v${cur.version}）的改写正文到剪贴板">复制改写正文</button>
    ${mdHref ? `<a class="btn ghost small" href="${mdHref}" id="${prefix}-dl-md" title="导出当前版本（v${cur.version}）深度改写 Markdown（纯程序导出，不耗额度）">导出 Markdown</a>` : ""}
    ${jsonHref ? `<a class="btn ghost small" href="${jsonHref}" id="${prefix}-dl-json" title="导出当前版本（v${cur.version}）深度改写结构化 JSON（纯程序导出，不耗额度）">导出 JSON</a>` : ""}
    <button class="btn ghost small" id="${prefix}-exp-html" type="button" title="导出当前版本（v${cur.version}）单文件离线精排 HTML（纯程序导出，不耗额度）">导出 HTML</button>
    <button class="btn ghost small" id="${prefix}-exp-pdf" type="button" title="导出当前版本（v${cur.version}）A4 精排 PDF（纯程序排版，不耗额度）">导出 PDF</button>
    <button class="btn ghost small" id="${prefix}-exp-docx" type="button" title="导出当前版本（v${cur.version}）A4 精排 Word (.docx)（纯程序排版，不耗额度）">导出 Word</button>
    ${canManage && elig?.eligible && !live ? `<button class="btn ghost small" id="${prefix}-regen-btn" type="button" title="保留已有 v${all[0].version}${all.length > 1 ? `–v${all[all.length - 1].version}` : ""}，可换执笔模型或调整侧重生成新版本 v${nextVerNum}">↻ 重新改写（生成 v${nextVerNum}）…</button>` : ""}
    ${delBtns}
  </div>`;

  const titleTag = standalone ? "h1" : "h2";
  const rwDisplayTitle = res.rewritten_title || opt.origTitle || "深度改写稿";
  if (standalone && opt.origTitle && opt.origTitle.trim() !== rwDisplayTitle.trim()) {
    metaChips.push(`<span class="chip">原文：《${esc(opt.origTitle.trim())}》</span>`);
  }
  const hero = `<div class="rw-hero">
    <div class="kicker">${mode === "compare" ? "跨模型辩证深度改写 · 独立重铸" : "五阶内核深度改写 · 独立重铸"}</div>
    <${titleTag} class="rw-title">${esc(rwDisplayTitle)}</${titleTag}>
    ${res.rewritten_subtitle ? `<p class="rw-sub">${esc(res.rewritten_subtitle)}</p>` : ""}
    <div class="chips">${metaChips.join("")}</div>
    ${actBar}
  </div>`;

  const secWrap = (id, title, body) => (standalone
    ? `<section class="x-sec" id="${id}" style="--c:var(--accent)"><h2 class="x-h">${esc(title)}</h2>${body}</section>`
    : section(title, body));

  // 1. 独立新作主体（直入导语/摘要与完整改写正文，不被前置附表挡路）
  const abstractHtml = res.abstract
    ? `<div class="rw-abstract"${standalone ? ' id="x-rw-abstract"' : ""}><b>导语 / 摘要</b>${renderRewriteParas(res.abstract)}</div>` : "";

  const secs = (res.sections || []).filter((x) => x && typeof x === "object");
  const manuscriptHtml = secs.length
    ? secWrap("x-rw-body", "改写正文", `<article class="rw-manuscript">${secs.map((s) => `<section class="rw-chapter">
        <div class="rw-ch-head"><h5>${esc(s.heading || "未命名章节")}</h5>${s.role ? `<span class="rw-role">${esc(s.role)}</span>` : ""}</div>
        <div class="rw-body">${renderRewriteParas(s.content)}</div>
      </section>`).join("")}</article>`)
    : "";

  // 2. 幕后创作手记与审计硬约束兑现（附于正文之后；导出纯净稿时可一键隐藏）
  const thesisHtml = includeAppendix && res.transcendence_thesis
    ? `<div class="rw-thesis"${standalone ? ' id="x-rw-thesis"' : ""}><div class="rw-k">创作手记 · 核心认知跃迁</div><p>${esc(res.transcendence_thesis)}</p></div>` : "";

  // 观念结构
  const arch = res.conceptual_architecture || {};
  let archHtml = "";
  if (includeAppendix && arch && typeof arch === "object" && Object.keys(arch).length) {
    const parts = [];
    if (arch.reframed_question) parts.push(`<p class="structure"><b>重框后的核心问题：</b>${esc(arch.reframed_question)}</p>`);
    const shifts = (arch.core_invariants_shifted || []).filter((x) => x && typeof x === "object");
    if (shifts.length) {
      parts.push(`<h5>不变量上移对照</h5><div class="tbl-wrap"><table><thead><tr><th>维度</th><th>原文框架与局限</th><th>升维新框架</th><th>认知增量</th></tr></thead><tbody>${
        shifts.map((x) => `<tr><td><b>${esc(x.dimension)}</b></td><td>${esc(x.original_frame)}</td><td>${esc(x.transcended_frame)}</td><td>${esc(x.cognitive_gain)}</td></tr>`).join("")
      }</tbody></table></div>`);
    }
    const concepts = (arch.reconstructed_concepts || []).filter((x) => x && typeof x === "object");
    if (concepts.length) {
      parts.push(`<h5>重构概念体系</h5><div class="tbl-wrap"><table><thead><tr><th>核心概念</th><th>原文用法与局限</th><th>重构定义与边界</th></tr></thead><tbody>${
        concepts.map((x) => `<tr><td><b>${esc(x.term)}</b></td><td>${esc(x.original_use)}</td><td>${esc(x.reconstructed_definition)}</td></tr>`).join("")
      }</tbody></table></div>`);
    }
    if (arch.generative_and_learning_backbone) {
      parts.push(`<div class="card" style="margin-top:12px"><div class="ttl">内嵌动态反馈与可修正护栏</div><p style="margin:0">${esc(arch.generative_and_learning_backbone)}</p></div>`);
    }
    if (parts.length) archHtml = secWrap("x-rw-arch", "观念结构与升维骨架", parts.join(""));
  }

  // 多模型共识与分歧辩证整合
  const reconc = includeAppendix ? (res.multi_model_reconciliation || []).filter((x) => x && typeof x === "object") : [];
  const reconcHtml = reconc.length
    ? secWrap("x-rw-reconc", "多模型共识与分歧的辩证整合", `<div class="tbl-wrap"><table><thead><tr><th>议题</th><th>类型</th><th>各模型立场</th><th>辩证裁决与升维化解</th></tr></thead><tbody>${
      reconc.map((x) => `<tr><td><b>${esc(x.topic)}</b></td><td><span class="rw-kind ${x.kind === "跨模型分歧" ? "div" : "con"}">${esc(x.kind)}</span></td><td>${esc(x.models_positions)}</td><td>${esc(x.resolution)}</td></tr>`).join("")
    }</tbody></table></div>`)
    : "";

  // 审计约束兑现映射
  const trans = includeAppendix ? (res.audit_transformations || []).filter((x) => x && typeof x === "object") : [];
  const transHtml = trans.length
    ? secWrap("x-rw-trans", "审计约束兑现映射", `<div class="tbl-wrap"><table><thead><tr><th>来源阶次/视角</th><th>审计发现</th><th>改写重构处理</th><th>落脚章节</th></tr></thead><tbody>${
      trans.map((x) => `<tr><td style="white-space:nowrap"><b>${esc(x.source_order)}</b></td><td>${esc(x.audit_finding)}</td><td>${esc(x.rewrite_action)}</td><td>${esc(x.where_in_rewrite)}</td></tr>`).join("")
    }</tbody></table></div>`)
    : "";

  // 可检验性与推演边界
  const fals = includeAppendix ? (res.falsifiability_and_open_frontiers || []).filter((x) => x && typeof x === "object") : [];
  const falsHtml = fals.length
    ? secWrap("x-rw-fals", "可检验性与推演边界", `<div class="tbl-wrap"><table><thead><tr><th>关键命题 / 推论</th><th>证据状态</th><th>证伪 / 修订条件</th></tr></thead><tbody>${
      fals.map((x) => `<tr><td>${esc(x.proposition)}</td><td style="white-space:nowrap">${empBadge(x.empirical_status)}</td><td>${esc(x.falsifier)}</td></tr>`).join("")
    }</tbody></table></div>`)
    : "";

  // 四阶反身审视
  const sc = includeAppendix ? (res.reflexive_self_critique || {}) : {};
  let selfHtml = "";
  if (includeAppendix && sc && typeof sc === "object" && Object.keys(sc).length) {
    const obs = sc.observer_position ? `<div class="revnote" style="margin-top:0;margin-bottom:12px"><b>改写者观察位置与边界：</b>${esc(sc.observer_position)}</div>` : "";
    const tri = [
      ["本次改写新引入的预设", sc.new_presuppositions],
      ["本框架可能遮蔽的新盲区", sc.new_blindspots],
      ["交还公共/学术讨论的开放张力", sc.unresolved_tensions],
    ].filter(([, arr]) => Array.isArray(arr) && arr.length);
    const cardsHtml = tri.length ? `<div class="rw-self">${tri.map(([lbl, arr]) => `<div class="card"><h6>${esc(lbl)}</h6><ul>${arr.map((it) => `<li>${esc(it)}</li>`).join("")}</ul></div>`).join("")}</div>` : "";
    if (obs || cardsHtml) selfHtml = secWrap("x-rw-self", "对本改写稿的四阶反身审视", obs + cardsHtml);
  }

  const checkHtml = includeAppendix && res.epistemic_constraints_check
    ? `<div class="rw-check"><b>认识论约束自检：</b>${esc(res.epistemic_constraints_check)}</div>` : "";

  const notesBlock = `${thesisHtml}${archHtml}${reconcHtml}${transHtml}${falsHtml}${selfHtml}${checkHtml}`;
  const notesWrap = notesBlock
    ? `<div class="rw-notes-divider"><span>幕后创作手记与审计硬约束兑现</span></div>${notesBlock}` : "";

  return `${statusHtml}${vbar}${hero}${opt.tocHtml || ""}${abstractHtml}${manuscriptHtml}${notesWrap}`;
}

async function copyRewriteText(rw, verIdx) {
  const all = rewriteVersionsOf(rw);
  if (!all.length) return;
  const idx = verIdx == null ? all.length - 1 : Math.max(0, Math.min(all.length - 1, verIdx));
  const res = all[idx].result || {};
  const lines = [];
  if (res.rewritten_title) lines.push(`# ${res.rewritten_title}`);
  if (res.rewritten_subtitle) lines.push(res.rewritten_subtitle);
  if (res.abstract) lines.push("", "## 导语 / 摘要", "", res.abstract);
  (res.sections || []).forEach((s) => {
    lines.push("", `## ${s.heading || ""}`, "", s.content || "");
  });
  const text = lines.join("\n").trim();
  try {
    await navigator.clipboard.writeText(text);
    toast("已复制改写正文到剪贴板。");
  } catch {
    const ta = document.createElement("textarea");
    ta.value = text; document.body.appendChild(ta); ta.select();
    document.execCommand("copy"); ta.remove();
    toast("已复制改写正文到剪贴板。");
  }
}

const canShowJobRewriteBtn = (job) => isAdmin() && job.status === "done" && !job.example
  && (job.rewrite_eligibility?.eligible || (job.rewrite_eligibility && !job.rewrite_eligibility.is_book && !job.has_source));
const canShowJobRewriteTab = (job) => Boolean(job.rewrite)
  || (isAdmin() && job.status === "done" && !job.example && job.rewrite_eligibility?.eligible);

// ------------------------------------------------------------------ job view
function ladder(job) {
  const o0 = job.orders?.["0"]?.current || {};
  const prof = o0.order_profile || {};
  let anyPres = false;
  const steps = S.orders.map((o) => {
    const done = !!job.orders?.[String(o.level)];
    const score = o.level === 0 ? o0.classification_confidence : prof[`o${o.level}`]?.score;
    const pr = o.level > 0 ? presenceOf(job, o.level) : null;
    if (pr) anyPres = true;
    const absent = pr === "缺席";
    return `<div class="step ${done ? "" : "pending"} ${absent ? "absent" : ""} ${S.tab === String(o.level) ? "on" : ""}" data-tab="${o.level}" style="--i:${o.level};--c:${COLORS[o.level]}">
      <span class="n">${CN_NUM[o.level]}阶</span>
      <div><div class="nm"><span>${esc(o.name)}</span><span class="muted">${pr ? `${PRES[pr]?.mark || ""} ${esc(pr)}` : esc(o.variable.split("（")[0])}</span></div><div class="bar"><i style="width:${score !== undefined && !absent ? pct(score) : 0}%"></i></div></div>
      <span class="sc">${absent ? "缺席" : score !== undefined ? pct(score) : "—"}</span></div>`;
  }).join("");
  return `<div><div class="ladder">${steps}</div><div class="ladder-cap">条长 = 文本自身在该阶的运作强度（零阶为分类置信度）${anyPres ? "；● 显性 ◐ 隐性 ○ 原文缺席" : ""}</div></div>`;
}

const visLabel = (v) => (v === "private" ? "仅管理员可见" : "访客可见");
const visChip = (v) => `<span class="chip vis-${v === "private" ? "private" : "public"}" title="${v === "private" ? "访客看不到这条记录" : "未登录的访客也能浏览与导出"}">${v === "private" ? "🔒 仅管理员可见" : "👁 访客可见"}</span>`;

function formatJobFidelityChip(fid) {
  if (!fid || typeof fid !== "object" || !fid.document_label) return "";
  const parts = [fid.document_label];
  if (fid.est_tokens) parts.push(`~${tok(fid.est_tokens)} tok`);
  if (fid.volumes_count > 1) parts.push(`${fid.volumes_count} 卷`);
  if (fid.verified_spans) parts.push(`回查原文 ${fid.verified_spans} 段`);
  const badge = fid.lossless ? "无损全量" : (fid.quasi_lossless ? "准无损·分卷+原文回查" : "含摘要压缩");
  const tip = [
    `${fid.document_label}${fid.prior_label ? ` ｜ ${fid.prior_label}` : ""}`,
    badge,
    fid.est_tokens ? `估算约 ${Number(fid.est_tokens).toLocaleString()} tokens${fid.lang_hint ? `（${fid.lang_hint}）` : ""}` : "",
    fid.volumes_count > 1 ? `分卷无损剖析 ${fid.volumes_count} 卷` : "",
    fid.verified_spans ? `分析各阶按需回查 100% 原文 ${fid.verified_spans} 段` : "",
  ].filter(Boolean).join(" · ");
  const cls = fid.lossless ? "chip ok" : (fid.quasi_lossless ? "chip w" : "chip");
  return `<span class="${cls}" title="${esc(tip)}">${esc(parts.join(" · "))}</span>`;
}

function header(job) {
  const d = job.document || {};
  const o0 = job.orders?.["0"]?.current || {};
  const lib = job.library || {};
  const mtypeLabel = ({ video: "视频", audio: "音频", subtitle: "字幕" })[d.media_type] || d.media_type;
  const mediaDetail = [d.meta?.platform, d.meta?.duration_str, d.meta?.extract_label].filter(Boolean);
  const chips = [mtypeLabel, ...mediaDetail, o0.medium, o0.adler_kind, `${(d.char_count || 0).toLocaleString()} 字符`, d.meta?.author || (o0.author && o0.author !== "未知" ? o0.author : "")].filter(Boolean);
  const prov = job.options?.provider;
  if (prov || job.options?.model) chips.push(`${providerLabel(prov)} · ${modelLabel(job.options?.model, isCliId(prov))}`);
  const handoffs = job.resume_info?.handoffs || [];
  if (handoffs.length) chips.push(`↪ 接力续跑 ${handoffs.length} 次`);
  const fidChip = formatJobFidelityChip(job.fidelity);
  const running = ["queued", "running"].includes(job.status);
  const resumable = job.status === "error" && !job.example;
  const sibN = siblingsOf(docHashOf(job)).length;
  const rwLive = ["queued", "running"].includes(job.rewrite?.status);
  const rwDone = job.rewrite?.status === "done" || rewriteVersionsOf(job.rewrite).length > 0;
  const showRwBtn = canShowJobRewriteBtn(job);
  const libChips = (lib.shelf ? `<span class="chip shelf" title="书架">▤ ${esc(lib.shelf)}</span>` : "")
    + (lib.tags || []).map((t) => `<span class="chip tagc">#${esc(t)}</span>`).join("");
  return `<header class="rep-head">
    <div>
      <div class="kicker">${job.example ? "内置示例 · " : ""}五阶反身剖析${lib.starred && isAdmin() ? ` · <span class="star-mark">★ 已收藏</span>` : ""}</div>
      <h1 class="rep-title">${esc(lib.title || o0.title || d.title)}</h1>
      <div class="chips">${isAdmin() && !job.example ? visChip(job.visibility) : ""}${chips.map((c) => `<span class="chip">${esc(c)}</span>`).join("")}${fidChip}${(o0.genres || []).map((g) => `<span class="chip w">${esc(g.genre)}</span>`).join("")}${libChips}</div>
      ${o0.thesis ? `<p class="thesis">${esc(o0.thesis)}</p>` : ""}
      ${lib.note && !S.orgOpen ? `<p class="lib-note">备注：${esc(lib.note)}</p>` : ""}
      <div class="toolbar">
        ${resumable && isAdmin() ? `<button class="btn small" id="resume-btn" type="button" title="保留已完成的分块摘要与阶次，从上次中断处无缝继续">▶ 继续剖析</button>
        <button class="btn ghost small" id="resume-switch-btn" type="button" title="保留已完成进度，改用另一个有额度的模型接力完成剩余步骤">换模型继续…</button>` : ""}
        ${!job.example && isAdmin() ? `<button class="btn ghost small" id="star-btn" type="button">${lib.starred ? "★ 已收藏" : "☆ 收藏"}</button>
        <button class="btn ghost small" id="org-btn" type="button">整理（书架/标签/备注）</button>
        <button class="btn ghost small" id="vis-btn" type="button" title="${job.visibility === "private" ? "当前访客看不到；点击后对访客公开" : "当前访客可以浏览；点击后只有管理员可见"}">${job.visibility === "private" ? "设为访客可见" : "设为仅管理员可见"}</button>` : ""}
        <a class="btn ghost small" href="/api/jobs/${job.id}/markdown${canSource() ? "?text=1" : ""}" id="dl-md" title="${canSource() ? "文末嵌入数据块（含原文，gzip 压缩），重新导入后可用其他模型重新剖析" : "文末嵌入数据块，可重新导入（不含原文）"}">导出 Markdown</a>
        <a class="btn ghost small" href="/api/jobs/${job.id}/json" id="dl-json" title="${canSource() ? "完整记录（含原文），可重新导入" : "完整剖析记录（不含原文），可重新导入"}">导出 JSON</a>
        ${!running ? `<button class="btn ghost small" id="exp-html" type="button" title="单文件、离线可读，内嵌数据块可重新导入">导出 HTML</button>
        <button class="btn ghost small" id="exp-pdf" type="button" title="A4 排版，内容与页面一致">导出 PDF</button>
        <button class="btn ghost small" id="exp-docx" type="button" title="A4 精排 Word (.docx)，含目录大纲、彩色阶次卡片与高清图表，纯程序排版不耗额度">导出 Word</button>` : ""}
        ${showRwBtn ? `<button class="btn small rw-accent" id="rewrite-btn" type="button" title="紧扣原文本体裁，抓住五阶内核并以审计批判为硬约束深度重铸独立新作（支持自由选择执笔模型并保留多版本）">${rwLive ? "⏳ 深度改写中…" : rwDone ? "✦ 查看深度改写" : "✦ 深度改写"}</button>` : ""}
        ${sibN > 1 ? `<button class="btn ghost small" id="cmp-btn" data-compare="${esc(docHashOf(job))}" type="button" title="同一原文在不同模型上的独立剖析">⇆ 对比 ${sibN} 个模型</button>` : ""}
        ${!running && isAdmin() ? `<button class="btn ghost small" id="rerun-btn" type="button" title="复用已保存的原文，用其他模型再剖析一次">用其他模型重新剖析</button>` : ""}
        ${running && isAdmin() ? `<button class="btn ghost small" id="cancel-btn" type="button" title="立即中止当前调用并保存断点，稍后可随时点“继续剖析”恢复">暂停 / 停止</button>` : ""}
        ${!job.example && !running && isAdmin() ? `<button class="btn ghost small" id="del-btn">删除</button>` : ""}
      </div>
      ${S.orgOpen && !job.example && isAdmin() ? orgPanel(job) : ""}
    </div>
    ${ladder(job)}
  </header>`;
}

function progress(job) {
  if (!["queued", "running", "error"].includes(job.status)) return "";
  const live = job.status !== "error";
  const evs = (job.events || []).slice(-40);
  const ri = job.resume_info || {};
  const resumeBar = !live && !job.example && isAdmin() ? `<div class="resume-box">
    <div class="resume-msg">
      <b>✓ 断点已保留</b>
      <span>${esc(ri.summary || "可从上次中断的步骤继续，无需从头重跑。")}</span>
      ${ri.interrupted_stage ? `<span class="muted">（中断于：${esc(ri.interrupted_stage)}）</span>` : ""}
    </div>
    <div class="resume-act">
      <button class="btn small" type="button" data-resume="${esc(job.id)}">▶ 从中断处继续</button>
      <button class="btn ghost small" type="button" data-resume-switch="${esc(job.id)}">换模型继续…</button>
    </div>
  </div>` : "";
  const rawDetail = !live && job.error_detail && isAdmin() ? `<details class="err-detail"><summary>查看原始诊断输出（便于排查 CLI / 接口问题）</summary><pre>${esc(job.error_detail)}</pre></details>` : "";
  return `<div class="progress">
    <div class="top"><span>${live ? "⏳ " : "⚠ "}${esc(job.stage || "")}</span><span>${live ? pct(job.progress) + "%" : `${job.error_kind ? `${hsChip({ status: job.error_kind, http_status: job.error_status })} ` : ""}${esc(job.error || "")}`}</span></div>
    <div class="pbar ${live ? "live" : ""}"><i style="width:${pct(job.progress)}%"></i></div>
    ${resumeBar}${rawDetail}
    <div class="events" id="events">${evs.map((e) => `<div class="${e.level}">${fmtTime(e.t).split(" ")[1] || ""}　${esc(e.msg)}</div>`).join("")}</div>
  </div>`;
}

function tabs(job) {
  const t = [["synth", "综合", "var(--ink)"]];
  S.orders.forEach((o) => t.push([String(o.level), `${CN_NUM[o.level]}阶 · ${o.name}`, COLORS[o.level]]));
  t.push(["rounds", "反身迭代", "var(--o4)"]);
  if (canShowJobRewriteTab(job)) t.push(["rewrite", "深度改写", "var(--accent)"]);
  t.push(["source", "原文", "var(--ink-3)"]);
  return `<nav class="tabs">${t.map(([k, label, c]) => {
    const slot = job.orders?.[k];
    const n = slot?.versions?.length;
    const disabled = /^\d$/.test(k) && !slot;
    let rwBadge = "";
    if (k === "rewrite" && job.rewrite) {
      const vers = rewriteVersionsOf(job.rewrite);
      if (["queued", "running"].includes(job.rewrite.status)) rwBadge = `<span class="badge">改写中</span>`;
      else if (job.rewrite.status === "error") rwBadge = `<span class="badge">${vers.length ? `v${vers[vers.length - 1].version} · 中断` : "中断"}</span>`;
      else if (vers.length) {
        rwBadge = `<span class="badge">${vers.length > 1 ? `v${vers[vers.length - 1].version}` : "已完成"}</span>`;
      }
    }
    return `<button class="tab ${S.tab === k ? "on" : ""} ${slot?.skipped ? "absent" : ""}" data-tab="${k}" style="--c:${c}" ${disabled ? "disabled" : ""} id="tab-${k}">${label}${slot?.skipped ? `<span class="badge">缺席</span>` : ""}${n > 1 ? `<span class="badge">v${n}</span>` : ""}${k === "rounds" && job.rounds?.length ? `<span class="badge">${job.rounds.length}</span>` : ""}${rwBadge}</button>`;
  }).join("")}</nav>`;
}

async function paneHTML(job) {
  if (S.tab === "synth") return renderSynthesis(job);
  if (S.tab === "rounds") return renderRounds(job);
  if (S.tab === "rewrite") {
    return `<div class="pane">${renderRewriteBlock(job.rewrite, {
      mode: "job",
      origTitle: reportTitle(job),
      canManage: isAdmin() && !job.example,
      verIdx: S.rwVer,
      mdBase: `/api/jobs/${job.id}/rewrite/markdown`,
      jsonBase: `/api/jobs/${job.id}/rewrite/json`,
      elig: job.rewrite_eligibility,
    })}</div>`;
  }
  if (S.tab === "source") return renderSource(job);
  return renderOrderPane(job, Number(S.tab));
}

async function renderJob(full = true) {
  const job = S.job;
  const main = $("#main");
  const key = `${S.tab}|${JSON.stringify(S.versionSel)}|${S.rwVer ?? "latest"}|${S.tab === "synth" ? JSON.stringify(job.synthesis)?.length : ""}|${
    /^\d$/.test(S.tab) ? job.orders?.[S.tab]?.versions?.length : ""}|${S.tab === "rounds" ? job.rounds?.length : ""}|${job.status}|${job.rewrite?.status || ""}|${job.rewrite?.stage || ""}|${job.rewrite?.versions?.length || 0}|${job.rewrite?.updated_at || ""}`;
  if (full || !$("#job-shell")) {
    main.innerHTML = `<div id="job-shell"><div id="head"></div><div id="prog"></div><div id="tabs"></div><div id="pane"></div></div>`;
    S.paneKey = "";
  }
  if (full || !S.orgOpen || !$("#org-panel")) $("#head").innerHTML = header(job); // 整理面板打开时不重绘，避免冲掉输入
  $("#prog").innerHTML = progress(job);
  $("#tabs").innerHTML = tabs(job);
  const ev = $("#events"); if (ev) ev.scrollTop = ev.scrollHeight;
  if (key !== S.paneKey) {
    S.paneKey = key;
    const pane = $("#pane");
    pane.innerHTML = await paneHTML(job);
    runMermaid(pane);
  }
}

async function openJob(id, { keepTab = false } = {}) {
  clearTimeout(S.poll);
  const seq = ++S.navSeq;
  S.view = "job";
  let fetched;
  try {
    fetched = await api(`/api/jobs/${id}`);
  } catch (e) {
    if (S.navSeq !== seq) return;
    $("#main").innerHTML = `<div class="notice err">${esc(e.message)}</div>`;
    return;
  }
  if (S.navSeq !== seq) return;
  S.job = fetched;
  if (!keepTab) {
    S.versionSel = {};
    S.rwVer = null;
    S.tab = S.job.synthesis ? "synth" : (Object.keys(S.job.orders || {}).length ? String(Math.max(...Object.keys(S.job.orders).map(Number))) : "synth");
  }
  S.orgOpen = false;
  // 从资料库进入时压入历史，浏览器“后退”可回到资料库
  if (location.hash !== `#${id}`) history[location.hash === "#library" || location.hash.startsWith("#compare/") ? "pushState" : "replaceState"](null, "", `#${id}`);
  await renderJob(true);
  renderHistory();
  window.scrollTo(0, 0);
  schedulePoll();
}

function schedulePoll() {
  clearTimeout(S.poll);
  const jobLive = ["queued", "running"].includes(S.job?.status);
  const rwLive = ["queued", "running"].includes(S.job?.rewrite?.status);
  if (!S.job || (!jobLive && !rwLive)) return;
  S.poll = setTimeout(async () => {
    try {
      const prevStatus = S.job.status;
      const prevRwStatus = S.job.rewrite?.status;
      const prevOrders = Object.keys(S.job.orders || {}).length;
      const fresh = await api(`/api/jobs/${S.job.id}`);
      const changed = fresh.updated_at !== S.job.updated_at
        || fresh.rewrite?.updated_at !== S.job.rewrite?.updated_at
        || fresh.rewrite?.stage !== S.job.rewrite?.stage
        || fresh.rewrite?.status !== prevRwStatus;
      if (changed) {
        S.job = fresh;
        // 运行中自动跟随最新完成的阶次（除非用户点到了别处）
        const nowOrders = Object.keys(fresh.orders || {}).length;
        if (nowOrders > prevOrders && /^\d$/.test(S.tab) && Number(S.tab) === prevOrders - 1) S.tab = String(nowOrders - 1);
        if (prevStatus !== "done" && fresh.status === "done") S.tab = "synth";
        if (["queued", "running"].includes(prevRwStatus) && fresh.rewrite?.status === "done") {
          S.rwVer = null;
          toast("五阶反身深度改写已完成。");
        }
        await renderJob(false);
        if (fresh.status !== "running") loadHistory();
      }
    } catch { /* retry */ }
    schedulePoll();
  }, 2000);
}

// ------------------------------------------------------------------ local prefs
const LS = {
  get(k, d) { try { const v = localStorage.getItem(`rr:${k}`); return v === null ? d : JSON.parse(v); } catch { return d; } },
  set(k, v) { try { localStorage.setItem(`rr:${k}`, JSON.stringify(v)); } catch { /* ignore */ } },
};
const STATUS = { done: "已完成", running: "进行中", queued: "排队中", error: "出错/中断" };
const fmtLabel = (f) => S.config.formats?.[f] || f || "其他";
const providerById = (id) => (S.config.providers || []).find((p) => p.id === id);
const providerLabel = (id) => providerById(id)?.label || { anthropic: "Anthropic Claude", openai: "OpenAI", gemini: "Google Gemini",
  openrouter: "OpenRouter", claude_cli: "Claude Code", codex_cli: "Codex CLI", agy_cli: "Antigravity CLI", gemini_cli: "Gemini CLI", gemini_api_cli: "Gemini API CLI", fake: "离线假模型" }[id] || id || "未知";
const isCliId = (id) => /_cli$/.test(id || "");
const modelLabel = (m, cli) => (!m || m === "default" ? (cli ? "CLI 默认模型" : "默认模型") : m);
const fmtDate = (t) => (t ? new Date(t * 1000).toLocaleDateString("zh-CN", { year: "numeric", month: "2-digit", day: "2-digit" }) : "");
const monthOf = (t) => { if (!t) return "未知"; const d = new Date(t * 1000); return `${d.getFullYear()}-${String(d.getMonth() + 1).padStart(2, "0")}`; };

// ------------------------------------------------------------------ provider / model menus
const CUSTOM = "__custom__";

function renderProviderSelect() {
  const sel = $("#provider-select");
  const ps = S.config.providers || [];
  sel.innerHTML = ps.map((p) => `<option value="${esc(p.id)}" ${p.ready ? "" : "disabled"}>${esc(p.label)}${p.ready ? "" : "（未就绪）"}</option>`).join("");
  let want = LS.get("provider", "");
  if (!ps.some((p) => p.id === want && p.ready)) want = (ps.find((p) => p.ready) || ps[0])?.id || "";
  sel.value = want;
  renderModelSelect();
}

function renderModelSelect() {
  const p = providerById($("#provider-select").value);
  const sel = $("#model-select");
  if (!p) { sel.innerHTML = ""; updateProviderNote(); return; }
  const def = p.default_model === "default" ? "" : p.default_model;
  sel.innerHTML = (p.models || []).map((m) => `<option value="${esc(m)}">${esc(modelLabel(m, p.cli))}${m === def ? "（默认）" : ""}</option>`).join("")
    + `<option value="${CUSTOM}">自定义…</option>`;
  const saved = LS.get(`model:${p.id}`, null);
  if (saved?.custom) { sel.value = CUSTOM; $("#model-custom").value = saved.custom; }
  else if (saved && (p.models || []).includes(saved.value)) sel.value = saved.value;
  else sel.value = (p.models || [])[0] ?? "";
  $("#model-custom-wrap").classList.toggle("hidden", sel.value !== CUSTOM);
  updateProviderNote();
}

function saveModelChoice() {
  const pid = $("#provider-select").value;
  const v = $("#model-select").value;
  LS.set(`model:${pid}`, v === CUSTOM ? { custom: $("#model-custom").value.trim() } : { value: v });
}
const chosenModel = () => ($("#model-select").value === CUSTOM ? $("#model-custom").value.trim() : $("#model-select").value);

function updateProviderNote() {
  const p = providerById($("#provider-select").value);
  const note = $("#provider-note");
  const btn = $("#submit-btn");
  if (!p) { note.innerHTML = `<div class="notice err">服务端没有可用的模型服务商。</div>`; btn.disabled = true; return; }
  const bits = [];
  if (p.api_mode) bits.push(`接口：${p.api_mode}`);
  if (p.cli) bits.push(p.billing === "api_key" ? "本机 CLI · 用 API 密钥按量计费（不是订阅额度）" : "本机 CLI · 消耗订阅额度 · 单次调用较慢");
  const n = (S.config.providers || []).length;
  if (n === 1) bits.push("如需在多个服务商间切换，见“⚙ 设置”中的“菜单中可选的服务商”");
  note.innerHTML = p.ready ? (bits.length ? `<span>${esc(bits.join("　·　"))}</span>` : "")
    : `<div class="notice err">${esc(p.error)}：可浏览示例与历史报告；在 .env 中配置后重启即可分析新文本。</div>`;
  btn.disabled = !p.ready;
  renderHealthLine();
  renderCmpList();
}

// ------------------------------------------------------------------ search
const FIELD_ALIAS = {
  title: ["title", "doc_title"], 标题: ["title", "doc_title"], author: ["author"], 作者: ["author"],
  tag: ["tags"], 标签: ["tags"], shelf: ["shelf"], 书架: ["shelf"], domain: ["domain"], 领域: ["domain"],
  format: ["format", "_fmt"], 格式: ["format", "_fmt"], medium: ["medium", "genres"], 体裁: ["medium", "genres"],
  model: ["model", "provider", "_prov"], 模型: ["model", "provider", "_prov"], note: ["note"], 备注: ["note"],
};

function enrich(j) {
  j._fmt = fmtLabel(j.format);
  j._prov = providerLabel(j.provider);
  j._month = monthOf(j.created_at);
  j._hay = [j.title, j.doc_title, j.author, j.domain, j.medium, j.adler_kind, ...(j.genres || []), ...(j.key_terms || []),
    ...(j.tags || []), j.shelf, j.note, j.thesis, j.summary, j.source, j._fmt, j.format, j.model, j._prov]
    .filter(Boolean).join(" ").toLowerCase();
  return j;
}

function matcher(q) {
  const toks = (q || "").trim().toLowerCase().match(/[^\s:]+:"[^"]*"|"[^"]*"|\S+/g) || [];
  const conds = toks.map((t) => {
    let field = null; let v = t;
    const m = t.match(/^([^:]+):(.+)$/);
    if (m && FIELD_ALIAS[m[1]]) { field = FIELD_ALIAS[m[1]]; v = m[2]; }
    v = v.replace(/^"|"$/g, "");
    const neg = v.length > 1 && v.startsWith("-");
    return { field, v: neg ? v.slice(1) : v, neg };
  }).filter((c) => c.v);
  if (!conds.length) return () => true;
  return (j) => conds.every((c) => {
    const h = c.field ? c.field.flatMap((f) => [].concat(j[f] ?? [])).join(" ").toLowerCase() : j._hay;
    return h.includes(c.v) !== c.neg;
  });
}

const byRecent = (a, b) => (a.example - b.example) || (b.created_at - a.created_at);

// ------------------------------------------------------------------ sidebar
async function loadHistory({ force = false } = {}) {
  if (S._histPromise && !force) return S._histPromise;
  const run = (async () => {
    let ok = false;
    for (let attempt = 0; attempt < 2; attempt++) {
      try {
        const list = await api("/api/jobs");
        S.jobs = Array.isArray(list) ? list.map(enrich) : [];
        S.jobsLoaded = true;
        ok = true;
        break;
      } catch {
        if (attempt === 0) await new Promise((r) => setTimeout(r, 350));
      }
    }
    if (!ok && !Array.isArray(S.jobs)) S.jobs = [];
    S.sibCount = new Map();
    S.docTitle = new Map(); // 原文指纹 → 统一的分组标题（优先取最早的非示例记录）
    S.jobs.forEach((j) => { if (j.doc_hash) S.sibCount.set(j.doc_hash, (S.sibCount.get(j.doc_hash) || 0) + 1); });
    [...S.jobs].sort((a, b) => (a.example - b.example) || (a.created_at - b.created_at))
      .forEach((j) => { if (j.doc_hash && !S.docTitle.has(j.doc_hash)) S.docTitle.set(j.doc_hash, j.doc_title || j.title); });
    refreshDatalists();
    renderHistory();
    if (S.view === "library") renderLibrary();
    return ok;
  })();
  S._histPromise = run;
  try { return await run; } finally { if (S._histPromise === run) S._histPromise = null; }
}

function refreshDatalists() {
  const shelves = new Set(); const tags = new Set();
  S.jobs.forEach((j) => { if (j.shelf) shelfAncestors(j.shelf).forEach((x) => shelves.add(x)); (j.tags || []).forEach((t) => tags.add(t)); });
  let dl = $("#dl-shelves");
  if (!dl) { document.body.insertAdjacentHTML("beforeend", `<datalist id="dl-shelves"></datalist><datalist id="dl-tags"></datalist>`); dl = $("#dl-shelves"); }
  dl.innerHTML = [...shelves].sort().map((x) => `<option value="${esc(x)}">`).join("");
  $("#dl-tags").innerHTML = [...tags].sort().map((x) => `<option value="${esc(x)}">`).join("");
}

function histItem(j) {
  return `<div class="hitem ${S.job?.id === j.id && S.view === "job" ? "on" : ""}" data-job="${esc(j.id)}" id="job-${esc(j.id)}">
    <span class="t">${j.starred ? `<i class="star-mark">★</i>` : ""}${esc(j.title || j.id)}</span>
    <span class="ord-pips">${(j.dominant || []).map((o) => `<b style="background:${COLORS[o]}">${o}</b>`).join("")}</span>
    <span class="m"><span class="dot ${esc(j.status)}"></span>${j.example ? "示例" : fmtTime(j.created_at)} · ${esc(j._fmt)}${j.medium ? ` · ${esc(j.medium)}` : ""}${j.shelf ? ` · ${esc(j.shelf.split("/").pop())}` : ""}</span>
  </div>`;
}

function renderHistory() {
  const el = $("#history");
  const own = S.jobs.filter((j) => !j.example).length;
  $("#lib-count").textContent = own ? `(${own})` : "";
  $$("#side-quick button").forEach((b) => b.classList.toggle("on", b.dataset.quick === S.quick));
  const q = $("#side-search").value;
  let items = S.jobs;
  if (S.quick === "star") items = items.filter((j) => j.starred);
  if (S.quick === "live" && isAdmin()) items = items.filter((j) => ["queued", "running"].includes(j.status));
  items = items.filter(matcher(q)).sort(byRecent);
  if (!items.length) {
    el.innerHTML = `<p class="muted" style="font-size:13px">${S.jobs.length ? "没有匹配的记录。" : isAdmin() ? "暂无记录。" : "暂无公开的记录。"}</p>`;
    return;
  }
  const LIMIT = 10;
  el.innerHTML = items.slice(0, LIMIT).map(histItem).join("")
    + (items.length > LIMIT ? `<button class="linkish more" type="button" data-goto-lib="1">还有 ${items.length - LIMIT} 条 · 到资料库查看全部 →</button>` : "");
}

// ------------------------------------------------------------------ library view
const FACETS = [
  { key: "shelf", label: "书架", tree: true, values: (j) => (j.shelf ? shelfAncestors(j.shelf) : ["（未归档）"]) },
  { key: "starred", label: "收藏", values: (j) => (j.starred ? ["★ 已收藏"] : ["未收藏"]) },
  { key: "medium", label: "体裁", values: (j) => [j.medium || "（未识别）"] },
  { key: "genres", label: "学科", values: (j) => (j.genres?.length ? j.genres : ["（未识别）"]) },
  { key: "format", label: "格式", values: (j) => [j._fmt] },
  { key: "dominant", label: "主导阶次", order: true, values: (j) => (j.dominant?.length ? j.dominant.map((o) => `${CN_NUM[o]}阶·${S.orders[o]?.name || ""}`) : ["（未识别）"]) },
  { key: "absent", label: "原文缺席的阶次", order: true, values: (j) => Object.entries(j.presence || {}).filter(([, v]) => v === "缺席").map(([k]) => `${CN_NUM[k]}阶·${S.orders[k]?.name || ""}`) },
  { key: "tags", label: "标签", values: (j) => j.tags || [] },
  { key: "domain", label: "领域", values: (j) => (j.domain ? [j.domain] : []) },
  { key: "adler", label: "Adler 大类", values: (j) => (j.adler_kind ? [j.adler_kind] : []) },
  { key: "model", label: "服务商 · 模型", values: (j) => [`${j._prov}${j.model ? ` · ${modelLabel(j.model, isCliId(j.provider))}` : ""}`] },
  { key: "status", label: "状态", values: (j) => [STATUS[j.status] || j.status || "未知"] },
  { key: "month", label: "时间", desc: true, values: (j) => [j.example ? "内置示例" : j._month] },
  { key: "visibility", label: "访客可见性", admin: true, values: (j) => [visLabel(j.visibility)] },
];
const facets = () => FACETS.filter((f) => !f.admin || isAdmin());
const GROUPS = {
  none: { label: "不分组" },
  shelf: { label: "书架", key: (j) => j.shelf || "（未归档）" },
  document: { label: "原文（多模型同组）", key: (j) => (j.doc_hash ? `${S.docTitle.get(j.doc_hash) || j.title} · #${j.doc_hash.slice(-6)}` : `${j.title} · ${j.id}`),
    extra: (list) => (list.length > 1 && list[0].doc_hash ? ` <button class="linkish" type="button" data-compare="${esc(list[0].doc_hash)}">⇆ 对比这 ${list.length} 个模型</button>` : "") },
  medium: { label: "体裁", key: (j) => j.medium || "（未识别）" },
  format: { label: "格式", key: (j) => j._fmt },
  dominant: { label: "主导阶次", order: true, key: (j) => (j.dominant?.length ? `${CN_NUM[j.dominant[0]]}阶·${S.orders[j.dominant[0]]?.name || ""}` : "（未识别）") },
  month: { label: "月份", key: (j) => (j.example ? "内置示例" : j._month), desc: true },
};
const SORTS = {
  recent: { label: "最近创建", fn: byRecent },
  updated: { label: "最近更新", fn: (a, b) => b.updated_at - a.updated_at },
  title: { label: "标题", fn: (a, b) => a.title.localeCompare(b.title, "zh-CN") },
  author: { label: "作者", fn: (a, b) => (a.author || "\uffff").localeCompare(b.author || "\uffff", "zh-CN") },
  size: { label: "篇幅（长→短）", fn: (a, b) => b.char_count - a.char_count },
};

// 阶次标签（如“二阶·生成”）按 零→四 排序；无法识别的排最后
const ordIdx = (s) => { const i = CN_NUM.indexOf(String(s)[0]); return i < 0 ? 99 : i; };

function shelfAncestors(path) {
  const parts = path.split("/"); return parts.map((_, i) => parts.slice(0, i + 1).join("/"));
}

function libState() {
  if (!S.lib) {
    const saved = LS.get("lib", {});
    S.lib = { q: saved.q || "", sel: Object.fromEntries(Object.entries(saved.sel || {}).map(([k, v]) => [k, new Set(v)])),
      sort: saved.sort || "recent", group: saved.group || "none", detail: saved.detail ?? true,
      checked: new Set(), limit: 200, more: new Set(), notice: "" };
  }
  return S.lib;
}
function saveLibState() {
  const L = S.lib;
  LS.set("lib", { q: L.q, sort: L.sort, group: L.group, detail: L.detail,
    sel: Object.fromEntries(Object.entries(L.sel).filter(([, v]) => v.size).map(([k, v]) => [k, [...v]])) });
}

function passFacet(j, f, sel) { if (!sel || !sel.size) return true; return f.values(j).some((v) => sel.has(v)); }

function libFiltered(exceptKey = null) {
  const L = libState();
  const m = matcher(L.q);
  return S.jobs.filter((j) => m(j) && facets().every((f) => f.key === exceptKey || passFacet(j, f, L.sel[f.key])));
}

function facetHTML(f) {
  const L = libState();
  const counts = new Map();
  libFiltered(f.key).forEach((j) => new Set(f.values(j)).forEach((v) => counts.set(v, (counts.get(v) || 0) + 1)));
  const sel = L.sel[f.key] || new Set();
  sel.forEach((v) => { if (!counts.has(v)) counts.set(v, 0); });
  if (!counts.size) return "";
  let entries = [...counts.entries()];
  if (f.tree) entries.sort((a, b) => a[0].localeCompare(b[0], "zh-CN"));
  else if (f.desc) entries.sort((a, b) => b[0].localeCompare(a[0]));
  else if (f.order) entries.sort((a, b) => ordIdx(a[0]) - ordIdx(b[0]));
  else entries.sort((a, b) => b[1] - a[1] || a[0].localeCompare(b[0], "zh-CN"));
  const LIMIT = f.tree ? 30 : 8;
  const open = L.more.has(f.key);
  const shown = open ? entries : entries.slice(0, LIMIT);
  return `<div class="facet"><h6>${esc(f.label)}${sel.size ? ` <button class="linkish" data-facet-clear="${f.key}" type="button">清除</button>` : ""}</h6>
    ${shown.map(([v, n]) => {
      const depth = f.tree && v !== "（未归档）" ? v.split("/").length - 1 : 0;
      const name = f.tree ? v.split("/").pop() : v;
      return `<label class="fv ${sel.has(v) ? "on" : ""} ${n ? "" : "zero"}" style="--d:${depth}" title="${esc(v)}">
        <input type="checkbox" data-facet="${f.key}" value="${esc(v)}" ${sel.has(v) ? "checked" : ""}>
        <span class="nm">${esc(name)}</span><span class="n">${n}</span></label>`;
    }).join("")}
    ${entries.length > LIMIT ? `<button class="linkish" data-facet-more="${f.key}" type="button">${open ? "收起" : `更多（${entries.length - LIMIT}）`}</button>` : ""}
  </div>`;
}

function libRow(j) {
  const L = libState();
  const sib = j.doc_hash ? S.sibCount.get(j.doc_hash) || 0 : 0;
  const chips = (sib > 1 ? `<button class="chip cmpc" type="button" data-compare="${esc(j.doc_hash)}" title="同一原文的其他模型剖析">⇆ ${sib} 个模型</button>` : "")
    + [j.medium, j._fmt, j.domain].filter(Boolean).map((c) => `<span class="chip">${esc(c)}</span>`).join("")
    + (j.shelf ? `<span class="chip shelf" title="书架">▤ ${esc(j.shelf)}</span>` : "")
    + (j.tags || []).map((t) => `<span class="chip tagc">#${esc(t)}</span>`).join("");
  const admin = isAdmin();
  return `<div class="lrow ${L.checked.has(j.id) ? "checked" : ""} ${admin ? "" : "guest-row"}" data-open="${esc(j.id)}">
    ${admin ? `<input type="checkbox" data-check="${esc(j.id)}" ${L.checked.has(j.id) ? "checked" : ""} aria-label="选择">
    <button class="star ${j.starred ? "on" : ""}" data-star="${esc(j.id)}" type="button" title="${j.starred ? "取消收藏" : "收藏"}" ${j.example ? "disabled" : ""}>★</button>` : ""}
    <div class="lmain">
      <div class="lt"><span class="t">${esc(j.title)}</span>${j.author ? `<span class="au">${esc(j.author)}</span>` : ""}${j.example ? `<span class="chip">示例</span>` : ""}${admin && !j.example && j.visibility === "private" ? visChip("private") : ""}</div>
      <div class="lm">${chips}</div>
      ${L.detail && (j.thesis || j.summary) ? `<div class="ls">${esc(j.thesis || j.summary)}</div>` : ""}
    </div>
    <div class="lr">
      <span class="ord-pips">${(j.dominant || []).map((o) => `<b style="background:${COLORS[o]}">${o}</b>`).join("")}</span>
      <span class="muted">${j.example ? "" : fmtDate(j.created_at)}</span>
      <span class="muted"><span class="dot ${esc(j.status)}"></span> ${esc(STATUS[j.status] || j.status || "")}${j.status === "running" ? ` ${pct(j.progress)}%` : ""}</span>
      ${j.status === "error" && j.error_kind ? hsChip({ status: j.error_kind }, { brief: true }) : ""}
    </div>
  </div>`;
}

function renderLibrary() {
  const L = libState();
  const main = $("#main");
  const items = libFiltered().sort(SORTS[L.sort]?.fn || byRecent);
  const ids = new Set(items.map((j) => j.id));
  [...L.checked].forEach((id) => { if (!S.jobs.some((j) => j.id === id)) L.checked.delete(id); });
  if (!isAdmin()) L.checked.clear();
  const active = Object.entries(L.sel).flatMap(([k, set]) => [...set].map((v) => [k, v]));
  const own = S.jobs.filter((j) => !j.example).length;

  let list = "";
  const shown = items.slice(0, L.limit);
  const g = GROUPS[L.group];
  if (g?.key) {
    const groups = new Map();
    shown.forEach((j) => { const k = g.key(j); if (!groups.has(k)) groups.set(k, []); groups.get(k).push(j); });
    const keys = [...groups.keys()].sort((a, b) => (g.order ? ordIdx(a) - ordIdx(b) : g.desc ? b.localeCompare(a) : a.localeCompare(b, "zh-CN")));
    list = keys.map((k) => `<div class="lgroup"><h5>${esc(k)} <span class="muted">${groups.get(k).length}</span>${g.extra ? g.extra(groups.get(k)) : ""}</h5>${groups.get(k).map(libRow).join("")}</div>`).join("");
  } else {
    list = shown.map(libRow).join("");
  }
  if (!items.length) list = `<p class="muted lib-empty">${S.jobs.length ? "没有符合条件的记录。试试清除筛选或换个关键词。" : isAdmin() ? "资料库是空的：上传文件开始剖析，或导入以前导出的记录。" : "暂时还没有公开的剖析记录。"}</p>`;
  if (items.length > L.limit) list += `<button class="btn ghost small lib-more" data-lib-more="1" type="button">再显示 ${Math.min(200, items.length - L.limit)} 条（共 ${items.length}）</button>`;

  const nChecked = L.checked.size;
  main.innerHTML = `<section class="lib">
    <header class="lib-head">
      <div><div class="kicker">资料库${isAdmin() ? "" : " · 访客浏览"}</div><h1 class="rep-title">剖析记录 <span class="muted lib-total">${own} 条${S.jobs.length > own ? ` · 另有示例 ${S.jobs.length - own} 条` : ""}${isAdmin() && S.jobs.some((j) => j.visibility === "private") ? ` · 其中仅管理员可见 ${S.jobs.filter((j) => j.visibility === "private").length} 条` : ""}</span></h1></div>
      ${isAdmin() ? `<div class="toolbar">
        <button class="btn ghost small" id="lib-import" type="button">导入…</button>
        <a class="btn ghost small" href="/api/library/export" id="lib-export-all">备份全部（ZIP）</a>
      </div>` : ""}
    </header>
    ${L.notice ? `<div class="notice lib-notice">${L.notice}<button class="linkish" data-dismiss-notice="1" type="button">知道了</button></div>` : ""}
    <div class="lib-bar">
      <div class="field lib-search"><input type="text" id="lib-search" value="${esc(L.q)}" placeholder="搜索：关键词，或 作者:xx 标签:xx 书架:xx 格式:epub 体裁:论文；-词 表示排除" aria-label="搜索资料库"></div>
      <div class="field"><select id="lib-sort" aria-label="排序">${Object.entries(SORTS).map(([k, v]) => `<option value="${k}" ${L.sort === k ? "selected" : ""}>${v.label}</option>`).join("")}</select></div>
      <div class="field"><select id="lib-group" aria-label="分组">${Object.entries(GROUPS).map(([k, v]) => `<option value="${k}" ${L.group === k ? "selected" : ""}>${k === "none" ? v.label : `按${v.label}分组`}</option>`).join("")}</select></div>
      <label class="lib-detail"><input type="checkbox" id="lib-detail" ${L.detail ? "checked" : ""}> 显示主旨</label>
    </div>
    <div class="lib-body">
      <aside class="facets" aria-label="分面筛选">${facets().map(facetHTML).join("")}</aside>
      <div class="lib-results">
        <div class="lib-status">
          <span>找到 <b>${items.length}</b> 条</span>
          ${active.map(([k, v]) => `<span class="chip fchip">${esc(FACETS.find((f) => f.key === k)?.label || k)}：${esc(v)}<button data-unfacet="${esc(k)}" data-v="${esc(v)}" type="button" aria-label="移除">×</button></span>`).join("")}
          ${active.length || L.q ? `<button class="linkish" id="lib-clear" type="button">清除全部条件</button>` : ""}
          ${isAdmin() ? `<label class="lib-all"><input type="checkbox" id="lib-check-all" ${items.length && items.every((j) => L.checked.has(j.id)) ? "checked" : ""}> 全选结果</label>` : ""}
        </div>
        ${nChecked ? `<div class="bulk">
          <b>已选 ${nChecked} 条</b>
          <button class="btn ghost small" data-bulk="star" type="button">★ 收藏</button>
          <button class="btn ghost small" data-bulk="unstar" type="button">取消收藏</button>
          <button class="btn ghost small" data-bulk="shelf" type="button">移到书架…</button>
          <button class="btn ghost small" data-bulk="add_tags" type="button">加标签…</button>
          <button class="btn ghost small" data-bulk="remove_tags" type="button">去标签…</button>
          <button class="btn ghost small" data-bulk="vis_public" type="button" title="未登录的访客也能浏览与导出">👁 设为访客可见</button>
          <button class="btn ghost small" data-bulk="vis_private" type="button" title="访客看不到">🔒 设为仅管理员可见</button>
          ${nChecked > 1 ? `<button class="btn ghost small" data-bulk="compare" type="button">⇆ 对比所选</button>` : ""}
          <button class="btn ghost small" data-bulk="export" type="button">导出所选</button>
          <button class="btn ghost small danger" data-bulk="delete" type="button">删除</button>
          <button class="linkish" data-bulk="clear" type="button">取消选择</button>
        </div>` : ""}
        <div class="lrows">${list}</div>
        ${isAdmin() ? `<p class="muted lib-foot">数据目录：<code>${esc(S.config.data_dir || "")}</code>（升级程序不会影响这里的记录；建议定期“备份全部”）</p>`
          : `<p class="muted lib-foot">这里只列出管理员已公开、且已完成的剖析记录。打开任一记录即可阅读和导出（Markdown / JSON / HTML / PDF / Word），导出不消耗模型额度。</p>`}
      </div>
    </div>
  </section>`;
  if (S._libFocus) { const el = $("#lib-search"); el.focus(); el.setSelectionRange(el.value.length, el.value.length); S._libFocus = false; }
  void ids;
}

function openLibrary() {
  clearTimeout(S.poll);
  S.view = "library"; S.job = null;
  libState();
  if (isAdmin() && S.config.migrated && !LS.get("migratedSeen", false)) {
    S.lib.notice = `已自动把旧版本程序目录中的 ${S.config.migrated} 条记录复制到新的数据目录。`;
    LS.set("migratedSeen", true);
  }
  renderLibrary();
  renderHistory();
  window.scrollTo(0, 0);
}

// ------------------------------------------------------------------ dialog
function askDialog({ title, body, okText = "确定", danger = false }) {
  const dlg = $("#dlg");
  $("#dlg-title").textContent = title;
  $("#dlg-body").innerHTML = body;
  const ok = $("#dlg-ok");
  ok.textContent = okText; ok.classList.toggle("danger", danger);
  return new Promise((resolve) => {
    dlg.addEventListener("close", () => {
      resolve(dlg.returnValue === "ok" ? new FormData($("#dlg-form")) : null);
    }, { once: true });
    dlg.returnValue = "";
    dlg.showModal();
    const first = $("#dlg-body input:not([type=radio]), #dlg-body textarea");
    if (first) first.focus();
  });
}

async function bulkAction(action) {
  const L = libState();
  const ids = [...L.checked];
  if (!ids.length) return;
  if (action === "clear") { L.checked.clear(); renderLibrary(); return; }
  if (action === "export") { await downloadZip(ids); return; }
  if (action === "compare") { go(`compare/ids:${ids.join(",")}`); return; }
  let value = null;
  if (action === "vis_public" || action === "vis_private") {
    value = action === "vis_public" ? "public" : "private";
    action = "visibility";
  }
  if (action === "shelf") {
    const fd = await askDialog({ title: `把 ${ids.length} 条记录移到书架`, body: `<div class="field"><label>书架（用 / 分级，留空 = 移出书架）</label><input type="text" name="v" list="dl-shelves" placeholder="如 哲学/认识论"></div>` });
    if (!fd) return; value = fd.get("v");
  }
  if (action === "add_tags" || action === "remove_tags") {
    const fd = await askDialog({ title: `${action === "add_tags" ? "添加" : "移除"}标签（${ids.length} 条）`, body: `<div class="field"><label>标签（多个用逗号分隔）</label><input type="text" name="v" list="dl-tags" placeholder="如 交通, 系统动力学"></div>` });
    if (!fd || !String(fd.get("v")).trim()) return; value = String(fd.get("v")).split(/[,，]/).map((x) => x.trim()).filter(Boolean);
  }
  if (action === "delete") {
    const fd = await askDialog({ title: `删除 ${ids.length} 条记录？`, body: `<p>删除后无法恢复（内置示例与运行中的任务会被跳过）。建议先“导出所选”做备份。</p>`, okText: "删除", danger: true });
    if (!fd) return;
  }
  const res = await api("/api/library/bulk", { method: "POST", headers: { "content-type": "application/json" }, body: JSON.stringify({ ids, action, value }) });
  if (action === "delete") res.done.forEach((id) => L.checked.delete(id));
  L.notice = res.failed.length ? `完成 ${res.done.length} 条；${res.failed.length} 条未处理（内置示例或运行中的任务）。`
    : action === "visibility" ? `已把 ${res.done.length} 条记录设为${value === "public" ? "访客可见（未完成的记录在完成后才会对访客显示）" : "仅管理员可见"}。` : "";
  await loadHistory();
}

async function downloadZip(ids) {
  const r = await fetch("/api/library/export", { method: "POST", headers: { "content-type": "application/json" }, body: JSON.stringify({ ids }) });
  if (!r.ok) { alert(`导出失败：HTTP ${r.status}`); return; }
  const blob = await r.blob();
  const name = (r.headers.get("content-disposition") || "").match(/filename="([^"]+)"/)?.[1] || "reflexive-library.zip";
  const a = document.createElement("a");
  a.href = URL.createObjectURL(blob); a.download = name; document.body.appendChild(a); a.click();
  setTimeout(() => { URL.revokeObjectURL(a.href); a.remove(); }, 1000);
}

async function importFiles(files) {
  if (!files.length) return;
  const list = [...files].map((f) => `<li>${esc(f.name)} <span class="muted">${(f.size / 1024 / 1024).toFixed(2)} MB</span></li>`).join("");
  const fd = await askDialog({
    title: `导入 ${files.length} 个文件`,
    body: `<ul class="imp-files">${list}</ul>
      <p class="muted" style="font-size:12.5px">支持：本程序导出的 JSON、备份 ZIP、旧版本 data/jobs 目录打包的 ZIP、新版导出的 Markdown / HTML（文末含数据块）。</p>
      <div class="radios"><b>遇到已存在的同一条记录时：</b>
        <label><input type="radio" name="mode" value="skip" checked> 跳过（推荐）</label>
        <label><input type="radio" name="mode" value="overwrite"> 用导入的覆盖</label>
        <label><input type="radio" name="mode" value="copy"> 另存为副本</label></div>`,
    okText: "开始导入",
  });
  if (!fd) return;
  const body = new FormData();
  [...files].forEach((f) => body.append("files", f));
  body.append("mode", fd.get("mode") || "skip");
  const L = libState();
  L.notice = "导入中…"; if (S.view === "library") renderLibrary();
  try {
    const res = await api("/api/library/import", { method: "POST", body });
    const parts = [`导入 <b>${res.imported.length}</b> 条`];
    if (res.attached?.length) parts.push(`为 ${res.attached.length} 条已有记录补全了原文`);
    if (res.no_source?.length) parts.push(`<span class="warn-text">其中 ${res.no_source.length} 条没有原文（文件不含原文），重新剖析前需在报告页补全原文</span>`);
    if (res.skipped.length) parts.push(`跳过 ${res.skipped.length} 条（${esc([...new Set(res.skipped.map((s) => s.reason))].join("；"))}）`);
    if (res.errors.length) parts.push(`<span class="err-text">${res.errors.length} 个问题：${res.errors.slice(0, 5).map(esc).join("；")}${res.errors.length > 5 ? "……" : ""}</span>`);
    L.notice = parts.join("，") + "。";
  } catch (e) { L.notice = `<span class="err-text">导入失败：${esc(e.message)}</span>`; }
  if (S.view !== "library") { location.hash = "library"; return; }
  await loadHistory();
}

// ------------------------------------------------------------------ organize (report header)
function orgPanel(job) {
  const lib = job.library || {};
  const o0 = job.orders?.["0"]?.current || {};
  const have = new Set(lib.tags || []);
  const sugg = [...new Set([o0.subject_domain, ...(o0.genres || []).map((g) => g.genre), ...(o0.key_terms || [])].filter((x) => x && !have.has(x)))].slice(0, 14);
  return `<div class="org" id="org-panel">
    <div class="org-grid">
      <div class="field"><label>显示标题（留空 = 自动识别的标题）</label><input type="text" id="org-title" value="${esc(lib.title || "")}" placeholder="${esc(o0.title || job.document?.title || "")}"></div>
      <div class="field"><label>书架（用 / 分级）</label><input type="text" id="org-shelf" list="dl-shelves" value="${esc(lib.shelf || "")}" placeholder="如 城市规划/交通"></div>
      <div class="field wide"><label>标签（逗号分隔）</label><input type="text" id="org-tags" list="dl-tags" value="${esc((lib.tags || []).join(", "))}" placeholder="如 拥堵, 诱发需求"></div>
      ${sugg.length ? `<div class="wide sugg"><span class="muted">建议标签：</span>${sugg.map((t) => `<button type="button" class="chip" data-sugg="${esc(t)}">+ ${esc(t)}</button>`).join("")}</div>` : ""}
      <div class="field wide"><label>备注</label><textarea id="org-note" rows="3" placeholder="读后感、待核查的问题、与其他记录的关联…">${esc(lib.note || "")}</textarea></div>
    </div>
    <div class="toolbar"><button class="btn small" id="org-save" type="button">保存</button><button class="btn ghost small" id="org-cancel" type="button">取消</button></div>
  </div>`;
}

async function saveLibrary(id, patch) {
  const res = await api(`/api/jobs/${id}/library`, { method: "PATCH", headers: { "content-type": "application/json" }, body: JSON.stringify(patch) });
  if (S.job?.id === id) S.job.library = res.library;
  return res.library;
}

function renderEmpty() {
  clearTimeout(S.poll);
  S.job = null; S.view = "empty";
  $("#main").innerHTML = $("#empty-tpl").innerHTML;
  $("#ladder-intro").innerHTML = S.orders.map((o) => `<div class="rung" style="--i:${o.level}">
    <span class="lv"><i style="background:${COLORS[o.level]}"></i>${CN_NUM[o.level]}阶·${esc(o.name)}</span>
    <span class="d">固定 <b>${esc(o.invariant)}</b>，开放 <b>${esc(o.variable)}</b>。${esc(o.question)}</span></div>`).join("");
  renderHistory();
}

function setSrc(src) {
  S.src = src;
  $$("#src-seg button").forEach((b) => b.classList.toggle("on", b.dataset.src === src));
  $$("[data-pane]").forEach((p) => p.classList.toggle("hidden", p.dataset.pane !== src));
}

function formMsg(msg, err = false) { $("#form-msg").innerHTML = msg ? `<div class="notice ${err ? "err" : ""}">${esc(msg)}</div>` : ""; }

async function submit(e) {
  e.preventDefault();
  const fd = new FormData();
  if (S.src === "file") { if (!S.file) return formMsg("请先选择文件。", true); fd.append("file", S.file); }
  if (S.src === "url") { const u = $("#url-input").value.trim(); if (!u) return formMsg("请填写网址。", true); fd.append("url", u); }
  if (S.src === "text") {
    const t = $("#text-input").value.trim(); if (!t) return formMsg("请粘贴文本。", true);
    fd.append("text", t); fd.append("title", $("#title-input").value.trim());
  }
  fd.append("max_rounds", $("#rounds-input").value);
  fd.append("provider", $("#provider-select").value);
  const model = chosenModel();
  if ($("#model-select").value === CUSTOM && !model) return formMsg("请填写自定义模型名，或在菜单中选择一个模型。", true);
  if (model) fd.append("model", model);
  const extras = cmpExtras();
  if (extras.length) fd.append("targets", JSON.stringify([{ provider: $("#provider-select").value, model }, ...extras.map(([provider, m]) => ({ provider, model: m }))]));
  fd.append("strict", $("#strict-input").checked ? "1" : "0");
  const btn = $("#submit-btn"); btn.disabled = true;
  const isMediaFile = S.src === "file" && S.file && /\.(mp3|m4a|wav|ogg|oga|opus|flac|aac|aiff|wma|mp4|webm|mov|mkv|m4v|avi|flv|3gp)$/i.test(S.file.name || "");
  btn.textContent = (S.src === "url" || isMediaFile) ? "解析 / 提取中…" : "解析中…";
  formMsg(
    S.src === "url"
      ? "正在解析网址（若为视频或播客，将自动提取字幕或调用云端转写，长访谈可能需要 30–120 秒，请勿关闭页面）…"
      : (isMediaFile ? "正在上传并转写音视频正文（长音频/视频可能需要 30–120 秒，请耐心等待）…" : "")
  );
  try {
    const res = await api("/api/analyze", { method: "POST", body: fd });
    formMsg("");
    await loadHistory();
    if ((res.job_ids || []).length > 1) go(`compare/${res.doc_hash}`);
    else await openJob(res.job_id);
  } catch (err) { formMsg(err.message, true); }
  finally { btn.textContent = "开始五阶剖析"; updateProviderNote(); }
}

// ------------------------------------------------------------------ 小工具
const splitKey = (k) => { const s = String(k || ""); const i = s.indexOf("|"); return i < 0 ? [s, ""] : [s.slice(0, i), s.slice(i + 1)]; };
const hkey = (p, m) => `${p}|${m || ""}`;
const fmtISO = (s) => (s ? new Date(s).toLocaleString("zh-CN", { month: "2-digit", day: "2-digit", hour: "2-digit", minute: "2-digit" }) : "");
const fmtFull = (t) => (t ? new Date(t * 1000).toLocaleString("zh-CN") : "");
const docHashOf = (job) => job?.document?.doc_hash || S.jobs.find((x) => x.id === job?.id)?.doc_hash || "";
const siblingsOf = (hash) => (hash ? S.jobs.filter((j) => j.doc_hash === hash) : []);
function go(hash) { if (location.hash === `#${hash}`) route(); else location.hash = hash; }
function toast(msg, ms = 5000) {
  let el = $("#toast");
  if (!el) { document.body.insertAdjacentHTML("beforeend", `<div id="toast" class="toast" role="status" aria-live="polite"></div>`); el = $("#toast"); }
  el.textContent = msg; el.classList.add("show");
  clearTimeout(toast._t); toast._t = setTimeout(() => el.classList.remove("show"), ms);
}
function downloadBlob(blob, name) {
  const a = document.createElement("a");
  a.href = URL.createObjectURL(blob); a.download = name; document.body.appendChild(a); a.click();
  setTimeout(() => { URL.revokeObjectURL(a.href); a.remove(); }, 1500);
}
async function busy(btn, text, fn) {
  const old = btn?.textContent;
  if (btn) { btn.disabled = true; btn.textContent = text; }
  try { return await fn(); } finally { if (btn) { btn.disabled = false; btn.textContent = old; } }
}

// ------------------------------------------------------------------ 模型状态（按需检测；从不自动调用）
function hsMeta(id) {
  return (S.config.health_statuses || []).find((s) => s.id === id) || { id, label: id || "未知", tone: "muted", hint: "" };
}
function hsChip(r, { brief = false } = {}) {
  const id = r?.status || "unchecked";
  const m = hsMeta(id);
  const code = !brief && r?.http_status ? ` · ${r.http_status}` : "";
  return `<span class="hs hs-${esc(m.tone)}" title="${esc(m.hint || "")}">${id === "checking" ? `<i class="spin"></i>` : ""}${esc(m.label)}${esc(code)}</span>`;
}
function healthOf(p, m) {
  const k = hkey(p, m);
  if (S.checking.has(k)) return { status: "checking" };
  const prov = providerById(p);
  if (prov && !prov.ready) return { status: "not_configured", detail: prov.error };
  return S.health[k] || { status: "unchecked" };
}
function renderHealthLine() {
  const el = $("#health-line");
  if (!el) return;
  const p = $("#provider-select").value;
  if (!p) { el.innerHTML = ""; return; }
  const m = chosenModel();
  const r = healthOf(p, m);
  el.innerHTML = `<span class="hl-k">模型状态</span>${hsChip(r)}${r.checked_at ? `<span class="muted">${esc(fmtISO(r.checked_at))}</span>` : ""}
    <span class="hl-act">${r.status !== "not_configured" ? `<button class="linkish" type="button" data-hcheck="${esc(hkey(p, m))}" ${r.status === "checking" ? "disabled" : ""} title="真实调用一次该模型，会消耗少量额度">检测</button>` : ""}
    <button class="linkish" type="button" id="open-health">全部模型 →</button></span>`;
  el.title = [hsMeta(r.status).hint, r.detail].filter(Boolean).join("\n");
}
function refreshHealthViews() { renderHealthLine(); renderCmpList(); if ($("#hdlg")?.open) renderHealthDlg(); }

async function checkModel(p, m) {
  const k = hkey(p, m);
  if (S.checking.has(k)) return;
  S.checking.add(k); refreshHealthViews();
  try {
    S.health[k] = await api("/api/health/check", { method: "POST", headers: { "content-type": "application/json" }, body: JSON.stringify({ provider: p, model: m }) });
  } catch (e) {
    S.health[k] = { provider: p, model: m, status: "unknown", detail: `检测请求本身失败：${e.message}`, checked_at: new Date().toISOString() };
  } finally { S.checking.delete(k); refreshHealthViews(); }
}

async function openHealth() {
  const dlg = $("#hdlg");
  $("#hdlg-body").innerHTML = `<p class="muted">读取中…</p>`;
  if (!dlg.open) dlg.showModal();
  try {
    const ov = await api("/api/health");
    S.hrows = ov.rows;
    ov.rows.forEach((r) => { if (r.result && r.result.status !== "unchecked" && !r.result.static) S.health[hkey(r.provider, r.model)] = r.result; });
  } catch (e) { $("#hdlg-body").innerHTML = `<div class="notice err">${esc(e.message)}</div>`; return; }
  renderHealthDlg();
}
function hrowResult(row) {
  const k = hkey(row.provider, row.model);
  if (S.checking.has(k)) return { status: "checking" };
  if (row.result?.static) return row.result;
  return S.health[k] || row.result || { status: "unchecked" };
}
const fmtMs = (ms) => (ms == null ? "—" : ms < 1000 ? `${ms} ms` : `${(ms / 1000).toFixed(1)} s`);

function renderHealthDlg() {
  const rows = S.hrows || [];
  const tally = new Map();
  rows.forEach((r) => { const s = hrowResult(r).status; tally.set(s, (tally.get(s) || 0) + 1); });
  const checkable = rows.filter((r) => !r.result?.static).length;
  const tax = (S.config.health_statuses || []).filter((s) => s.group);
  const groups = [...new Set(tax.map((s) => s.group))];
  const body = `
    <p class="hd-warn">⚠ 每次检测都会<b>真实调用一次</b>该模型（极小的结构化输出任务），消耗少量额度或订阅用量；程序<b>从不自动检测</b>。检测不重试，如实反映此刻的状态；“未配置”无需调用即可确定。</p>
    <div class="hd-sum">${[...tally.entries()].map(([s, n]) => `${hsChip({ status: s }, { brief: true })}<b>${n}</b>`).join("")}
      <button class="btn small" id="hcheck-all" type="button" ${S.hAll || !checkable ? "disabled" : ""}>${S.hAll ? "检测中…" : `检测全部（${checkable} 个）`}</button></div>
    <div class="tbl-wrap"><table class="htable"><thead><tr><th>服务商</th><th>模型</th><th>状态</th><th>HTTP</th><th>耗时</th><th>检测时间</th><th>说明</th><th></th></tr></thead><tbody>
    ${rows.map((row) => {
      const r = hrowResult(row);
      const m = hsMeta(r.status);
      const det = row.result?.static ? `<div>${esc(r.detail || "")}</div><div class="muted">${esc(m.hint || "")}</div>` : [
        r.reasons?.length ? `<ul class="hd-reasons">${r.reasons.map((x) => `<li>${esc(x)}</li>`).join("")}</ul>` : "",
        `<div class="muted">${esc(m.hint || "")}</div>`,
        r.detail ? `<details><summary>原始信息</summary><pre>${esc(r.detail)}</pre></details>` : "",
      ].join("");
      return `<tr><td>${esc(row.provider_label)}${row.cli ? ` <span class="chip">CLI</span>` : ""}</td>
        <td><code>${esc(modelLabel(row.model, row.cli))}</code>${r.resolved_model && r.resolved_model !== row.model ? `<div class="muted">实际：${esc(r.resolved_model)}</div>` : ""}</td>
        <td>${hsChip(r, { brief: true })}${m.transient ? `<div class="muted hd-tr">可能自行恢复</div>` : ""}</td>
        <td>${r.http_status ?? "—"}</td><td>${fmtMs(r.latency_ms)}</td><td>${esc(fmtISO(r.checked_at)) || "—"}</td>
        <td class="hd-det">${det}</td>
        <td>${row.result?.static ? "" : `<button class="btn ghost small" type="button" data-hcheck="${esc(hkey(row.provider, row.model))}" ${r.status === "checking" ? "disabled" : ""}>检测</button>`}</td></tr>`;
    }).join("") || `<tr><td colspan="8" class="muted">没有已启用的服务商。</td></tr>`}
    </tbody></table></div>
    <details class="hd-legend"><summary>状态标签说明：每次检测必定落在、且只落在其中一个</summary>
      <p class="muted">判定按固定顺序“先命中者胜”：① 程序在出错处已确知的类型（未配置 / 超时 / 网络 / 内容拦截 / 输出不合法）→ ② HTTP 状态码 + 错误信息关键词的特例（如 429 区分“限流”与“额度耗尽”，400 + API_KEY_INVALID 归为“认证失败”）→ ③ 纯状态码 → ④ 无状态码时按关键词 → ⑤ 都不命中为“未知错误”。成功的调用再按是否走降级路径 / 是否过慢，分为“正常”与“降级可用”。</p>
      <table class="htable legend"><thead><tr><th>分组</th><th>标签</th><th>含义与处理</th></tr></thead><tbody>
      ${groups.map((g) => tax.filter((s) => s.group === g).map((s, i) => `<tr>${i === 0 ? `<td rowspan="${tax.filter((x) => x.group === g).length}"><b>${esc(g)}</b></td>` : ""}<td>${hsChip({ status: s.id }, { brief: true })}${s.transient ? `<div class="muted hd-tr">可能自行恢复</div>` : ""}</td><td>${esc(s.hint)}</td></tr>`).join("")).join("")}
      </tbody></table>
      <p class="muted">界面状态（不是检测结果）：${hsChip({ status: "unchecked" })} 尚未检测；${hsChip({ status: "checking" })} 正在调用。</p>
    </details>`;
  $("#hdlg-body").innerHTML = body;
}

async function checkAllHealth() {
  const rows = (S.hrows || []).filter((r) => !r.result?.static);
  const pool = async (list, n) => {
    const q = [...list];
    await Promise.all(Array.from({ length: Math.min(n, q.length) }, async () => { while (q.length) { const r = q.shift(); await checkModel(r.provider, r.model); } }));
  };
  const byCli = {};
  rows.filter((r) => r.cli).forEach((r) => { (byCli[r.provider] ||= []).push(r); });
  S.hAll = true; renderHealthDlg();
  try { await Promise.all([pool(rows.filter((r) => !r.cli), 3), ...Object.values(byCli).map((l) => pool(l, 1))]); }
  finally { S.hAll = false; if ($("#hdlg").open) renderHealthDlg(); }
}

// ------------------------------------------------------------------ 多模型：表单中的附加模型
function readyCombos() {
  return (S.config.providers || []).filter((p) => p.ready)
    .flatMap((p) => (p.models || []).map((m) => ({ p: p.id, m, cli: p.cli, label: `${p.label} · ${modelLabel(m, p.cli)}` })));
}
function cmpExtras() {
  const prim = hkey($("#provider-select").value, chosenModel());
  const valid = new Set(readyCombos().map((c) => hkey(c.p, c.m)));
  return LS.get("cmpExtra", []).filter((k) => k !== prim && valid.has(k)).map(splitKey);
}
function renderCmpList() {
  const el = $("#cmp-list");
  if (!el) return;
  const prim = hkey($("#provider-select").value, chosenModel());
  const combos = readyCombos().filter((c) => hkey(c.p, c.m) !== prim);
  const chosen = new Set(LS.get("cmpExtra", []));
  $("#cmp-extra").classList.toggle("hidden", !combos.length);
  const picked = combos.filter((c) => chosen.has(hkey(c.p, c.m)));
  el.innerHTML = combos.map((c) => {
    const k = hkey(c.p, c.m);
    return `<label class="cmp-pick"><input type="checkbox" data-cmp="${esc(k)}" ${chosen.has(k) ? "checked" : ""}><span>${esc(c.label)}</span>${hsChip(healthOf(c.p, c.m), { brief: true })}</label>`;
  }).join("") + `<p class="muted cmp-tip">每个模型生成一条<b>独立记录</b>（同一原文指纹），完成后自动进入“对比”视图并排比较。多选一个模型就多一份调用费用${picked.some((c) => c.cli) ? "；CLI 模型按服务商串行执行，较慢" : ""}。</p>`;
  $("#cmp-count").textContent = picked.length ? `+${picked.length}` : "";
  $("#submit-btn").textContent = picked.length ? `开始五阶剖析（${picked.length + 1} 个模型对比）` : "开始五阶剖析";
}

// 记录缺原文（例如从不含原文的 Markdown / JSON 导入）时，先上传原文件或粘贴原文补全，再重新剖析
async function ensureSource(job) {
  const full = job.has_source === undefined ? await api(`/api/jobs/${job.id}`) : job;
  if (full.has_source) return full;
  const fd = await askDialog({
    title: "先补全这条记录的原文",
    body: `<p class="muted" style="font-size:12.5px">这条记录没有保存原文（通常是从<b>不含原文</b>的 Markdown / JSON 导入的，或导出时未登录管理员），所以无法直接用其他模型重新剖析。
      上传当初剖析的原文件，或粘贴原文；补全后原文会存入数据目录的原文库，以后同一原文的记录都能直接重新剖析。</p>
      <div class="field"><label>原文件（PDF / EPUB / DOCX / TXT / Markdown / HTML）</label><input type="file" name="file" accept=".pdf,.epub,.docx,.txt,.md,.markdown,.html,.htm"></div>
      <div class="field"><label>或粘贴原文</label><textarea name="text" rows="5" placeholder="粘贴全文…"></textarea></div>`,
    okText: "补全原文",
  });
  if (!fd) return null;
  const send = (force) => {
    const body = new FormData();
    const f = fd.get("file");
    if (f && f.size) body.append("file", f); else body.append("text", fd.get("text") || "");
    if (force) body.append("force", "1");
    return api(`/api/jobs/${job.id}/source`, { method: "POST", body });
  };
  try {
    await send(false);
  } catch (e) {
    if (e.status !== 409 || !e.data?.mismatch || !confirm(e.message)) { if (e.status !== 409) alert(e.message); return null; }
    await send(true);
  }
  const fresh = await api(`/api/jobs/${job.id}`);
  if (S.job?.id === job.id) S.job = fresh;
  return fresh;
}

async function rerunDialog(job) {
  job = await ensureSource(job);
  if (!job) return;
  const hash = docHashOf(job);
  const have = new Set(siblingsOf(hash).map((j) => hkey(j.provider, j.model)));
  const combos = readyCombos();
  if (!combos.length) { alert("服务端没有就绪的模型服务商。"); return; }
  const fd = await askDialog({
    title: "用其他模型重新剖析同一原文",
    body: `<p class="muted" style="font-size:12.5px">复用已保存的原文，不必重新上传。每个模型生成一条<b>独立记录</b>，与本记录按原文指纹归为一组，完成后在“对比”视图并排比较（不是版本迭代）。</p>
      <div class="cmp-picks">${combos.map((c) => {
        const k = hkey(c.p, c.m);
        return `<label class="cmp-pick"><input type="checkbox" name="t" value="${esc(k)}"><span>${esc(c.label)}${have.has(k) ? ` <span class="muted">（已有记录）</span>` : ""}</span>${hsChip(healthOf(c.p, c.m), { brief: true })}</label>`;
      }).join("")}</div>
      <label class="chk"><input type="checkbox" name="strict" value="1" ${job.options?.strict === false ? "" : "checked"}> 严格分阶：原文缺席的阶次直接标注，不强行分析</label>`,
    okText: "开始剖析",
  });
  if (!fd) return;
  const ts = fd.getAll("t");
  if (!ts.length) return;
  const res = await api(`/api/jobs/${job.id}/rerun`, {
    method: "POST", headers: { "content-type": "application/json" },
    body: JSON.stringify({ targets: ts.map(splitKey).map(([provider, model]) => ({ provider, model })), strict: fd.get("strict") === "1", max_rounds: Number(job.options?.max_rounds) || 0 }),
  });
  await loadHistory();
  go(`compare/${res.doc_hash}`);
}

async function resumeJob(jobOrId, { switchModel = false } = {}) {
  let job = typeof jobOrId === "string"
    ? (S.job?.id === jobOrId ? S.job : S.cmp?.jobs?.find((x) => x.id === jobOrId) || await api(`/api/jobs/${jobOrId}`))
    : jobOrId;
  if (!job) return;
  job = await ensureSource(job);
  if (!job) return;

  const payload = {};
  if (switchModel) {
    const combos = readyCombos();
    if (!combos.length) { alert("服务端没有就绪的模型服务商。"); return; }
    const curKey = hkey(job.options?.provider || "", job.options?.model === "default" ? "" : (job.options?.model || ""));
    const ri = job.resume_info || {};
    const fd = await askDialog({
      title: "从断点继续剖析 · 选择接力模型",
      body: `<p class="muted" style="font-size:12.5px">${esc(ri.summary || "已完成的摘要与阶次将被保留，只执行尚未完成的剩余步骤。")}</p>
        <p class="muted" style="font-size:12.5px">若原订阅 CLI 额度尚未恢复，可改选其他可用模型接力完成剩余步骤（切换记录会保存在运行日志中）。</p>
        <div class="cmp-picks">${combos.map((c, idx) => {
          const k = hkey(c.p, c.m);
          const isCur = k === curKey;
          const checked = isCur || (!combos.some((x) => hkey(x.p, x.m) === curKey) && idx === 0);
          return `<label class="cmp-pick"><input type="radio" name="t" value="${esc(k)}" ${checked ? "checked" : ""}><span>${esc(c.label)}${isCur ? ` <span class="muted">（原模型）</span>` : ""}</span>${hsChip(healthOf(c.p, c.m), { brief: true })}</label>`;
        }).join("")}</div>`,
      okText: "继续剖析",
    });
    if (!fd) return;
    const picked = fd.get("t");
    if (!picked) return;
    const [provider, model] = splitKey(picked);
    payload.provider = provider;
    payload.model = model;
  }

  const res = await api(`/api/jobs/${job.id}/resume`, {
    method: "POST",
    headers: { "content-type": "application/json" },
    body: JSON.stringify(payload),
  });
  toast(res.switched ? "已切换模型从断点继续剖析（保留全部已完成进度）。" : "已从上次中断处继续剖析（跳过已完成步骤）。");
  await loadHistory();
  if (S.view === "compare") {
    await loadCompare(false);
  } else {
    S.job = await api(`/api/jobs/${job.id}`);
    await renderJob(false);
    schedulePoll();
  }
}

// ------------------------------------------------------------------ 论文级深度改写对话框（单模型 / 多模型对比）
function _rwVersionNoteHtml(vers) {
  if (!vers.length) return "";
  const lastVer = Math.max(...vers.map((v) => v.version || 0));
  const nextVer = lastVer + 1;
  const range = vers.length > 1 ? `v${vers[0].version}–v${lastVer}` : `v${lastVer}`;
  return `<div class="rw-ver-note"><b>版本保留（不会覆盖旧版）：</b>当前已有 <b>${vers.length} 个改写版本</b>（${esc(range)}）。本次执行将生成独立的新版本 <b>v${nextVer}</b>，原有版本完整保留；完成后可随时在版本栏切换阅读，并对任意版本分别导出 Markdown / JSON / HTML / PDF / Word。</div>`;
}

async function openJobRewriteDialog(job) {
  if (!job) return;
  if (!job.has_source && !job.rewrite_eligibility?.is_book) {
    job = await ensureSource(job);
    if (!job) return;
  }
  const elig = job.rewrite_eligibility || {};
  if (!elig.eligible) {
    alert(elig.reason || "当前记录不满足深度改写条件。");
    return;
  }
  const existingVers = rewriteVersionsOf(job.rewrite);
  const nextVer = existingVers.length ? (Math.max(...existingVers.map((v) => v.version || 0)) + 1) : 1;

  // 构造可选执笔模型：原剖析模型排首位（默认推荐），同时允许切换到服务端任意已就绪模型
  const allReady = readyCombos();
  const readyMap = new Map(allReady.map((c) => [hkey(c.p, c.m), c]));
  const options = [];
  const seen = new Set();
  const origP = job.options?.provider || "";
  const origM = job.options?.model || "";
  const origK = hkey(origP, origM === "default" ? "" : origM);
  const origKRaw = hkey(origP, origM);
  const origMatched = readyMap.get(origK) || readyMap.get(origKRaw)
    || (providerById(origP)?.ready ? { p: origP, m: origM === "default" ? "" : origM, cli: isCliId(origP), label: cmpName(job) } : null);
  if (origMatched) {
    seen.add(hkey(origMatched.p, origMatched.m));
    options.push({ ...origMatched, tag: "原剖析模型 · 默认推荐" });
  }
  allReady.forEach((c) => {
    const k = hkey(c.p, c.m);
    if (!seen.has(k)) {
      seen.add(k);
      options.push({ ...c, tag: "其他就绪模型" });
    }
  });
  if (!options.length) { alert("服务端没有就绪的模型服务商，无法执行深度改写。"); return; }

  const latestVer = existingVers.length ? existingVers[existingVers.length - 1] : null;
  const prefProv = latestVer?.provider || origP;
  const prefMod = latestVer?.model || origM;
  const prefKey = prefProv ? hkey(prefProv, prefMod === "default" ? "" : prefMod) : "";
  const defaultIdx = Math.max(0, options.findIndex((o) => hkey(o.p, o.m) === prefKey));

  const fd = await askDialog({
    title: existingVers.length ? `重新改写 · 生成深度改写新版本 v${nextVer}` : "五阶内核深度改写（三阶段全量精写）",
    body: `<p class="muted" style="font-size:12.5px">采用<b>三阶段全量上下文精写引擎</b>：先通读完整原文与全部审计批判规划全覆盖篇章蓝图，再逐章独立满额精写，最后核验幕后审计台账与四阶自审——彻底告别局部改写与五阶八股，写出覆盖全篇广度与纵深的高势能新作。</p>
      ${_rwVersionNoteHtml(existingVers)}
      <div class="rw-dlg-meta">
        <div><span>审计档案来源</span><b>${esc(cmpName(job))}</b></div>
        <div><span>三阶段全量精写</span><span>① 全量清点原文版图与审计批判建蓝图 → ② 逐章满额精写（正文直接立言无答辩腔） → ③ 终稿摘要与幕后审计/四阶自审</span></div>
      </div>
      <div class="field"><label>选择执笔模型（默认原剖析模型，重新改写可自由更换执笔模型）</label>
        <div class="cmp-picks">${options.map((c, i) => {
          const k = hkey(c.p, c.m);
          return `<label class="cmp-pick"><input type="radio" name="t" value="${esc(k)}" ${i === defaultIdx ? "checked" : ""}><span>${esc(c.label)} <span class="muted">（${esc(c.tag)}）</span></span>${hsChip(healthOf(c.p, c.m), { brief: true })}</label>`;
        }).join("")}</div>
      </div>
      <div class="field"><label>改写侧重 / 特别指令（可选）</label>
        <textarea name="focus" rows="3" maxlength="1500" placeholder="例如：增强思辨锋芒与节奏势能；或聚焦重塑某一核心概念与现实结构张力（留空则由执笔模型紧扣体裁与全部审计约束自主组织）…">${esc(latestVer?.focus || job.rewrite?.focus || "")}</textarea>
      </div>`,
    okText: existingVers.length ? `生成新版本 v${nextVer}` : "开始全量深度改写",
  });
  if (!fd) return;
  const picked = fd.get("t");
  const [provider, model] = picked ? splitKey(picked) : ["", ""];
  const focus = String(fd.get("focus") || "").trim();
  await api(`/api/jobs/${job.id}/rewrite`, {
    method: "POST",
    headers: { "content-type": "application/json" },
    body: JSON.stringify({ provider, model, focus }),
  });
  S.job = await api(`/api/jobs/${job.id}`);
  S.tab = "rewrite";
  S.rwVer = null;
  await renderJob(false);
  toast(existingVers.length ? `已提交新版本 v${nextVer} 全量改写任务（原有版本完整保留）…` : "已提交三阶段全量深度改写任务…");
  schedulePoll();
}

async function openCompareRewriteDialog(jobs, rwInfo) {
  const elig = rwInfo?.eligibility || {};
  if (!elig.eligible) {
    alert(elig.reason || "当前对比组不满足跨模型深度改写条件。");
    return;
  }
  const doneJobs = jobs.filter((j) => j.status === "done" && j.synthesis);
  const existingVers = rewriteVersionsOf(rwInfo?.rewrite);
  const nextVer = existingVers.length ? (Math.max(...existingVers.map((v) => v.version || 0)) + 1) : 1;
  const allReady = readyCombos();
  const readyMap = new Map(allReady.map((c) => [hkey(c.p, c.m), c]));
  const options = [];
  const seen = new Set();
  doneJobs.forEach((j, idx) => {
    const p = j.options?.provider || "";
    const m = j.options?.model || "default";
    const k = hkey(p, m === "default" ? "" : m);
    const kRaw = hkey(p, m);
    const matched = readyMap.get(k) || readyMap.get(kRaw) || (providerById(p)?.ready ? { p, m, cli: isCliId(p), label: cmpName(j) } : null);
    if (matched && !seen.has(hkey(matched.p, matched.m))) {
      seen.add(hkey(matched.p, matched.m));
      options.push({ ...matched, tag: `参与对比模型 ${LETTERS[jobs.indexOf(j)] ?? idx}` });
    }
  });
  allReady.forEach((c) => {
    const k = hkey(c.p, c.m);
    if (!seen.has(k)) {
      seen.add(k);
      options.push({ ...c, tag: "其他就绪模型" });
    }
  });
  if (!options.length) { alert("服务端没有就绪的模型服务商，无法执行跨模型改写。"); return; }

  const latestVer = existingVers.length ? existingVers[existingVers.length - 1] : null;
  const prevProv = latestVer?.provider || rwInfo?.rewrite?.provider || "";
  const prevMod = latestVer?.model || rwInfo?.rewrite?.model || "";
  const prevKey = prevProv ? hkey(prevProv, prevMod === "default" ? "" : prevMod) : "";
  const defaultIdx = Math.max(0, options.findIndex((o) => hkey(o.p, o.m) === prevKey));

  const fd = await askDialog({
    title: existingVers.length ? `重新改写 · 生成跨模型新版本 v${nextVer}` : "跨模型辩证深度改写（三阶段全量精写）",
    body: `<p class="muted" style="font-size:12.5px">采用<b>三阶段全量上下文精写引擎</b>：将 <b>${doneJobs.length} 个对比模型</b>的全部共识、分歧与完整原文通盘熔铸为全覆盖蓝图，再逐章独立满额深写，最后核验审计兑现与四阶自审（正文不写裁判报告腔，分歧裁决归档于文后手记）。</p>
      ${_rwVersionNoteHtml(existingVers)}
      <div class="rw-dlg-meta">
        <div><span>综合范围</span><span>${doneJobs.map((j) => `<b class="cmp-l">${LETTERS[jobs.indexOf(j)]}</b> ${esc(cmpName(j))}`).join("　")}</span></div>
        <div><span>三阶段全量精写</span><span>① 全量原文与多模型分歧裁决建蓝图 → ② 逐章满额深写（体裁本位、广度无遗） → ③ 终稿摘要与幕后审计/四阶自审</span></div>
      </div>
      <div class="field"><label>选择执笔模型（负责熔铸多模型洞见并独立成文，可换模型生成新版本）</label>
        <div class="cmp-picks">${options.map((c, i) => {
          const k = hkey(c.p, c.m);
          return `<label class="cmp-pick"><input type="radio" name="t" value="${esc(k)}" ${i === defaultIdx ? "checked" : ""}><span>${esc(c.label)} <span class="muted">（${esc(c.tag)}）</span></span>${hsChip(healthOf(c.p, c.m), { brief: true })}</label>`;
        }).join("")}</div>
      </div>
      <div class="field"><label>改写侧重 / 特别指令（可选）</label>
        <textarea name="focus" rows="3" maxlength="1500" placeholder="例如：重点深化模型 A 与模型 B 分歧处的深层张力；或强化该体裁的思想锋芒与节奏势能（留空则自动综合全部分析与分歧）…">${esc(latestVer?.focus || rwInfo?.rewrite?.focus || "")}</textarea>
      </div>`,
    okText: existingVers.length ? `生成新版本 v${nextVer}` : "开始跨模型全量改写",
  });
  if (!fd) return;
  const picked = fd.get("t");
  const [provider, model] = picked ? splitKey(picked) : ["", ""];
  const focus = String(fd.get("focus") || "").trim();
  await api("/api/compare/rewrite", {
    method: "POST",
    headers: { "content-type": "application/json" },
    body: JSON.stringify({ ids: jobs.map((j) => j.id), provider, model, focus }),
  });
  if (S.cmp) S.cmp.rwVer = null;
  await loadCompare(false);
  toast(existingVers.length ? `已提交跨模型新版本 v${nextVer} 全量改写任务（原有版本完整保留）…` : "已提交跨模型三阶段全量深度改写任务…");
  $("#cmp-rewrite-sec")?.scrollIntoView({ behavior: "smooth", block: "start" });
}

async function deleteJobRewrite(job, { version = null } = {}) {
  if (!job?.rewrite) return;
  const all = rewriteVersionsOf(job.rewrite);
  const msg = version != null
    ? `确定要删除当前改写版本 v${version} 吗？其余 ${Math.max(0, all.length - 1)} 个版本将完整保留，删除后不可恢复。`
    : (all.length > 1
      ? `确定要彻底清空全部 ${all.length} 个深度改写版本吗？清空后不可恢复。`
      : "确定要删除这条深度改写记录吗？删除后不可恢复。");
  if (!confirm(msg)) return;
  const url = version != null
    ? `/api/jobs/${job.id}/rewrite?version=${encodeURIComponent(version)}`
    : `/api/jobs/${job.id}/rewrite`;
  await api(url, { method: "DELETE" });
  S.job = await api(`/api/jobs/${job.id}`);
  S.rwVer = null;
  if (!canShowJobRewriteTab(S.job) && S.tab === "rewrite") S.tab = "synth";
  await renderJob(false);
  toast(version != null ? `已删除深度改写版本 v${version}。` : (all.length > 1 ? `已清空全部 ${all.length} 个深度改写版本。` : "已删除深度改写。"));
}

async function deleteCompareRewrite(jobs, rwInfo, { version = null } = {}) {
  if (!jobs?.length || !rwInfo?.rewrite) return;
  const all = rewriteVersionsOf(rwInfo.rewrite);
  const msg = version != null
    ? `确定要删除当前跨模型改写版本 v${version} 吗？其余 ${Math.max(0, all.length - 1)} 个版本将完整保留，删除后不可恢复。`
    : (all.length > 1
      ? `确定要彻底清空全部 ${all.length} 个跨模型深度改写版本吗？清空后不可恢复。`
      : "确定要删除这条跨模型深度改写记录吗？删除后不可恢复。");
  if (!confirm(msg)) return;
  const idsQ = encodeURIComponent(jobs.map((j) => j.id).join(","));
  const keyQ = rwInfo.compare_key ? `&compare_key=${encodeURIComponent(rwInfo.compare_key)}` : "";
  const verQ = version != null ? `&version=${encodeURIComponent(version)}` : "";
  await api(`/api/compare/rewrite?ids=${idsQ}${keyQ}${verQ}`, { method: "DELETE" });
  if (S.cmp) {
    S.cmp.rwVer = null;
    S.cmp.sig = "";
  }
  await loadCompare(false);
  toast(version != null ? `已删除跨模型改写版本 v${version}。` : (all.length > 1 ? `已清空全部 ${all.length} 个跨模型改写版本。` : "已删除跨模型深度改写。"));
}

// ------------------------------------------------------------------ 多模型对比视图
const LETTERS = "ABCDEFGHIJKL";
const cmpName = (j) => { const p = j.options?.provider; return `${providerLabel(p)} · ${modelLabel(j.options?.model, isCliId(p))}`; };
const compareTitle = (jobs) => {
  const first = jobs[0] || {};
  const d = first.document || {};
  return first.library?.title || first.orders?.["0"]?.current?.title || d.title || "多模型对比";
};
function scoreOf(job, l) {
  const o0 = job.orders?.["0"]?.current || {};
  if (l === 0) return o0.classification_confidence;
  const slot = job.orders?.[String(l)];
  if (!slot) return undefined;
  if (slot.skipped && !slot.current) return 0;
  return slot.current?.text_engagement?.score ?? o0.order_profile?.[`o${l}`]?.score;
}
const tok = (n) => (n ? (n >= 10000 ? `${(n / 1000).toFixed(1)}k` : String(n)) : "0");
const fmtDur = (s) => (s < 60 ? `${Math.round(s)} 秒` : s < 3600 ? `${Math.floor(s / 60)} 分 ${Math.round(s % 60)} 秒` : `${(s / 3600).toFixed(1)} 小时`);

async function openCompare(rawSpec) {
  clearTimeout(S.poll);
  const seq = ++S.navSeq;
  const spec = String(rawSpec || "").split("?")[0].replace(/\/+$/, "").trim();
  S.view = "compare";
  S.job = null;
  const cmp = { spec, ids: [], sig: "", jobs: [], rwInfo: null, rwVer: null };
  S.cmp = cmp;
  renderHistory();
  if (!spec) {
    $("#main").innerHTML = `<div class="notice err">对比链接缺少原文指纹或记录标识。<a href="#library" style="margin-left:6px">回到资料库</a></div>`;
    return;
  }
  // 立即切换为加载态，避免网络请求期间页面仍停留在旧视图导致二次误点
  $("#main").innerHTML = `<div class="notice">正在加载多模型对比记录…</div>`;

  let ids = [];
  let histOk = true;
  if (spec.startsWith("ids:")) {
    ids = spec.slice(4).split(",").map((x) => x.trim()).filter(Boolean);
  } else {
    ids = siblingsOf(spec).sort((a, b) => a.created_at - b.created_at).map((j) => j.id);
    // 列表未就绪、为空或少于 2 条时主动向服务端刷新一次，避免缓存未同步/瞬时波动误报“可能已被删除”
    if (!S.jobsLoaded || ids.length < 2) {
      histOk = await loadHistory({ force: true });
      if (S.navSeq !== seq || S.cmp !== cmp || S.view !== "compare") return;
      ids = siblingsOf(spec).sort((a, b) => a.created_at - b.created_at).map((j) => j.id);
    }
  }
  cmp.ids = ids;
  if (!ids.length) {
    const msg = histOk
      ? "没有找到可对比的记录（可能已被删除或当前访客身份不可见）。"
      : "加载对比记录列表失败（网络或服务暂时波动）。";
    $("#main").innerHTML = `<div class="notice err">${msg}<button class="btn ghost small" id="cmp-retry-btn" type="button" style="margin-left:10px">↻ 重试</button><a href="#library" style="margin-left:8px">回到资料库</a></div>`;
    return;
  }
  await loadCompare(true);
}

async function _fetchJobWithRetry(id) {
  for (let attempt = 0; attempt < 2; attempt++) {
    try {
      return await api(`/api/jobs/${id}`);
    } catch (e) {
      // 404/401/403 明确不可见或不存在，不重试；其余瞬时网络/5xx 波动自动重试一次
      if (e?.status && [400, 401, 403, 404].includes(e.status)) return null;
      if (attempt === 0) await new Promise((r) => setTimeout(r, 400));
    }
  }
  return null;
}

async function loadCompare(first) {
  const cmp = S.cmp;
  if (!cmp || !cmp.ids?.length) return;
  const jobs = (await Promise.all(cmp.ids.map(_fetchJobWithRetry))).filter(Boolean)
    .sort((a, b) => a.created_at - b.created_at);
  if (S.cmp !== cmp || S.view !== "compare") return;
  if (!jobs.length) {
    $("#main").innerHTML = `<div class="notice err">未能加载到可对比的记录（网络波动或记录已被删除）。<button class="btn ghost small" id="cmp-retry-btn" type="button" style="margin-left:10px">↻ 重试</button><a href="#library" style="margin-left:8px">回到资料库</a></div>`;
    return;
  }
  const liveIds = jobs.map((j) => j.id).join(",");
  const rwInfo = liveIds
    ? await api(`/api/compare/rewrite?ids=${encodeURIComponent(liveIds)}`).catch(() => null)
    : null;
  if (S.cmp !== cmp || S.view !== "compare") return;
  const prevRwStatus = cmp.rwInfo?.rewrite?.status;
  cmp.jobs = jobs;
  cmp.rwInfo = rwInfo;
  const rw = rwInfo?.rewrite;
  if (["queued", "running"].includes(prevRwStatus) && rw?.status === "done") {
    cmp.rwVer = null;
    toast("跨模型辩证深度改写已完成。");
  }
  const sig = `${jobs.map((j) => `${j.id}:${j.updated_at}`).join(",")}|${rw?.status || ""}:${rw?.stage || ""}:${rw?.versions?.length || 0}:${rw?.updated_at || ""}:${cmp.rwVer ?? "latest"}:${rwInfo?.eligibility?.eligible ? 1 : 0}`;
  if (sig !== cmp.sig) {
    cmp.sig = sig;
    const y = window.scrollY;
    $("#main").innerHTML = renderCompare(jobs, rwInfo);
    runMermaid($("#main"));
    if (first) window.scrollTo(0, 0); else window.scrollTo(0, y);
  }
  const live = jobs.some((j) => ["queued", "running"].includes(j.status)) || ["queued", "running"].includes(rw?.status);
  if (live) S.poll = setTimeout(() => { if (S.cmp === cmp && S.view === "compare") loadCompare(false); }, 3000);
  else if (!first) loadHistory();
}

function countBy(arr) { const m = new Map(); arr.forEach((x) => m.set(x, (m.get(x) || 0) + 1)); return m; }

function compareFindings(jobs) {
  const done = jobs.filter((j) => j.orders?.["0"]);
  if (done.length < 2) return `<p class="muted">至少两个模型完成零阶后才能比较一致与分歧。</p>`;
  const agree = []; const differ = [];
  const name = (j) => `<b class="cmp-l">${LETTERS[jobs.indexOf(j)]}</b>`;
  const o0 = (j) => j.orders["0"].current || {};
  const facet = (label, f) => {
    const vals = done.map((j) => [j, f(j)]).filter(([, v]) => v);
    if (vals.length < 2) return;
    const c = countBy(vals.map(([, v]) => v));
    if (c.size === 1) agree.push(`${label}：<b>${esc(vals[0][1])}</b>`);
    else differ.push(`${label}：${vals.map(([j, v]) => `${name(j)} ${esc(v)}`).join("；")}`);
  };
  facet("主导阶次", (j) => (o0(j).dominant_orders || []).slice().sort().map((o) => `${CN_NUM[o]}阶`).join("+"));
  facet("体裁（媒介）", (j) => o0(j).medium);
  facet("Adler 大类", (j) => o0(j).adler_kind);
  facet("首要学科", (j) => (o0(j).genres || []).slice().sort((a, b) => (b.weight || 0) - (a.weight || 0))[0]?.genre);
  [1, 2, 3, 4].forEach((l) => {
    const vals = done.map((j) => [j, presenceOf(j, l)]).filter(([, v]) => v);
    if (vals.length >= 2) {
      const c = countBy(vals.map(([, v]) => v));
      if (c.size === 1) agree.push(`${CN_NUM[l]}阶在场判定：${presBadge(vals[0][1])}`);
      else differ.push(`${CN_NUM[l]}阶在场判定不一致：${vals.map(([j, v]) => `${name(j)} ${presBadge(v)}`).join(" ")}——回到原文核对该阶的引文依据（见下方并排）。`);
    }
    const sc = done.map((j) => [j, scoreOf(j, l)]).filter(([, v]) => typeof v === "number");
    if (sc.length >= 2) {
      const vs = sc.map(([, v]) => v); const spread = Math.max(...vs) - Math.min(...vs);
      if (spread > 0.3) differ.push(`${CN_NUM[l]}阶强度分差 ${spread.toFixed(2)}：${sc.map(([j, v]) => `${name(j)} ${pct(v)}%`).join("；")}`);
    }
  });
  return `<div class="cmp-find"><div class="card agree"><h6>✓ 共识（多个模型独立得出，较可靠）</h6>${agree.length ? `<ul>${agree.map((x) => `<li>${x}</li>`).join("")}</ul>` : `<p class="muted">没有完全一致的判定。</p>`}</div>
    <div class="card differ"><h6>≠ 分歧（最值得回到原文核对之处）</h6>${differ.length ? `<ul>${differ.map((x) => `<li>${x}</li>`).join("")}</ul>` : `<p class="muted">主要判定没有分歧。</p>`}</div></div>`;
}

function renderCompareParts(jobs, { exp = false } = {}) {
  const n = jobs.length;
  const cols = `style="--n:${n}"`;
  const colHead = `<div class="cmp-corner"></div>${jobs.map((j, i) => `<div class="cmp-colh"><b class="cmp-l">${LETTERS[i]}</b>${esc(cmpName(j))}</div>`).join("")}`;

  const cards = jobs.map((j, i) => {
    const u = j.usage || {};
    const running = ["queued", "running"].includes(j.status);
    const dur = j.updated_at && j.created_at ? fmtDur(j.updated_at - j.created_at) : "—";
    const conv = (j.rounds || []).some((r) => r.converged);
    const cost = u.cost_usd != null ? ` · $${Number(u.cost_usd).toFixed(4)}` : u.equiv_cost_usd ? ` · 折合 $${Number(u.equiv_cost_usd).toFixed(4)}` : "";
    return `<div class="card cmp-card"><div class="ttl"><b class="cmp-l">${LETTERS[i]}</b>${esc(cmpName(j))}</div>
      <div class="row"><span>状态</span><i class="dot ${esc(j.status)}"></i> ${esc(STATUS[j.status] || j.status)}${running ? ` ${pct(j.progress)}% · ${esc(j.stage || "")}` : ""} ${j.error_kind ? hsChip({ status: j.error_kind, http_status: j.error_status }) : ""}</div>
      ${j.status === "error" && j.error ? `<div class="row err-text">${esc(j.error).slice(0, 200)}</div>` : ""}
      <div class="row"><span>${running ? "已运行" : "耗时"}</span>${dur}</div>
      <div class="row"><span>调用 / 令牌</span>${u.calls || 0} 次 · 入 ${tok(u.input_tokens)} / 出 ${tok(u.output_tokens)}${cost}</div>
      <div class="row"><span>反身审计</span>${(j.rounds || []).length} 轮${conv ? " · 已收敛" : ""}</div>
      <div class="row"><span>严格分阶</span>${j.options?.strict === false ? "关" : "开"}</div>
      ${exp ? "" : `<div class="cmp-card-act">
        <button class="linkish" type="button" data-job="${esc(j.id)}">打开完整报告 →</button>
        ${j.status === "error" && !j.example && isAdmin() ? `<button class="btn small" type="button" data-resume="${esc(j.id)}">▶ 继续</button>
        <button class="btn ghost small" type="button" data-resume-switch="${esc(j.id)}">换模型</button>` : ""}
      </div>`}</div>`;
  }).join("");

  const verdicts = jobs.map((j) => {
    const v = j.synthesis?.order_structure_verdict || j.orders?.["0"]?.current?.order_structure;
    return `<div class="cmp-cell">${v ? esc(v) : `<span class="muted">${j.orders?.["0"] ? "（无结构判定：旧版记录）" : "尚未完成零阶"}</span>`}</div>`;
  }).join("");

  const matrix = [0, 1, 2, 3, 4].map((l) => {
    const pres = l > 0 ? jobs.map((j) => presenceOf(j, l)).filter(Boolean) : [];
    const scores = jobs.map((j) => scoreOf(j, l)).filter((x) => typeof x === "number");
    const spread = scores.length > 1 ? Math.max(...scores) - Math.min(...scores) : 0;
    const pc = countBy(pres);
    const diverge = pc.size > 1 || spread > 0.3;
    const cells = jobs.map((j) => {
      if (!j.orders?.[String(l)]) return `<div class="cmp-cell muted">—</div>`;
      const pr = l > 0 ? presenceOf(j, l) : null;
      const sc = scoreOf(j, l);
      const sub = l === 0 ? `<div class="muted">${esc(j.orders["0"].current?.medium || "")}</div>` : "";
      return `<div class="cmp-cell">${pr ? presBadge(pr) : ""} ${pr === "缺席" ? "" : typeof sc === "number" ? mini(sc, COLORS[l]) : ""}${sub}</div>`;
    }).join("");
    const cons = scores.length < 2 ? `<span class="muted">—</span>`
      : `${l > 0 && pres.length ? (pc.size === 1 ? `一致：${esc(pres[0])}` : `分歧：${[...pc.entries()].map(([k, c]) => `${esc(k)}×${c}`).join(" / ")}`) : ""}<div class="muted">分差 ${spread.toFixed(2)}</div>`;
    return `<div class="cmp-rowh" style="--c:${COLORS[l]}">${CN_NUM[l]}阶 · ${esc(S.orders[l]?.name || "")}</div>${cells}<div class="cmp-cons ${diverge ? "diverge" : ""}">${diverge ? "≠ " : "✓ "}${cons}</div>`;
  }).join("");

  const perOrder = [0, 1, 2, 3, 4].map((l) => {
    const cells = jobs.map((j) => {
      const slot = j.orders?.[String(l)];
      if (!slot) return `<div class="cmp-cell muted">${j.status === "error" ? "任务中断，本阶未生成" : "本阶尚未完成"}</div>`;
      if (slot.skipped && !slot.current) {
        return `<div class="cmp-cell absent-mini"><b>○ 原文缺席</b>（未调用模型）${slot.skipped.reason ? `<p>${esc(slot.skipped.reason)}</p>` : ""}${quoteList(slot.skipped.quotes)}</div>`;
      }
      const out = slot.current || {};
      if (l === 0) {
        return `<div class="cmp-cell"><p>${esc(out.thesis || "")}</p><div class="chips">${[out.medium, out.adler_kind].filter(Boolean).map((c) => `<span class="chip">${esc(c)}</span>`).join("")}${(out.genres || []).map((g) => `<span class="chip w">${esc(g.genre)} ${pct(g.weight)}%</span>`).join("")}</div></div>`;
      }
      const p = out.presence;
      return `<div class="cmp-cell">${p?.level ? `<div>${presBadge(p.level)}</div>` : ""}<p>${esc(out.summary || "")}</p>${p?.basis ? `<p class="muted">在场依据：${esc(p.basis)}</p>` : ""}${!isEmpty(out.analyst_extensions) ? `<p class="ext-note">另有分析者扩展 ${out.analyst_extensions.length || ""} 项（非原文，见完整报告）</p>` : ""}</div>`;
    }).join("");
    return `<div class="cmp-rowh" style="--c:${COLORS[l]}">${CN_NUM[l]}阶 · ${esc(S.orders[l]?.name || "")}</div>${cells}`;
  }).join("");

  const execs = jobs.map((j) => `<div class="cmp-cell">${j.synthesis?.executive_summary ? esc(j.synthesis.executive_summary) : `<span class="muted">${j.status === "error" ? "中断，未生成综合" : "综合尚未生成"}</span>`}</div>`).join("");

  return { cols, colHead, cards, verdicts, matrix, perOrder, execs };
}

function renderCompare(jobs, rwInfo = null) {
  const n = jobs.length;
  const first = jobs[0] || {};
  const d = first.document || {};
  const hash = docHashOf(first);
  const sameDoc = jobs.every((j) => docHashOf(j) === hash);
  const title = compareTitle(jobs);
  const qIds = encodeURIComponent(jobs.map((j) => j.id).join(","));
  const anyRunning = jobs.some((j) => ["queued", "running"].includes(j.status));
  const elig = rwInfo?.eligibility || null;
  const rw = rwInfo?.rewrite || null;
  const rwLive = ["queued", "running"].includes(rw?.status);
  const rwDone = rw?.status === "done" || rewriteVersionsOf(rw).length > 0;

  const { cols, colHead, cards, verdicts, matrix, perOrder, execs } = renderCompareParts(jobs, { exp: false });

  const rwSec = rw ? `<section class="sec cmp-rw-sec" id="cmp-rewrite-sec"><h4>跨模型辩证深度改写</h4>${renderRewriteBlock(rw, {
    mode: "compare",
    origTitle: title,
    canManage: isAdmin(),
    verIdx: S.cmp?.rwVer,
    mdBase: `/api/compare/rewrite/markdown?ids=${qIds}`,
    jsonBase: `/api/compare/rewrite/json?ids=${qIds}`,
    elig,
  })}</section>` : "";

  return `<section class="cmp">
    <header class="lib-head">
      <div><div class="kicker">多模型对比 · ${n} 个模型</div><h1 class="rep-title">${esc(title)}</h1>
        <div class="chips">${hash ? `<span class="chip" title="原文规范化后的 SHA-256 前 16 位">原文指纹 ${esc(hash)}</span>` : ""}${d.char_count ? `<span class="chip">${d.char_count.toLocaleString()} 字符</span>` : ""}${d.media_type ? `<span class="chip">${esc(d.media_type)}</span>` : ""}</div></div>
      <div class="toolbar">
        <a class="btn ghost small" href="/api/compare/markdown?ids=${qIds}${canSource() ? "&text=1" : ""}" id="cmp-dl-md" title="导出完整多模型对比 Markdown 报告（含一致与分歧、五阶矩阵、各阶并排与跨模型改写）">导出 Markdown</a>
        <a class="btn ghost small" href="/api/compare/json?ids=${qIds}${canSource() ? "&text=1" : ""}" id="cmp-dl-json" title="导出多模型对比完整结构化 JSON">导出 JSON</a>
        ${!anyRunning ? `<button class="btn ghost small" id="cmp-exp-html" type="button" title="单文件、离线可读的多模型对比 HTML 报告">导出 HTML</button>
        <button class="btn ghost small" id="cmp-exp-pdf" type="button" title="A4 排版的多模型对比 PDF 报告">导出 PDF</button>
        <button class="btn ghost small" id="cmp-exp-docx" type="button" title="A4 精排多模型对比 Word (.docx)（3 个及以上模型自动采用横向节展示宽矩阵），纯程序排版不耗额度">导出 Word</button>` : ""}
        ${isAdmin() && elig?.eligible ? `<button class="btn small rw-accent" id="cmp-rewrite-btn" type="button" title="综合多个对比模型的共识、分歧与反身批判，对论文进行超越原框架的深度改写">${rwLive ? "⏳ 跨模型改写中…" : rwDone ? "✦ 查看跨模型改写" : "✦ 跨模型深度改写"}</button>` : ""}
        ${isAdmin() ? `<button class="btn ghost small" id="cmp-rerun" type="button">＋ 再加模型剖析</button>` : ""}
        <a class="btn ghost small" href="#library">资料库</a>
      </div>
    </header>
    ${sameDoc ? "" : `<div class="notice err">所选记录不是同一份原文（原文指纹不同），下面的比较只能作参考。</div>`}
    <div class="notice cmp-why"><b>为什么是“并排对比”，而不是“版本迭代”？</b>
      同一原文交给不同模型，得到的是<b>相互独立的观察</b>：彼此没有先后、没有修订关系，谁也不是谁的下一版，把它们排成 v1→v2 会伪造出一条并不存在的进化线。
      本程序里的“版本”只留给<b>同一次剖析内部</b>由第四阶反身审计回写形成的修订（时间轴）。所以每个模型各存一条记录、按原文指纹归为一组，在这里并排比较：
      多个模型独立得出的一致判定更可靠；分歧之处，正是最值得回到原文核对的地方。</div>
    <div class="cmp-cards" ${cols}>${cards}</div>
    ${section("一致与分歧", compareFindings(jobs))}
    ${section("阶次结构判定", `<div class="cmp-scroll"><div class="cmp-grid nocons" ${cols}>${colHead}<div class="cmp-rowh">结构</div>${verdicts}</div></div>`)}
    ${section("五阶在场与强度矩阵", `<div class="cmp-scroll"><div class="cmp-grid" ${cols}>${colHead}<div class="cmp-colh">共识</div>${matrix}</div></div><p class="muted cmp-tip">● 显性 ◐ 隐性 ○ 原文缺席；条长为文本在该阶的运作强度（零阶为分类置信度）。在场判定不一致或分差 &gt; 0.30 的行标为分歧。</p>`)}
    ${section("各阶要点并排", `<div class="cmp-scroll"><div class="cmp-grid nocons" ${cols}>${colHead}${perOrder}</div></div>`)}
    ${section("综合摘要并排", `<div class="cmp-scroll"><div class="cmp-grid nocons" ${cols}>${colHead}<div class="cmp-rowh">摘要</div>${execs}</div></div>`)}
    ${rwSec}
  </section>`;
}

// ------------------------------------------------------------------ 导出 HTML / PDF
const EXPORT_CSS = `
html, body { height: auto; background: #fff; }
body { background: #fff; font-size: 14.5px; }
body::before { display: none !important; content: none !important; }
.x-doc { max-width: 980px; margin: 0 auto; padding: 40px 44px 60px; position: relative; z-index: 1; }
.x-doc.x-cmp { max-width: 1120px; }
.pane { animation: none !important; padding-top: 6px; max-width: none; }
.source-text { max-height: none !important; overflow: visible !important; box-shadow: none; border: 1px solid var(--rule); }
.x-head { display: grid; grid-template-columns: minmax(0, 1fr) 300px; gap: 28px; align-items: start; }
.x-head.x-cmp-head { grid-template-columns: 1fr; }
.x-meta { font-size: 12.5px; margin-top: 12px; }
.x-toc { margin: 26px 0 6px; padding: 14px 18px; border: 1px solid var(--rule); border-radius: 10px; font-size: 13.5px; background: var(--card); }
.x-toc ol { columns: 2; margin: 6px 0 0; padding-left: 22px; }
.x-toc a { color: var(--ink); text-decoration: none; }
.x-sec { margin-top: 42px; }
.x-h { font-family: var(--serif); font-size: 22px; margin: 0 0 4px; padding-bottom: 6px; border-bottom: 2px solid var(--c, var(--ink)); }
.x-hist { margin-top: 30px; padding-top: 4px; border-top: 1px dashed var(--rule); }
.x-h3 { font-family: var(--serif); font-size: 16px; color: var(--ink-2); }
.x-ver { margin: 14px 0 24px; padding-left: 14px; border-left: 3px solid var(--rule); }
.x-ver-h { font-weight: 600; color: var(--c); font-size: 13.5px; }
.x-ver .order-banner { display: none; }
.x-events { font-family: var(--mono); font-size: 11.5px; white-space: pre-wrap; line-height: 1.6; }
.x-events .err { color: hsl(0 50% 38%); }
.x-events .warn { color: hsl(30 60% 35%); }
.x-foot { margin-top: 48px; padding-top: 12px; border-top: 1px solid var(--rule); font-size: 11.5px; color: var(--ink-3); }
.diagram svg { max-width: 100%; height: auto; }
.versions, .toolbar, .tabs, .rw-bar, .cmp-card-act { display: none !important; }
.step { cursor: default; } .step:hover { transform: none; }
@page { size: A4; margin: 16mm 14mm 18mm; }
@media print {
  html, body { font-size: 12.5px; }
  .x-doc, .x-doc.x-cmp { max-width: none; padding: 0; }
  .x-head { grid-template-columns: 1fr; }
  .x-sec.order, #x-rounds, #x-rewrite, #x-src, #x-events { break-before: page; }
  .x-h, .sec h4, .x-h3, .x-ver-h, .rw-ch-head { break-after: avoid; }
  .card, .mrow, .diagram, .dir, blockquote, .presbox, .absent-card, .revnote, tr, .step, .tl, .structure, .rw-hero, .rw-thesis, .rw-abstract, .rw-check { break-inside: avoid; }
  thead { display: table-header-group; }
  .tbl-wrap, .cmp-scroll { overflow: visible !important; }
  .cmp-grid { min-width: 0 !important; width: 100%; grid-template-columns: 78px repeat(var(--n), minmax(0, 1fr)) 106px !important; font-size: 11px; }
  .cmp-grid.nocons { grid-template-columns: 78px repeat(var(--n), minmax(0, 1fr)) !important; }
  .cmp-grid > div { padding: 6px 8px; overflow-wrap: anywhere; }
  .cmp-cards { grid-template-columns: repeat(2, minmax(0, 1fr)); }
  .cmp-find, .rw-self { grid-template-columns: 1fr; }
  .card, .mrow, .diagram, .source-text, .step, .rw-hero, .rw-abstract, .rw-manuscript { box-shadow: none !important; border: 1px solid var(--rule); }
  .mrow { grid-template-columns: 96px 120px 1fr; }
  .kv { grid-template-columns: 110px minmax(0, 1fr); }
  .ladder, .x-toc, .order-banner { break-inside: avoid; }
  * { -webkit-print-color-adjust: exact; print-color-adjust: exact; }
  a { color: inherit; text-decoration: none; }
}`;

const reportTitle = (job) => job.library?.title || job.orders?.["0"]?.current?.title || job.document?.title || job.id;
const safeName = (s) => String(s || "report").replace(/[\\/:*?"<>|\r\n\t]+/g, "_").trim().slice(0, 80) || "report";

async function pdfStatus(refresh = false) {
  if (!S.pdfStatus || refresh) {
    try { S.pdfStatus = await api(`/api/export/pdf/status${refresh ? "?refresh=1" : ""}`); }
    catch (e) { S.pdfStatus = { available: false, reason: e.message }; }
  }
  return S.pdfStatus;
}

async function exportDialog(job, kind) {
  const n = job.document?.char_count || 0;
  const vers = Object.values(job.orders || {}).some((s) => (s.versions || []).length > 1);
  const hasRw = job.rewrite?.status === "done" && job.rewrite?.result;
  const ps = kind === "pdf" ? await pdfStatus() : null;
  const note = kind === "html"
    ? "单个 .html 文件，离线可读：内联样式、已渲染的图表（SVG）、目录；文末内嵌数据块，可在“资料库 → 导入”中还原为记录（纯本地导出，不消耗额度）。"
    : kind === "docx"
      ? "纯程序本地排版生成标准 Word (.docx)：A4、页眉页码、Word 导航大纲、彩色阶次卡片、规范表格与高清图表，可在 Word / WPS 中继续编辑（不调用 AI 模型、不消耗任何额度）。"
      : ps.available ? `由服务端排版生成：A4、页眉页码、书签目录${ps.cjk_fonts === false ? "（⚠ 服务器未检测到中文字体，中文可能显示为方块，见部署文档）" : ""}${isAdmin() ? "" : "。访客每小时可用服务端排版若干次，超过后自动改用浏览器打印"}（纯程序排版，不消耗模型额度）。`
        : `服务端未启用 PDF 引擎（${esc(ps.reason || "未安装")}），将改用浏览器打印：在打印对话框中选择“另存为 PDF”。`;
  const titleMap = { html: "导出 HTML", pdf: "导出 PDF", docx: "导出 Word (.docx)" };
  const fd = await askDialog({
    title: titleMap[kind] || "导出",
    body: `<p class="muted" style="font-size:12.5px">${note}</p>
      <p style="font-size:13px;margin:8px 0 4px">始终包含：报告头（来源、模型、指纹）、综合、零至四阶的最新版本（含原文在场判定、分析者扩展、证据、图表）。可选：</p>
      <div class="radios">
        ${hasRw ? `<label><input type="checkbox" name="o" value="rewrite" checked> 附带五阶内核深度改写稿（含改写正文与幕后创作手记）</label>` : ""}
        ${canSource() ? `<label><input type="checkbox" name="o" value="source" ${n <= 50000 ? "checked" : ""}> 附带原文（${n.toLocaleString()} 字符${n > 50000 ? "，较长" : ""}）${kind === "html" ? "——数据块同时带上原文，导入后可重新剖析" : ""}</label>`
          : `<label class="muted"><input type="checkbox" disabled> 附带原文——原文全文不对访客公开</label>`}
        <label><input type="checkbox" name="o" value="history" ${vers ? "checked" : "disabled"}> 各阶的历史版本（反身修订前的各版）${vers ? "" : "——本记录没有修订"}</label>
        <label><input type="checkbox" name="o" value="rounds" checked> 反身迭代时间线</label>
        ${isAdmin() ? `<label><input type="checkbox" name="o" value="events"> 运行日志</label>` : ""}
      </div>`,
    okText: "导出",
  });
  if (!fd) return null;
  const o = new Set(fd.getAll("o"));
  return {
    rewrite: o.has("rewrite") && !!hasRw,
    source: o.has("source") && canSource(),
    history: o.has("history"),
    rounds: o.has("rounds"),
    events: o.has("events") && isAdmin(),
  };
}

async function buildReportHTML(job, opt) {
  const css = await fetch("/static/style.css").then((r) => (r.ok ? r.text() : "")).catch(() => "");
  const d = job.document || {};
  const o0 = job.orders?.["0"]?.current || {};
  const title = reportTitle(job);
  const p = job.options?.provider;
  const secs = []; const toc = [];
  const add = (id, label, html, cls = "", c = "var(--ink)") => {
    toc.push([id, label]);
    secs.push(`<section class="x-sec ${cls}" id="${id}" style="--c:${c}"><h2 class="x-h">${esc(label)}</h2>${html}</section>`);
  };
  add("x-synth", "综合", renderSynthesis(job));
  S.orders.forEach((o) => {
    const l = o.level;
    const slot = job.orders?.[String(l)];
    let html = renderOrderPane(job, l, { exp: true });
    const vs = slot?.versions || [];
    if (opt.history && vs.length > 1) {
      html += `<div class="x-hist"><h3 class="x-h3">本阶的历史版本（共 ${vs.length - 1} 个，按时间先后）</h3>${vs.slice(0, -1).map((v, i) => `<div class="x-ver"><div class="x-ver-h">${
        l === 4 ? `第 ${v.round} 轮审计` : i === 0 ? "初版" : `第 ${v.round} 轮修订`}</div>${renderOrderPane(job, l, { exp: true, idx: i })}</div>`).join("")}</div>`;
    }
    add(`x-o${l}`, `${CN_NUM[l]}阶 · ${o.name}`, html, "order", COLORS[l]);
  });
  if (opt.rounds) add("x-rounds", "反身迭代", renderRounds(job), "", "var(--o4)");
  if (opt.rewrite && job.rewrite?.status === "done" && job.rewrite?.result) {
    add("x-rewrite", "五阶反身深度改写", `<div class="pane">${renderRewriteBlock(job.rewrite, { mode: "job", origTitle: title, exp: true })}</div>`, "order", "var(--accent)");
  }
  let text = "";
  if (opt.source) {
    try { const r = await fetch(`/api/jobs/${job.id}/text`); if (r.ok) text = await r.text(); } catch { /* ignore */ }
    add("x-src", `原文（${(d.char_count || text.length).toLocaleString()} 字符）`, text ? `<div class="source-text">${esc(text)}</div>` : `<p class="muted">这条记录没有保存原文。</p>`, "", "var(--ink-3)");
  }
  if (opt.events) add("x-events", "运行日志", `<div class="x-events">${(job.events || []).map((e) => `<div class="${esc(e.level)}">${esc(fmtFull(e.t))}　${esc(e.msg)}</div>`).join("")}</div>`, "", "var(--ink-3)");

  const usage = job.usage || {};
  const mtypeCn = ({ video: "视频", audio: "音频", subtitle: "字幕" })[d.media_type] || d.media_type;
  const mediaExtra = [d.meta?.platform, d.meta?.duration_str, d.meta?.extract_label].filter(Boolean).join(" · ");
  const meta = [
    ["来源", d.source], ["类型", [mtypeCn, mediaExtra].filter(Boolean).join(" · ")], ["篇幅", d.char_count ? `${d.char_count.toLocaleString()} 字符` : ""],
    ["作者", d.meta?.author || (o0.author && o0.author !== "未知" ? o0.author : "")],
    ["模型", `${providerLabel(p)} · ${modelLabel(job.options?.model, isCliId(p))}`],
    ["严格分阶", job.options?.strict === false ? "关" : "开"],
    ["反身审计", `${(job.rounds || []).length} 轮${(job.rounds || []).some((r) => r.converged) ? "，已收敛" : ""}`],
    ["调用", usage.calls ? `${usage.calls} 次 · 入 ${tok(usage.input_tokens)} / 出 ${tok(usage.output_tokens)} 令牌` : ""],
    ["状态", STATUS[job.status] || job.status], ["创建时间", fmtFull(job.created_at)],
    ["原文指纹", docHashOf(job)], ["记录 ID", job.id], ["导出时间", new Date().toLocaleString("zh-CN")],
  ].filter(([, v]) => v);
  const chips = [o0.medium, o0.adler_kind, o0.subject_domain].filter(Boolean).map((c) => `<span class="chip">${esc(c)}</span>`).join("")
    + (o0.genres || []).map((g) => `<span class="chip w">${esc(g.genre)}</span>`).join("");
  const head = `<header class="x-head"><div>
      <div class="kicker">五阶反身剖析报告${job.example ? " · 内置示例" : ""}</div>
      <h1 class="rep-title">${esc(title)}</h1><div class="chips">${chips}</div>
      ${o0.thesis ? `<p class="thesis">${esc(o0.thesis)}</p>` : ""}
      ${job.library?.note ? `<p class="lib-note">备注：${esc(job.library.note)}</p>` : ""}
      <dl class="kv x-meta">${meta.map(([k, v]) => `<dt>${esc(k)}</dt><dd>${esc(v)}</dd>`).join("")}</dl>
    </div>${ladder(job)}</header>
    <nav class="x-toc"><b>目录</b><ol>${toc.map(([id, l]) => `<li><a href="#${id}">${esc(l)}</a></li>`).join("")}</ol></nav>`;

  // 离屏渲染 Mermaid，得到内联 SVG（导出文件不依赖脚本）
  const host = document.createElement("div");
  host.className = "x-doc";
  host.style.cssText = "position:absolute;left:-12000px;top:0;width:960px;visibility:hidden;";
  host.innerHTML = head + secs.join("");
  document.body.appendChild(host);
  try { await runMermaid(host); } finally { host.remove(); }
  $$(".step.on", host).forEach((x) => x.classList.remove("on"));
  const bodyHTML = host.innerHTML;

  let block = "";
  if (opt.data) {
    try { const r = await fetch(`/api/jobs/${job.id}/datablock?text=${opt.source ? 1 : 0}`); if (r.ok) block = await r.text(); } catch { /* ignore */ }
  }
  const fonts = opt.webfonts ? `<link href="https://fonts.googleapis.com/css2?family=Inter:wght@400;500;600;700&family=Noto+Serif+SC:wght@500;700&family=Noto+Sans+SC:wght@400;500;600&display=swap" rel="stylesheet">` : "";
  return `<!doctype html>
<html lang="zh-CN"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width, initial-scale=1">
<title>${esc(title)} · 五阶反身剖析</title><meta name="generator" content="五阶反身阅读器">${fonts}
<style>${css}\n${EXPORT_CSS}</style></head>
<body><main class="x-doc">${bodyHTML}
<footer class="x-foot">由 五阶反身阅读器 导出 · ${esc(new Date().toLocaleString("zh-CN"))}${block ? " · 本文件末尾内嵌数据块，可在“资料库 → 导入”中还原为记录" : ""}</footer></main>
${block}</body></html>`;
}

async function exportHTML(job, btn) {
  const opt = await exportDialog(job, "html");
  if (!opt) return;
  await busy(btn, "生成中…", async () => {
    const html = await buildReportHTML(job, { ...opt, data: true, webfonts: true });
    downloadBlob(new Blob([html], { type: "text/html;charset=utf-8" }), `${safeName(reportTitle(job))}-五阶剖析.html`);
    toast("HTML 已导出。");
  });
}

function printViaIframe(html) {
  const f = document.createElement("iframe");
  f.style.cssText = "position:fixed;right:0;bottom:0;width:0;height:0;border:0;";
  f.setAttribute("aria-hidden", "true");
  f.onload = async () => {
    try { await f.contentDocument.fonts.ready; } catch { /* ignore */ }
    setTimeout(() => { f.contentWindow.focus(); f.contentWindow.print(); setTimeout(() => f.remove(), 60000); }, 300);
  };
  f.srcdoc = html;
  document.body.appendChild(f);
}

async function exportPDF(job, btn) {
  const opt = await exportDialog(job, "pdf");
  if (!opt) return;
  await busy(btn, "排版中…", async () => {
    const title = reportTitle(job);
    const name = `${safeName(title)}-五阶剖析.pdf`;
    const html = await buildReportHTML(job, { ...opt, data: false, webfonts: false });
    if (S.pdfStatus?.available) {
      const r = await fetch("/api/export/pdf", { method: "POST", headers: { "content-type": "application/json" }, body: JSON.stringify({ html, filename: name, title }) });
      if (r.ok) { downloadBlob(await r.blob(), name); toast("PDF 已生成。"); return; }
      let msg = `HTTP ${r.status}`;
      try { msg = (await r.json()).detail || msg; } catch { /* ignore */ }
      if (r.status === 501) S.pdfStatus = { available: false, reason: msg };
      toast(`服务端生成 PDF 失败（${msg}），改用浏览器打印。`, 7000);
    }
    printViaIframe(html);
    toast("已打开打印对话框：目标选“另存为 PDF”，并勾选“背景图形”，即可得到与页面一致的 PDF。", 10000);
  });
}

// 离屏将 Mermaid SVG 光栅化为 2x 高清 PNG，用于 Word (.docx) 嵌图（不阻塞导出，失败自动忽略）
async function svgToPngDataUrl(svg) {
  try {
    const vb = svg.viewBox?.baseVal;
    const rect = svg.getBoundingClientRect();
    const w = Math.ceil((vb && vb.width) || rect.width || 720);
    const h = Math.ceil((vb && vb.height) || rect.height || 360);
    if (!w || !h) return null;
    const clone = svg.cloneNode(true);
    clone.setAttribute("xmlns", "http://www.w3.org/2000/svg");
    clone.setAttribute("width", String(w));
    clone.setAttribute("height", String(h));
    const xml = new XMLSerializer().serializeToString(clone);
    const dataUrl = `data:image/svg+xml;charset=utf-8,${encodeURIComponent(xml)}`;
    const img = await new Promise((resolve, reject) => {
      const im = new Image();
      const timer = setTimeout(() => reject(new Error("timeout")), 2500);
      im.onload = () => { clearTimeout(timer); resolve(im); };
      im.onerror = () => { clearTimeout(timer); reject(new Error("img")); };
      im.src = dataUrl;
    });
    const scale = Math.min(2, 1800 / Math.max(w, h));
    const cv = document.createElement("canvas");
    cv.width = Math.max(1, Math.round(w * scale));
    cv.height = Math.max(1, Math.round(h * scale));
    const ctx = cv.getContext("2d");
    ctx.fillStyle = "#ffffff";
    ctx.fillRect(0, 0, cv.width, cv.height);
    ctx.scale(scale, scale);
    ctx.drawImage(img, 0, 0, w, h);
    return cv.toDataURL("image/png");
  } catch {
    return null;
  }
}

async function collectDocxDiagrams(entries) {
  const valid = (entries || []).filter((x) => x && x.html);
  if (!valid.length) return {};
  const host = document.createElement("div");
  host.style.cssText = "position:absolute;left:-12000px;top:0;width:900px;visibility:hidden;";
  host.innerHTML = valid.map((x) => `<div data-diag-key="${esc(x.key)}">${x.html}</div>`).join("");
  document.body.appendChild(host);
  const out = {};
  try {
    await runMermaid(host);
    for (const box of $$("[data-diag-key]", host)) {
      const svg = $("svg", box);
      if (!svg) continue;
      const png = await svgToPngDataUrl(svg);
      if (png) out[box.dataset.diagKey] = png;
    }
  } catch { /* ignore */ } finally {
    host.remove();
  }
  return out;
}

function jobDiagramEntries(job, prefix = "") {
  const entries = [];
  const o1 = job.orders?.["1"]?.current;
  if (o1 && !isEmpty(o1.propositions) && !isEmpty(o1.arguments)) {
    const h1 = argumentDiagram(o1.propositions, o1.arguments);
    if (h1) entries.push({ key: `${prefix}1`, html: h1 });
  }
  const o2 = job.orders?.["2"]?.current;
  if (o2 && !isEmpty(o2.causal_links)) {
    const h2 = cldDiagram(o2.causal_links);
    if (h2) entries.push({ key: `${prefix}2`, html: h2 });
  }
  return entries;
}

async function exportDocx(job, btn) {
  const opt = await exportDialog(job, "docx");
  if (!opt) return;
  await busy(btn, "排版中…", async () => {
    const diagrams = await collectDocxDiagrams(jobDiagramEntries(job));
    const r = await fetch(`/api/jobs/${job.id}/docx`, {
      method: "POST",
      headers: { "content-type": "application/json" },
      body: JSON.stringify({ ...opt, diagrams }),
    });
    if (!r.ok) {
      let msg = `HTTP ${r.status}`;
      try { msg = (await r.json()).detail || msg; } catch { /* ignore */ }
      throw new Error(msg);
    }
    downloadBlob(await r.blob(), `${safeName(reportTitle(job))}-五阶剖析.docx`);
    toast("Word (.docx) 已导出。");
  });
}

// ------------------------------------------------------------------ 多模型对比导出 HTML / PDF / Word
async function compareExportDialog(jobs, rwInfo, kind) {
  const first = jobs[0] || {};
  const n = first.document?.char_count || 0;
  const hasRw = rwInfo?.rewrite?.status === "done" && rwInfo?.rewrite?.result;
  const ps = kind === "pdf" ? await pdfStatus() : null;
  const note = kind === "html"
    ? "单个 .html 文件，离线可读：内联样式、目录、多模型对比矩阵与已渲染图表（SVG）（纯本地导出，不消耗额度）。"
    : kind === "docx"
      ? "纯程序本地排版生成标准 Word (.docx)：A4、页眉页码、导航大纲、多模型共识分歧与矩阵（3 个及以上模型自动采用 A4 横向节展示宽表格），可在 Word / WPS 中继续编辑（不调用 AI 模型、不消耗任何额度）。"
      : ps.available ? `由服务端排版生成：A4、页眉页码、书签目录${ps.cjk_fonts === false ? "（⚠ 服务器未检测到中文字体，中文可能显示为方块，见部署文档）" : ""}${isAdmin() ? "" : "。访客每小时可用服务端排版若干次，超过后自动改用浏览器打印"}（纯程序排版，不消耗模型额度）。`
        : `服务端未启用 PDF 引擎（${esc(ps.reason || "未安装")}），将改用浏览器打印：在打印对话框中选择“另存为 PDF”。`;
  const titleMap = { html: "导出多模型对比 HTML", pdf: "导出多模型对比 PDF", docx: "导出多模型对比 Word (.docx)" };
  const fd = await askDialog({
    title: titleMap[kind] || "导出多模型对比",
    body: `<p class="muted" style="font-size:12.5px">${note}</p>
      <p style="font-size:13px;margin:8px 0 4px">始终包含：对比模型概览、一致与分歧、阶次结构判定、五阶在场与强度矩阵、各阶要点并排、综合摘要并排。可选：</p>
      <div class="radios">
        ${hasRw ? `<label><input type="checkbox" name="o" value="rewrite" checked> 附带跨模型辩证深度改写稿（含改写正文、多模型分歧裁决与创作手记）</label>` : ""}
        <label><input type="checkbox" name="o" value="details"> 附带各模型完整剖析详情（各模型综合、零至四阶全文与因果图，篇幅较长）</label>
        ${canSource() ? `<label><input type="checkbox" name="o" value="source" ${n <= 50000 ? "checked" : ""}> 附带原文（${n.toLocaleString()} 字符${n > 50000 ? "，较长" : ""}）</label>`
          : `<label class="muted"><input type="checkbox" disabled> 附带原文——原文全文不对访客公开</label>`}
      </div>`,
    okText: "导出",
  });
  if (!fd) return null;
  const o = new Set(fd.getAll("o"));
  return {
    rewrite: o.has("rewrite") && !!hasRw,
    details: o.has("details"),
    source: o.has("source") && canSource(),
  };
}

async function buildCompareHTML(jobs, rwInfo, opt) {
  const css = await fetch("/static/style.css").then((r) => (r.ok ? r.text() : "")).catch(() => "");
  const first = jobs[0] || {};
  const d = first.document || {};
  const hash = docHashOf(first);
  const sameDoc = jobs.every((j) => docHashOf(j) === hash);
  const title = compareTitle(jobs);
  const { cols, colHead, cards, verdicts, matrix, perOrder, execs } = renderCompareParts(jobs, { exp: true });

  const secs = []; const toc = [];
  const add = (id, label, html, cls = "", c = "var(--ink)") => {
    toc.push([id, label]);
    secs.push(`<section class="x-sec ${cls}" id="${id}" style="--c:${c}"><h2 class="x-h">${esc(label)}</h2>${html}</section>`);
  };

  add("x-cards", `参与对比的模型（${jobs.length} 个）`, `<div class="cmp-cards" ${cols}>${cards}</div>`);
  add("x-find", "一致与分歧", compareFindings(jobs));
  add("x-struct", "阶次结构判定", `<div class="cmp-scroll"><div class="cmp-grid nocons" ${cols}>${colHead}<div class="cmp-rowh">结构</div>${verdicts}</div></div>`);
  add("x-matrix", "五阶在场与强度矩阵", `<div class="cmp-scroll"><div class="cmp-grid" ${cols}>${colHead}<div class="cmp-colh">共识</div>${matrix}</div></div><p class="muted cmp-tip">● 显性 ◐ 隐性 ○ 原文缺席；条长为文本在该阶的运作强度（零阶为分类置信度）。在场判定不一致或分差 &gt; 0.30 的行标为分歧。</p>`);
  add("x-orders", "各阶要点并排", `<div class="cmp-scroll"><div class="cmp-grid nocons" ${cols}>${colHead}${perOrder}</div></div>`, "order");
  add("x-exec", "综合摘要并排", `<div class="cmp-scroll"><div class="cmp-grid nocons" ${cols}>${colHead}<div class="cmp-rowh">摘要</div>${execs}</div></div>`);

  if (opt.rewrite && rwInfo?.rewrite?.status === "done" && rwInfo?.rewrite?.result) {
    add("x-rewrite", "跨模型辩证深度改写", `<div class="pane">${renderRewriteBlock(rwInfo.rewrite, { mode: "compare", origTitle: title, exp: true })}</div>`, "order", "var(--accent)");
  }

  if (opt.details) {
    jobs.forEach((j, i) => {
      const parts = [renderSynthesis(j)];
      S.orders.forEach((o) => {
        if (j.orders?.[String(o.level)]) {
          parts.push(`<h3 class="x-h3" style="margin-top:26px;color:${COLORS[o.level]}">${CN_NUM[o.level]}阶 · ${esc(o.name)}</h3>${renderOrderPane(j, o.level, { exp: true })}`);
        }
      });
      add(`x-m${i}`, `模型 ${LETTERS[i]} 完整剖析 · ${cmpName(j)}`, parts.join(""), "order", "var(--o1)");
    });
  }

  if (opt.source) {
    let text = "";
    for (const j of jobs) {
      try { const r = await fetch(`/api/jobs/${j.id}/text`); if (r.ok) { text = await r.text(); break; } } catch { /* ignore */ }
    }
    add("x-src", `原文（${(d.char_count || text.length).toLocaleString()} 字符）`, text ? `<div class="source-text">${esc(text)}</div>` : `<p class="muted">这组对比记录没有保存原文。</p>`, "", "var(--ink-3)");
  }

  const meta = [
    ["对比模型", jobs.map((j, i) => `${LETTERS[i]} ${cmpName(j)}`).join("；")],
    ["类型", d.media_type], ["篇幅", d.char_count ? `${d.char_count.toLocaleString()} 字符` : ""],
    ["原文指纹", hash], ["同一份原文", sameDoc ? "是" : "否（不同原文指纹）"],
    ["导出时间", new Date().toLocaleString("zh-CN")],
  ].filter(([, v]) => v);
  const head = `<header class="x-head x-cmp-head"><div>
      <div class="kicker">五阶反身剖析 · 多模型对比报告（${jobs.length} 个模型）</div>
      <h1 class="rep-title">${esc(title)}</h1>
      <dl class="kv x-meta">${meta.map(([k, v]) => `<dt>${esc(k)}</dt><dd>${esc(v)}</dd>`).join("")}</dl>
    </div></header>
    ${sameDoc ? "" : `<div class="notice err">所选记录不是同一份原文（原文指纹不同），下面的比较只能作参考。</div>`}
    <nav class="x-toc"><b>目录</b><ol>${toc.map(([id, l]) => `<li><a href="#${id}">${esc(l)}</a></li>`).join("")}</ol></nav>`;

  const host = document.createElement("div");
  host.className = "x-doc x-cmp";
  host.style.cssText = "position:absolute;left:-12000px;top:0;width:1060px;visibility:hidden;";
  host.innerHTML = head + secs.join("");
  document.body.appendChild(host);
  try { await runMermaid(host); } finally { host.remove(); }
  const bodyHTML = host.innerHTML;

  const fonts = opt.webfonts ? `<link href="https://fonts.googleapis.com/css2?family=Inter:wght@400;500;600;700&family=Noto+Serif+SC:wght@500;700&family=Noto+Sans+SC:wght@400;500;600&display=swap" rel="stylesheet">` : "";
  return `<!doctype html>
<html lang="zh-CN"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width, initial-scale=1">
<title>${esc(title)} · 多模型对比报告</title><meta name="generator" content="五阶反身阅读器">${fonts}
<style>${css}\n${EXPORT_CSS}</style></head>
<body><main class="x-doc x-cmp">${bodyHTML}
<footer class="x-foot">由 五阶反身阅读器 导出（多模型对比报告） · ${esc(new Date().toLocaleString("zh-CN"))}</footer></main>
</body></html>`;
}

async function exportCompareHTML(jobs, rwInfo, btn) {
  const opt = await compareExportDialog(jobs, rwInfo, "html");
  if (!opt) return;
  await busy(btn, "生成中…", async () => {
    const html = await buildCompareHTML(jobs, rwInfo, { ...opt, webfonts: true });
    downloadBlob(new Blob([html], { type: "text/html;charset=utf-8" }), `${safeName(compareTitle(jobs))}-多模型对比.html`);
    toast("多模型对比 HTML 已导出。");
  });
}

async function exportComparePDF(jobs, rwInfo, btn) {
  const opt = await compareExportDialog(jobs, rwInfo, "pdf");
  if (!opt) return;
  await busy(btn, "排版中…", async () => {
    const title = `${compareTitle(jobs)} · 多模型对比`;
    const name = `${safeName(compareTitle(jobs))}-多模型对比.pdf`;
    const html = await buildCompareHTML(jobs, rwInfo, { ...opt, webfonts: false });
    if (S.pdfStatus?.available) {
      const r = await fetch("/api/export/pdf", { method: "POST", headers: { "content-type": "application/json" }, body: JSON.stringify({ html, filename: name, title }) });
      if (r.ok) { downloadBlob(await r.blob(), name); toast("多模型对比 PDF 已生成。"); return; }
      let msg = `HTTP ${r.status}`;
      try { msg = (await r.json()).detail || msg; } catch { /* ignore */ }
      if (r.status === 501) S.pdfStatus = { available: false, reason: msg };
      toast(`服务端生成 PDF 失败（${msg}），改用浏览器打印。`, 7000);
    }
    printViaIframe(html);
    toast("已打开打印对话框：目标选“另存为 PDF”，并勾选“背景图形”，即可得到与页面一致的 PDF。", 10000);
  });
}

async function exportCompareDocx(jobs, rwInfo, btn) {
  const opt = await compareExportDialog(jobs, rwInfo, "docx");
  if (!opt) return;
  await busy(btn, "排版中…", async () => {
    let diagrams = {};
    if (opt.details) {
      const entries = jobs.flatMap((j) => jobDiagramEntries(j, `${j.id}:`));
      diagrams = await collectDocxDiagrams(entries);
    }
    const r = await fetch("/api/compare/docx", {
      method: "POST",
      headers: { "content-type": "application/json" },
      body: JSON.stringify({ ids: jobs.map((j) => j.id), ...opt, diagrams }),
    });
    if (!r.ok) {
      let msg = `HTTP ${r.status}`;
      try { msg = (await r.json()).detail || msg; } catch { /* ignore */ }
      throw new Error(msg);
    }
    downloadBlob(await r.blob(), `${safeName(compareTitle(jobs))}-多模型对比.docx`);
    toast("多模型对比 Word (.docx) 已导出。");
  });
}

// ------------------------------------------------------------------ 深度改写独立导出 HTML / PDF / Word（单模型 & 跨模型，支持指定版本）
function pickRewriteVersion(rw, verIdx) {
  const all = rewriteVersionsOf(rw);
  if (!all.length) return null;
  const idx = verIdx == null ? all.length - 1 : Math.max(0, Math.min(all.length - 1, verIdx));
  return { all, idx, cur: all[idx] };
}

async function rewriteExportDialog({ mode, rw, verIdx, charCount, kind }) {
  const picked = pickRewriteVersion(rw, verIdx);
  if (!picked) { alert("尚未生成已完成的深度改写稿。"); return null; }
  const { all, cur } = picked;
  const n = Number(charCount || 0);
  const prov = cur.provider || rw.provider;
  const mod = cur.model || rw.model;
  const ps = kind === "pdf" ? await pdfStatus() : null;
  const isCmp = mode === "compare";
  const prefixTitle = isCmp ? "导出跨模型辩证深度改写" : "导出深度改写";
  const note = kind === "html"
    ? "单个 .html 文件，离线可读：内联暖纸编辑样式、目录、独立改写正文与可选幕后创作手记（纯本地程序导出，不调用 AI、不消耗额度）。"
    : kind === "docx"
      ? "纯程序本地排版生成标准 Word (.docx)：A4 版心、页眉页码、Word 导航大纲、赤陶稿头、两端对齐正文与可选附表，可在 Word / WPS 中继续编辑（不调用 AI 模型、不消耗任何额度）。"
      : ps.available ? `由服务端排版生成：A4、页眉页码、PDF 书签目录${ps.cjk_fonts === false ? "（⚠ 服务器未检测到中文字体，中文可能显示为方块，见部署文档）" : ""}${isAdmin() ? "" : "。访客每小时可用服务端排版若干次，超过后自动改用浏览器打印"}（纯程序排版，不消耗模型额度）。`
        : `服务端未启用 PDF 引擎（${esc(ps.reason || "未安装")}），将改用浏览器打印：在打印对话框中选择“另存为 PDF”。`;
  const titleMap = { html: `${prefixTitle} HTML`, pdf: `${prefixTitle} PDF`, docx: `${prefixTitle} Word (.docx)` };
  const verDesc = `v${cur.version}${cur.latest ? "（最新）" : "（历史版本）"}${all.length > 1 ? ` / 共 ${all.length} 版` : ""} · ${providerLabel(prov)} · ${modelLabel(mod, isCliId(prov))}`;
  const fd = await askDialog({
    title: titleMap[kind] || prefixTitle,
    body: `<p class="muted" style="font-size:12.5px">${note}</p>
      <div class="rw-dlg-meta">
        <div><span>当前导出版本</span><b>${esc(verDesc)}</b></div>
        ${cur.focus ? `<div><span>改写侧重</span><span>${esc(cur.focus)}</span></div>` : ""}
      </div>
      <p style="font-size:13px;margin:10px 0 4px">始终包含：稿头（含版本号与执笔模型）、导语/摘要与完整改写正文。可选：</p>
      <div class="radios">
        <label><input type="checkbox" name="o" value="appendix" checked> 附带幕后创作手记与审计约束台账（核心跃迁、观念结构、审计兑现映射、可检验性边界与四阶反身审视；取消勾选仅导出纯净独立改写正文）</label>
        ${canSource() ? `<label><input type="checkbox" name="o" value="source"> 附带原文对照（${n.toLocaleString()} 字符${n > 50000 ? "，较长" : ""}）</label>`
          : `<label class="muted"><input type="checkbox" disabled> 附带原文——原文全文不对访客公开</label>`}
      </div>`,
    okText: "导出",
  });
  if (!fd) return null;
  const o = new Set(fd.getAll("o"));
  return {
    version: cur.version,
    verIdx: picked.idx,
    appendix: o.has("appendix"),
    source: o.has("source") && canSource(),
  };
}

async function buildRewriteHTML({ mode, rw, verIdx, origTitle, sourceJobId, charCount, opt }) {
  const picked = pickRewriteVersion(rw, verIdx);
  if (!picked) throw new Error("未找到可导出的改写版本。");
  const { all, idx, cur } = picked;
  const res = cur.result || {};
  const css = await fetch("/static/style.css").then((r) => (r.ok ? r.text() : "")).catch(() => "");
  const isCmp = mode === "compare";
  const kindLbl = isCmp ? "跨模型辩证深度改写" : "五阶内核深度改写";
  const rwTitle = res.rewritten_title || origTitle || kindLbl;
  const verTag = all.length > 1 ? `v${cur.version}（${cur.latest ? "最新" : "历史版本"} · 共 ${all.length} 版）` : `v${cur.version}`;

  const toc = [];
  if (res.abstract) toc.push(["x-rw-abstract", "导语 / 摘要"]);
  if ((res.sections || []).length) toc.push(["x-rw-body", "改写正文"]);
  if (opt.appendix && res.transcendence_thesis) toc.push(["x-rw-thesis", "创作手记：核心认知跃迁"]);
  const arch = res.conceptual_architecture;
  if (opt.appendix && arch && typeof arch === "object" && Object.keys(arch).length) toc.push(["x-rw-arch", "观念结构与升维骨架"]);
  if (opt.appendix && (res.multi_model_reconciliation || []).length) toc.push(["x-rw-reconc", "多模型共识与分歧的辩证整合"]);
  if (opt.appendix && (res.audit_transformations || []).length) toc.push(["x-rw-trans", "审计约束兑现映射"]);
  if (opt.appendix && (res.falsifiability_and_open_frontiers || []).length) toc.push(["x-rw-fals", "可检验性与推演边界"]);
  if (opt.appendix && res.reflexive_self_critique && Object.keys(res.reflexive_self_critique).length) toc.push(["x-rw-self", "对本改写稿的四阶反身审视"]);

  let srcHtml = "";
  if (opt.source && sourceJobId) {
    let text = "";
    try { const r = await fetch(`/api/jobs/${sourceJobId}/text`); if (r.ok) text = await r.text(); } catch { /* ignore */ }
    const lbl = `原文（${(Number(charCount || 0) || text.length).toLocaleString()} 字符）`;
    toc.push(["x-src", lbl]);
    srcHtml = `<section class="x-sec" id="x-src" style="--c:var(--ink-3)"><h2 class="x-h">${esc(lbl)}</h2>${text ? `<div class="source-text">${esc(text)}</div>` : `<p class="muted">这条记录没有保存原文。</p>`}</section>`;
  }

  const tocHtml = toc.length
    ? `<nav class="x-toc"><b>目录</b><ol>${toc.map(([id, l]) => `<li><a href="#${id}">${esc(l)}</a></li>`).join("")}</ol></nav>` : "";
  const blockHtml = renderRewriteBlock(rw, {
    mode,
    origTitle,
    exp: true,
    standalone: true,
    verIdx: idx,
    includeAppendix: opt.appendix,
    tocHtml,
  });
  const fonts = opt.webfonts ? `<link href="https://fonts.googleapis.com/css2?family=Inter:wght@400;500;600;700&family=Noto+Serif+SC:wght@500;700&family=Noto+Sans+SC:wght@400;500;600&display=swap" rel="stylesheet">` : "";
  const extraCss = `.x-rw-doc .rw-hero { margin-top: 0; } .x-rw-doc .x-toc { margin: 18px 0 8px; }`;
  return `<!doctype html>
<html lang="zh-CN"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width, initial-scale=1">
<title>${esc(rwTitle)} · ${esc(kindLbl)}${all.length > 1 ? ` v${cur.version}` : ""}</title><meta name="generator" content="五阶反身阅读器">${fonts}
<style>${css}\n${EXPORT_CSS}\n${extraCss}</style></head>
<body><main class="x-doc x-rw-doc"><div class="pane">${blockHtml}</div>${srcHtml}
<footer class="x-foot">由 五阶反身阅读器 导出 · ${esc(kindLbl)} · ${esc(verTag)} · ${esc(new Date().toLocaleString("zh-CN"))} · 纯程序本地排版（未调用任何 AI 模型）</footer></main></body></html>`;
}

function _rwExportFilename({ mode, rw, verIdx, origTitle, ext }) {
  const picked = pickRewriteVersion(rw, verIdx);
  const all = picked?.all || [];
  const cur = picked?.cur;
  const title = cur?.result?.rewritten_title || origTitle || "rewrite";
  const vtag = all.length > 1 && cur ? `-v${cur.version}` : "";
  const kind = mode === "compare" ? "跨模型深度改写" : "深度改写";
  return `${safeName(title)}-${kind}${vtag}.${ext}`;
}

async function exportRewriteHTML({ mode, rw, verIdx, origTitle, sourceJobId, charCount, btn }) {
  const opt = await rewriteExportDialog({ mode, rw, verIdx, charCount, kind: "html" });
  if (!opt) return;
  await busy(btn, "生成中…", async () => {
    const html = await buildRewriteHTML({ mode, rw, verIdx: opt.verIdx, origTitle, sourceJobId, charCount, opt: { ...opt, webfonts: true } });
    const name = _rwExportFilename({ mode, rw, verIdx: opt.verIdx, origTitle, ext: "html" });
    downloadBlob(new Blob([html], { type: "text/html;charset=utf-8" }), name);
    toast(`改写稿 HTML（v${opt.version}）已导出。`);
  });
}

async function exportRewritePDF({ mode, rw, verIdx, origTitle, sourceJobId, charCount, btn }) {
  const opt = await rewriteExportDialog({ mode, rw, verIdx, charCount, kind: "pdf" });
  if (!opt) return;
  await busy(btn, "排版中…", async () => {
    const picked = pickRewriteVersion(rw, opt.verIdx);
    const rwTitle = picked?.cur?.result?.rewritten_title || origTitle || "深度改写";
    const name = _rwExportFilename({ mode, rw, verIdx: opt.verIdx, origTitle, ext: "pdf" });
    const html = await buildRewriteHTML({ mode, rw, verIdx: opt.verIdx, origTitle, sourceJobId, charCount, opt: { ...opt, webfonts: false } });
    if (S.pdfStatus?.available) {
      const r = await fetch("/api/export/pdf", {
        method: "POST",
        headers: { "content-type": "application/json" },
        body: JSON.stringify({ html, filename: name, title: rwTitle }),
      });
      if (r.ok) { downloadBlob(await r.blob(), name); toast(`改写稿 PDF（v${opt.version}）已生成。`); return; }
      let msg = `HTTP ${r.status}`;
      try { msg = (await r.json()).detail || msg; } catch { /* ignore */ }
      if (r.status === 501) S.pdfStatus = { available: false, reason: msg };
      toast(`服务端生成 PDF 失败（${msg}），改用浏览器打印。`, 7000);
    }
    printViaIframe(html);
    toast("已打开打印对话框：目标选“另存为 PDF”，并勾选“背景图形”，即可得到与页面一致的 PDF。", 10000);
  });
}

async function exportRewriteDocx({ mode, rw, verIdx, origTitle, jobId, compareIds, charCount, btn }) {
  const opt = await rewriteExportDialog({ mode, rw, verIdx, charCount, kind: "docx" });
  if (!opt) return;
  await busy(btn, "排版中…", async () => {
    const url = mode === "compare" ? "/api/compare/rewrite/docx" : `/api/jobs/${jobId}/rewrite/docx`;
    const body = mode === "compare"
      ? { ids: compareIds, version: opt.version, appendix: opt.appendix, source: opt.source }
      : { version: opt.version, appendix: opt.appendix, source: opt.source };
    const r = await fetch(url, {
      method: "POST",
      headers: { "content-type": "application/json" },
      body: JSON.stringify(body),
    });
    if (!r.ok) {
      let msg = `HTTP ${r.status}`;
      try { msg = (await r.json()).detail || msg; } catch { /* ignore */ }
      throw new Error(msg);
    }
    const name = _rwExportFilename({ mode, rw, verIdx: opt.verIdx, origTitle, ext: "docx" });
    downloadBlob(await r.blob(), name);
    toast(`改写稿 Word (.docx)（v${opt.version}）已导出。`);
  });
}

// ------------------------------------------------------------------ 网页设置（仅管理员）
const SRC_BADGE = { web: "网页", env: ".env", default: "默认" };
const LIST_KINDS = ["models", "providers"];

function setValStr(f, v) {
  if (Array.isArray(v)) return v.join(", ");
  if (v === null || v === undefined) return "";
  return String(v);
}

function settingInput(f) {
  const id = `set-${f.key}`;
  const a = `id="${id}" data-set="${esc(f.key)}"`;
  const v = f.value;
  if (f.kind === "bool") return `<label class="chk set-bool"><input type="checkbox" ${a} ${v ? "checked" : ""}> 开启</label>`;
  if (f.kind === "int") return `<input type="number" ${a} min="${f.lo}" max="${f.hi}" step="1" value="${esc(v)}">`;
  if (f.kind === "choice") return `<select ${a}>${f.choices.map((c) => `<option value="${esc(c)}" ${c === v ? "selected" : ""}>${esc(c || "（留空 = 模型默认）")}</option>`).join("")}</select>`;
  if (f.kind === "provider") {
    return `<select ${a}>${S.settings.providers.map((p) => `<option value="${esc(p.id)}" ${p.id === v ? "selected" : ""}>${esc(p.label)}${p.ready ? "" : "（未就绪）"}</option>`).join("")}</select>`;
  }
  if (f.kind === "model") {
    return `<input type="text" ${a} value="${esc(v)}" list="dl-set-${esc(f.provider)}" spellcheck="false" placeholder="${f.cli ? "留空 = CLI 自己的默认模型" : "模型名"}">`;
  }
  const ph = f.kind === "providers" ? "如 gemini, claude_cli, codex_cli（逗号分隔）" : f.kind === "models" ? "逗号分隔；留空 = 内置候选" : "";
  return `<input type="text" ${a} value="${esc(setValStr(f, v))}" spellcheck="false" placeholder="${esc(ph)}" ${f.kind === "text" ? 'maxlength="40"' : ""}>`;
}

function settingRow(f) {
  const envStr = setValStr(f, f.env_value);
  const revert = f.source === "web"
    ? `<span class="set-env">.env / 默认值：<code>${esc(envStr || "（空）")}</code> <button class="linkish" type="button" data-set-revert="${esc(f.key)}">恢复</button></span>` : "";
  return `<div class="set-row" data-row="${esc(f.key)}">
    <div class="set-label"><label for="set-${esc(f.key)}">${esc(f.label)}</label>
      <span class="src-badge src-${esc(f.source)}" title="当前取值来源">${SRC_BADGE[f.source] || f.source}</span>
      <code class="set-key">${esc(f.key)}</code></div>
    <div class="set-ctl field">${settingInput(f)}</div>
    <div class="set-help">${esc(f.help)}${revert}</div>
  </div>`;
}

const SECRET_KEY_INFO = {
  GEMINI_API_KEY: {
    label: "Google Gemini API 密钥",
    placeholder: "粘贴 Google AI Studio 密钥（如 AIzaSy…）",
    desc: "用于 <b>YouTube 原生视频理解转写</b>、<b>播客/音视频文件转写</b> 及 Gemini 直连 / gemini-api CLI；不影响 <code>agy_cli</code>（carbon-high 等）的订阅登录。",
    verifyLabel: "保存后立即向 Google Gemini 接口测试连通性与权限",
  },
  OPENAI_API_KEY: {
    label: "OpenAI / 兼容接口密钥",
    placeholder: "粘贴 OpenAI 或兼容接口密钥（如 sk-…）",
    desc: "用于 OpenAI / 兼容接口剖析，以及在未配置 Gemini 时的备用语音转写（Whisper）；不影响 <code>codex_cli</code> 订阅登录。",
    verifyLabel: "保存后立即测试 OpenAI / 兼容接口连通性（免额度）",
  },
  ANTHROPIC_API_KEY: {
    label: "Anthropic Claude API 密钥",
    placeholder: "粘贴 Anthropic API 密钥（如 sk-ant-…）",
    desc: "用于直连 Anthropic Claude API；不影响 <code>claude_cli</code> 订阅登录。",
    verifyLabel: "保存后立即测试 Anthropic 接口连通性（免额度）",
  },
  OPENROUTER_API_KEY: {
    label: "OpenRouter API 密钥",
    placeholder: "粘贴 OpenRouter 密钥（如 sk-or-v1-…）",
    desc: "用于经 OpenRouter 聚合网关调用多家前沿模型。",
    verifyLabel: "保存后立即测试 OpenRouter 密钥状态（免额度）",
  },
  OPENALEX_API_KEY: {
    label: "OpenAlex API 密钥（可选）",
    placeholder: "粘贴 openalex.org 账户中的 API Key",
    desc: "用于“探索”中的 <b>OpenAlex 高被引论文</b>；不填也能用，填了每日限额更高。",
    verifyLabel: "保存后立即请求 1 条记录测试",
  },
  SEMANTIC_SCHOLAR_API_KEY: {
    label: "Semantic Scholar API 密钥（可选）",
    placeholder: "粘贴 semanticscholar.org 申请的 x-api-key",
    desc: "用于“探索”中的 <b>Semantic Scholar 热门论文</b>；不填也能用，填了可获得独立配额、避免共享 IP 限流（HTTP 429）。",
    verifyLabel: "保存后立即请求 1 条记录测试",
  },
  NYT_API_KEY: {
    label: "纽约时报 Books API 密钥",
    placeholder: "粘贴 developer.nytimes.com 应用的 API Key",
    desc: "用于“探索”中的<b>纽约时报畅销书</b>书单（在 developer.nytimes.com 免费注册应用并启用 Books API）；未配置时其余书单与论文热榜照常可用。",
    verifyLabel: "保存后立即测试 Books API 连通性（免费接口）",
  },
  ASR_API_KEY: {
    label: "备用语音转写（ASR）密钥",
    placeholder: "粘贴 Groq / 硅基流动 / OpenAI 兼容语音转写密钥",
    desc: "用于播客/音视频转写的独立 OpenAI 兼容语音转写接口（配合 <code>ASR_API_URL</code> 与 <code>ASR_MODEL</code>）。",
    verifyLabel: "保存后立即测试连通性",
  },
};

function readonlyHTML(ro, secrets = {}, mediaCookies = {}) {
  const row = (k, v) => `<tr><th>${k}</th><td>${v}</td></tr>`;
  const code = (s) => `<code>${esc(s)}</code>`;
  const src = ro.sources || {};
  const mb = (n) => `${((Number(n) || 0) / 1024 / 1024).toFixed(1)} MB`;
  const apiKeyLine = (k) => {
    const sec = secrets?.[k.key];
    if (sec) {
      const srcTxt = sec.source === "web" ? "网页弹窗" : (sec.source === "env" ? ".env" : "");
      const badge = k.set
        ? `<b class="ok-text">已设置</b>${srcTxt || sec.masked ? ` <span class="muted">（${[srcTxt, sec.masked].filter(Boolean).map(esc).join(" · ")}）</span>` : ""}`
        : `<span class="muted">未设置</span>`;
      return `${code(k.key)} ${badge} <button class="btn ghost small" type="button" data-cfg-secret="${esc(k.key)}" style="margin-left:8px;padding:2px 10px;font-size:12px">${k.set ? "修改 / 验证…" : "弹窗配置…"}</button>`;
    }
    return `${code(k.key)} ${k.set ? "<b class=\"ok-text\">已设置</b>" : "<span class=\"muted\">未设置</span>"}`;
  };
  const mc = mediaCookies || {};
  const mcSrcTxt = mc.source === "web" ? "网页弹窗" : (mc.source === "env" ? ".env" : "");
  const mcDomains = (mc.domains || []).join(", ");
  const mcBadge = mc.set
    ? `<b class="ok-text">已设置</b> <span class="muted">（${[mcSrcTxt, mcDomains, mc.count ? `${mc.count} 条` : ""].filter(Boolean).map(esc).join(" · ")}）</span>`
    : `<span class="muted">未设置</span>`;
  const mcLine = `${code("media-cookies.txt")} ${mcBadge} <button class="btn ghost small" type="button" data-cfg-cookies="1" style="margin-left:8px;padding:2px 10px;font-size:12px">${mc.set ? "更新 / 清除…" : "弹窗配置…"}</button>`
    + `<br><span class="muted">用于 B 站解除云服务器 IP 412 风控并解锁免费 AI 字幕，以及读取 YouTube 原站字幕（固定 <code>600</code> 权限保存于数据目录、按域名严格隔离、绝不回传明文）。</span>`;
  return `<details class="set-ro" open>
    <summary>API 密钥与媒体 Cookies（网页只写弹窗）· 服务器安全锁死项（.env 只读）</summary>
    <p class="muted">下方全部 <b>API 密钥</b> 与 <b>媒体站点 Cookies</b> 均支持管理员弹窗以“只写脱敏”方式热更新（以 <code>600</code> 权限保存于数据目录，不进 Git 仓库、接口永不回传明文、<b>立即生效免重启</b>）。
      而 <b>接口地址（*_BASE_URL）</b>、<b>CLI 路径与参数</b>、<b>数据目录</b>、<b>并发线程数</b>、<b>管理员与 Cookie 签名</b> 因涉及防密钥外发套取（SSRF）、防远程命令执行（RCE）与防自锁安全红线，刻意保持 <code>/opt/reflexive-reader/.env</code> 只读。</p>
    <table class="ro-table"><tbody>
      ${row("API 密钥（支持弹窗配置）", ro.api_keys.map(apiKeyLine).join("<br>"))}
      ${row("媒体站点 Cookies（YouTube / B站）", mcLine)}
      ${row("接口地址（安全只读）", Object.entries(ro.base_urls).map(([k, v]) => `${code(k)} ${esc(v)}`).join("<br>") + `<br><span class="muted">当前 OPENAI_API_MODE：${code(ro.openai_api_mode)}（已在上方“剖析参数”开放热修改）</span>`)}
      ${row("命令行工具（路径只读）", ro.clis.map((c) => `${code(c.provider)} 路径 ${code(c.path)}${c.args ? "（有追加参数）" : ""} → ${c.error ? `<span class="err-text">${esc(c.error)}</span>` : `<span class="ok-text">${esc(c.resolved || "可用")}</span>`}`).join("<br>")
        + `<br><span class="muted">当前 CLI_KEEP_API_KEYS：${code(ro.cli_keep_api_keys ? "1" : "0")}（已在上方“剖析参数”开放热修改）；gemini_api_cli 始终使用 GEMINI_API_KEY</span>`)}
      ${row("数据目录（只读）", `${code(ro.data_dir)}<br>原文库 sources/：${src.count || 0} 份${src.legacy_count ? `；旧版逐条保存的原文 ${src.legacy_count} 份（仍可读取）` : ""}；原文合计 ${mb(src.bytes)}`)}
      ${row("并发与上限", `同时运行的剖析 ${code(ro.max_concurrent_jobs)}（启动时确定，需改 .env 重启）· 上传 ${code(ro.max_upload_mb + " MB")} · 导入 ${code(ro.max_import_mb + " MB")}（上传/导入上限已在上方开放热修改）`)}
      ${row("管理员（CLI 管理）", `${ro.admins.length ? ro.admins.map(code).join(" ") : "未配置（仅本机访问有管理权限）"} · 增删改：<code>python -m app.users</code>`)}
      ${row("登录 Cookie（只读）", `签名密钥：${esc(ro.secret_key)} · ${code("COOKIE_SECURE")} ${esc(ro.cookie_secure)} · ${code("TRUSTED_PROXIES")} ${esc((ro.trusted_proxies || []).join(", "))}`)}
    </tbody></table>
  </details>`;
}

function openMediaCookiesDialog() {
  const dlg = $("#secret-dlg");
  const titleEl = $("#secret-dlg-title");
  const body = $("#secret-dlg-body");
  if (!dlg || !body) return;
  if (titleEl) titleEl.textContent = "配置媒体站点 Cookies（B站 / YouTube）";
  const mc = S.settings?.media_cookies || {};
  const statusLine = mc.set
    ? `当前状态：<b class="ok-text">已设置</b>（来源：${mc.source === "web" ? "网页弹窗" : ".env"}${mc.domains?.length ? ` · 站点：<code>${esc(mc.domains.join(", "))}</code>` : ""}${mc.count ? ` · ${mc.count} 条` : ""}）`
    : `当前状态：<span class="muted">未设置</span>`;
  body.innerHTML = `<form id="media-cookies-form" autocomplete="off">
    <p class="muted" style="font-size:12.5px;line-height:1.55;margin:0 0 10px">
      用于在云主机访问 <b>B 站</b> 时解除未登录 <code>HTTP 412</code> 风控并自动解锁免费 AI 字幕，或在访问 <b>YouTube</b> 时读取原站字幕。<br>
      Cookies 以 <code>600</code> 权限保存于数据目录固定路径 <code>media-cookies.txt</code>（不入 Git 仓库、按目标域名严格隔离、<b>立即生效免重启</b>，接口永不回传明文）。
    </p>
    <div style="font-size:12.5px;margin-bottom:10px">${statusLine}</div>
    <div class="field">
      <label for="cookies-file-input"><span>方式一：选择导出的 Netscape <code>cookies.txt</code> 文件（可选）</span></label>
      <input type="file" id="cookies-file-input" accept=".txt,text/plain">
    </div>
    <div class="field">
      <label for="cookies-text-input"><span>方式二：直接粘贴 <code>cookies.txt</code> 全文，或浏览器 DevTools 中的 <code>Cookie</code> 字符串</span></label>
      <textarea id="cookies-text-input" rows="6" spellcheck="false" placeholder="示例 1（B 站最简方式，从浏览器开发者工具任意 bilibili.com 请求头复制 Cookie，或仅粘贴）：&#10;SESSDATA=...; bili_jct=...; buvid3=...&#10;&#10;示例 2（浏览器插件导出的标准 Netscape cookies.txt 全文）：&#10;# Netscape HTTP Cookie File&#10;.bilibili.com&#9;TRUE&#9;/&#9;TRUE&#9;...&#9;SESSDATA&#9;..."></textarea>
    </div>
    <div class="field">
      <label for="cookies-domain-hint"><span>纯 <code>key=value</code> 格式时的所属站点（Netscape 文件自带域名可留“自动识别”）</span></label>
      <select id="cookies-domain-hint">
        <option value="">自动识别（根据 SESSDATA / buvid3 / SAPISID 等字段）</option>
        <option value="bilibili.com">B 站（.bilibili.com）</option>
        <option value="youtube.com">YouTube（.youtube.com）</option>
      </select>
    </div>
    <label class="chk" style="margin:6px 0 10px"><input type="checkbox" id="cookies-merge" checked> 保留并合并已保存的其他站点 Cookies（取消勾选则全量覆盖）</label>
    <div id="secret-dlg-msg"></div>
    <div class="dlg-actions" style="justify-content:space-between;flex-wrap:wrap;gap:8px;margin-top:12px">
      <div>${mc.source === "web" ? `<button class="btn ghost small" type="button" id="cookies-clear" title="清除网页保存的 media-cookies.txt">清除网页 Cookies</button>` : ""}</div>
      <div style="display:flex;gap:8px">
        <button class="btn ghost small" type="button" id="cookies-cancel">取消</button>
        <button class="btn small" type="submit" id="cookies-save">保存并立即生效</button>
      </div>
    </div>
  </form>`;

  const fileInput = $("#cookies-file-input");
  const textInput = $("#cookies-text-input");
  const hintSel = $("#cookies-domain-hint");
  const mergeChk = $("#cookies-merge");
  const msgEl = $("#secret-dlg-msg");
  const saveBtn = $("#cookies-save");
  const clearBtn = $("#cookies-clear");
  const setMsg = (txt, err = false) => {
    msgEl.innerHTML = txt ? `<div class="notice ${err ? "err" : ""}">${esc(txt)}</div>` : "";
  };

  $("#cookies-cancel").addEventListener("click", () => dlg.close());
  fileInput.addEventListener("change", async () => {
    const f = fileInput.files?.[0];
    if (!f) return;
    if (f.size > 512 * 1024) {
      setMsg("所选文件超过 512 KB 上限，请仅导出 B 站 / YouTube 站点的 cookies.txt。", true);
      fileInput.value = "";
      return;
    }
    try {
      textInput.value = await f.text();
      setMsg(`已载入本地文件 ${f.name}（${(f.size / 1024).toFixed(1)} KB），点击“保存并立即生效”提交。`);
    } catch (err) {
      setMsg(`读取文件失败：${err.message}`, true);
    }
  });

  if (clearBtn) {
    clearBtn.addEventListener("click", async () => {
      clearBtn.disabled = true; saveBtn.disabled = true;
      setMsg("正在清除网页保存的媒体站点 Cookies…");
      try {
        const res = await api("/api/admin/secrets/media-cookies", {
          method: "PUT",
          headers: { "content-type": "application/json" },
          body: JSON.stringify({ cookies_text: null }),
        });
        S.settings = res;
        renderSettings();
        dlg.close();
        toast("已清除网页保存的媒体站点 Cookies，立即生效。");
      } catch (err) {
        setMsg(`清除失败：${err.message}`, true);
        clearBtn.disabled = false; saveBtn.disabled = false;
      }
    });
  }

  $("#media-cookies-form").addEventListener("submit", async (ev) => {
    ev.preventDefault();
    const raw = textInput.value.trim();
    if (!raw) { setMsg("请先选择 cookies.txt 文件，或粘贴有效的 Cookies 内容。", true); return; }
    saveBtn.disabled = true;
    if (clearBtn) clearBtn.disabled = true;
    saveBtn.textContent = "保存中…";
    setMsg("正在校验并保存媒体站点 Cookies…");
    try {
      const res = await api("/api/admin/secrets/media-cookies", {
        method: "PUT",
        headers: { "content-type": "application/json" },
        body: JSON.stringify({
          cookies_text: raw,
          domain_hint: hintSel.value,
          merge: mergeChk.checked,
        }),
      });
      S.settings = res;
      renderSettings();
      dlg.close();
      const info = res.media_cookies || {};
      const doms = (info.domains || []).join(", ");
      toast(`媒体站点 Cookies 已保存（${doms ? `${doms} · ` : ""}${info.count || 0} 条），立即生效、无需重启！`);
    } catch (err) {
      setMsg(`保存失败：${err.message}`, true);
      saveBtn.disabled = false;
      if (clearBtn) clearBtn.disabled = false;
      saveBtn.textContent = "保存并立即生效";
    }
  });

  dlg.showModal();
  setTimeout(() => textInput.focus(), 30);
}

function openSecretKeyDialog(secretKey) {
  const dlg = $("#secret-dlg");
  const titleEl = $("#secret-dlg-title");
  const body = $("#secret-dlg-body");
  if (!dlg || !body) return;
  const info = SECRET_KEY_INFO[secretKey] || {
    label: secretKey,
    placeholder: `粘贴 ${secretKey}`,
    desc: "密钥将以 <code>600</code> 权限保存于数据目录 <code>secrets.json</code>，保存后立即生效、无需重启，永不回传明文。",
    verifyLabel: "保存后立即测试连通性",
  };
  if (titleEl) titleEl.textContent = `配置 ${secretKey}`;
  const sec = S.settings?.secrets?.[secretKey] || {};
  const statusLine = sec.set
    ? `当前状态：<b class="ok-text">已设置</b>（来源：${sec.source === "web" ? "网页弹窗" : ".env"}${sec.masked ? ` · <code>${esc(sec.masked)}</code>` : ""}）`
    : `当前状态：<span class="muted">未设置</span>`;
  body.innerHTML = `<form id="secret-key-form" autocomplete="off">
    <p class="muted" style="font-size:12.5px;line-height:1.55;margin:0 0 10px">
      ${info.desc}<br>
      密钥以 <code>600</code> 权限写入服务器数据目录 <code>secrets.json</code>（不入 Git 仓库），<b>保存后立即生效、无需重启</b>，升级程序不丢失；接口永不回传明文。
    </p>
    <div style="font-size:12.5px;margin-bottom:10px">${statusLine}</div>
    <div class="field">
      <label for="secret-key-input"><span>新的 ${esc(secretKey)}（${esc(info.label)}）</span></label>
      <input type="password" id="secret-key-input" placeholder="${esc(info.placeholder)}" autocomplete="new-password" spellcheck="false" required>
    </div>
    <label class="chk" style="margin:6px 0"><input type="checkbox" id="secret-key-show"> 显示密钥明文</label>
    <label class="chk" style="margin:6px 0 10px"><input type="checkbox" id="secret-key-verify" checked> ${esc(info.verifyLabel)}</label>
    <div id="secret-dlg-msg"></div>
    <div class="dlg-actions" style="justify-content:space-between;flex-wrap:wrap;gap:8px;margin-top:12px">
      <div>${sec.source === "web" ? `<button class="btn ghost small" type="button" id="secret-key-clear" title="清除网页保存的覆盖密钥，恢复为 .env 中的取值">清除网页密钥</button>` : ""}</div>
      <div style="display:flex;gap:8px">
        <button class="btn ghost small" type="button" id="secret-key-cancel">取消</button>
        <button class="btn small" type="submit" id="secret-key-save">保存并立即生效</button>
      </div>
    </div>
  </form>`;

  const input = $("#secret-key-input");
  const showChk = $("#secret-key-show");
  const verifyChk = $("#secret-key-verify");
  const msgEl = $("#secret-dlg-msg");
  const saveBtn = $("#secret-key-save");
  const clearBtn = $("#secret-key-clear");
  const endpoint = `/api/admin/secrets/${encodeURIComponent(secretKey)}`;
  const setMsg = (txt, err = false, ok = false) => {
    msgEl.innerHTML = txt ? `<div class="notice ${err ? "err" : ""}" style="${ok ? "border-color:#2e7d32;background:#f1f8f2;color:#1b5e20" : ""}">${esc(txt)}</div>` : "";
  };

  showChk.addEventListener("change", () => { input.type = showChk.checked ? "text" : "password"; });
  $("#secret-key-cancel").addEventListener("click", () => dlg.close());

  async function refreshAfterSecret(res) {
    S.settings = res;
    if (S.view === "explore") { S.explore.sources = null; S.explore.cache = {}; openExplore(); return; }
    renderSettings();
    try {
      S.config = await api("/api/config");
      renderProviderSelect();
    } catch { /* ignore */ }
  }

  if (clearBtn) {
    clearBtn.addEventListener("click", async () => {
      clearBtn.disabled = true; saveBtn.disabled = true;
      setMsg("正在清除网页覆盖密钥…");
      try {
        const res = await api(endpoint, {
          method: "PUT",
          headers: { "content-type": "application/json" },
          body: JSON.stringify({ api_key: null, verify: false }),
        });
        await refreshAfterSecret(res);
        dlg.close();
        toast(`已清除网页覆盖的 ${secretKey}（已恢复为 .env 状态），立即生效。`);
      } catch (err) {
        setMsg(`操作失败：${err.message}`, true);
        clearBtn.disabled = false; saveBtn.disabled = false;
      }
    });
  }

  $("#secret-key-form").addEventListener("submit", async (ev) => {
    ev.preventDefault();
    const raw = input.value.trim();
    if (!raw) { setMsg(`请粘贴有效的 ${secretKey}。`, true); return; }
    saveBtn.disabled = true;
    if (clearBtn) clearBtn.disabled = true;
    saveBtn.textContent = verifyChk.checked ? "保存并验证中…" : "保存中…";
    setMsg(verifyChk.checked ? "正在保存密钥并实测连通性与权限…" : "正在保存密钥…");
    try {
      const res = await api(endpoint, {
        method: "PUT",
        headers: { "content-type": "application/json" },
        body: JSON.stringify({ api_key: raw, verify: verifyChk.checked }),
      });
      await refreshAfterSecret(res);
      const v = res.verification;
      if (v && !v.ok) {
        setMsg(`密钥已保存并热生效（${res.secret?.masked || "已脱敏"}），但连通性实测未通过：${v.detail}`, true);
        saveBtn.disabled = false;
        if (clearBtn) clearBtn.disabled = false;
        saveBtn.textContent = "重新保存并验证";
        return;
      }
      dlg.close();
      toast(v?.ok ? `${secretKey} 已保存并验证通过（${v.model}），立即生效、无需重启！` : `${secretKey} 已保存，立即生效、无需重启！`);
    } catch (err) {
      setMsg(`保存失败：${err.message}`, true);
      saveBtn.disabled = false;
      if (clearBtn) clearBtn.disabled = false;
      saveBtn.textContent = "保存并立即生效";
    }
  });

  dlg.showModal();
  setTimeout(() => input.focus(), 30);
}

function renderSettings() {
  const d = S.settings;
  const dls = Object.entries(d.model_choices || {}).map(([p, ms]) => `<datalist id="dl-set-${esc(p)}">${ms.map((m) => `<option value="${esc(m)}">`).join("")}</datalist>`).join("");
  const gsec = d.secrets?.GEMINI_API_KEY || {};
  const mc = d.media_cookies || {};
  $("#main").innerHTML = `<section class="settings">
    <header class="lib-head">
      <div><div class="kicker">管理员</div><h1 class="rep-title">网页设置</h1></div>
      <div class="toolbar">
        <button class="btn ghost small" id="cfg-gemini-key-top" type="button" data-cfg-secret="GEMINI_API_KEY">🔑 ${gsec.set ? "修改 GEMINI_API_KEY" : "配置 GEMINI_API_KEY"}</button>
        <button class="btn ghost small" id="cfg-cookies-top" type="button" data-cfg-cookies="1">🍪 ${mc.set ? "更新媒体 Cookies" : "配置媒体 Cookies"}</button>
        <button class="btn small" id="set-save" type="button" disabled>保存</button>
        <button class="btn ghost small" id="set-reset" type="button" disabled>撤销修改</button>
      </div>
    </header>
    <p class="muted set-intro">这里的修改保存在数据目录的 <code>settings.json</code>，<b>立即生效、无需重启</b>（对之后新开始的剖析生效，正在运行的不受影响），升级程序不会丢失。
      网页上改过的项优先于 .env；点“恢复”即回到 .env / 默认值。${d.updated_at ? `上次修改：${esc(fmtTime(d.updated_at))}${d.updated_by ? `（${esc(d.updated_by)}）` : ""}。` : ""}</p>
    <div class="notice set-msg hidden" id="set-msg" role="status"></div>
    ${d.groups.map((g) => `<section class="set-group"><h3>${esc(g.name)}</h3>${g.fields.map(settingRow).join("")}</section>`).join("")}
    ${readonlyHTML(d.readonly, d.secrets, d.media_cookies)}
    ${dls}
  </section>`;
}

function settingsChanges() {
  const out = {};
  for (const g of S.settings?.groups || []) {
    for (const f of g.fields) {
      const el = document.getElementById(`set-${f.key}`);
      if (!el) continue;
      if (f.kind === "bool") { if (el.checked !== !!f.value) out[f.key] = el.checked; continue; }
      let now = el.value.trim();
      if (LIST_KINDS.includes(f.kind)) now = now.split(/[,，]/).map((x) => x.trim()).filter(Boolean).join(", ");
      if (now !== setValStr(f, f.value)) out[f.key] = now;
    }
  }
  return out;
}

function updateSettingsDirty() {
  const ch = settingsChanges();
  const n = Object.keys(ch).length;
  $$(".set-row").forEach((r) => r.classList.toggle("dirty", r.dataset.row in ch));
  const save = $("#set-save");
  if (save) { save.disabled = !n; save.textContent = n ? `保存（${n} 项）` : "保存"; }
  const reset = $("#set-reset"); if (reset) reset.disabled = !n;
}

async function saveSettings(values) {
  const msg = $("#set-msg");
  try {
    const res = await api("/api/admin/settings", { method: "PUT", headers: { "content-type": "application/json" }, body: JSON.stringify({ values }) });
    S.settings = res;
    renderSettings();
    // 服务商 / 模型菜单、默认轮数等跟着刷新
    try {
      S.config = await api("/api/config");
      $("#rounds-input").value = S.config.default_max_rounds; $("#rounds-val").textContent = S.config.default_max_rounds;
      $("#cfg-line").textContent = `输出语言：${S.config.language}`;
      renderProviderSelect();
    } catch { /* ignore */ }
    toast(res.changed.length ? `已保存 ${res.changed.length} 项，立即生效（对之后新开始的剖析生效）。` : "没有需要保存的改动。");
  } catch (e) {
    msg.classList.remove("hidden"); msg.classList.add("err"); msg.textContent = `保存失败：${e.message}`;
  }
}

async function openSettings() {
  clearTimeout(S.poll);
  S.view = "settings"; S.job = null;
  renderHistory();
  if (!isAdmin()) { $("#main").innerHTML = `<div class="notice err">网页设置需要管理员登录。</div>`; return; }
  $("#main").innerHTML = `<section class="settings"><p class="muted">加载中…</p></section>`;
  try { S.settings = await api("/api/admin/settings"); renderSettings(); } catch (e) { $("#main").innerHTML = `<div class="notice err">${esc(e.message)}</div>`; }
  if (matchMedia("(max-width: 860px)").matches) $("#main").scrollIntoView(); else window.scrollTo(0, 0);  // 手机上内容区在侧栏下方
}

// ------------------------------------------------------------------ 探索：书单 / 论文热榜 → 预填上传表单
S.explore = { sources: null, source: "", option: {}, cache: {}, data: null, error: "", loading: false, seq: 0 };

async function openExplore() {
  clearTimeout(S.poll);
  S.view = "explore"; S.job = null;
  renderHistory();
  const X = S.explore;
  if (!isAdmin()) { $("#main").innerHTML = `<div class="notice err">“探索”用于挑选要剖析的内容，需要管理员登录。</div>`; return; }
  if (!X.sources) {
    $("#main").innerHTML = `<section class="explore"><p class="muted">加载中…</p></section>`;
    try { X.sources = (await api("/api/explore/sources")).sources; }
    catch (e) { $("#main").innerHTML = `<div class="notice err">${esc(e.message)}</div>`; return; }
  }
  if (!X.sources.some((s) => s.key === X.source)) X.source = (X.sources.find((s) => s.enabled) || X.sources[0])?.key || "";
  await loadExplore();
  if (matchMedia("(max-width: 860px)").matches) $("#main").scrollIntoView(); else window.scrollTo(0, 0);
}

const exSrc = () => S.explore.sources?.find((s) => s.key === S.explore.source);
const exOpt = () => { const s = exSrc(); return S.explore.option[s?.key] || s?.options?.[0]?.value || ""; };

async function loadExplore(refresh = false) {
  const X = S.explore; const src = exSrc();
  if (!src || S.view !== "explore") return;
  const ck = `${src.key}|${exOpt()}`;
  X.error = ""; X.data = null;
  if (!src.enabled) { renderExplore(); return; }
  if (!refresh && X.cache[ck]) { X.data = X.cache[ck]; renderExplore(); return; }
  const seq = ++X.seq;
  X.loading = true; renderExplore();
  try {
    const d = await api(`/api/explore/${encodeURIComponent(src.key)}?option=${encodeURIComponent(exOpt())}${refresh ? "&refresh=1" : ""}`);
    if (seq !== X.seq) return;
    X.data = d; X.cache[ck] = d;
  } catch (e) {
    if (seq !== X.seq) return;
    X.error = e.message;
  }
  X.loading = false;
  if (S.view === "explore") renderExplore();
}

function exCard(it, i) {
  const isPaper = it.kind === "paper";
  const links = (it.links || []).map((l) => `<a href="${esc(l.url)}" target="_blank" rel="noopener noreferrer">${esc(l.label)} ↗</a>`).join("");
  const desc = it.description ? `<p class="ex-desc">${esc(it.description)}</p>` : "";
  const actions = isPaper
    ? `${it.ingest_url ? `<button class="btn small" type="button" data-ex-use="${i}" data-mode="url" title="把论文 PDF 网址填入“网址”，直接剖析全文">剖析全文</button>` : ""}
       <button class="btn ghost small" type="button" data-ex-use="${i}" data-mode="text" title="把标题与摘要填入“粘贴”">只剖析摘要</button>`
    : it.ingest_url
    ? `<button class="btn small" type="button" data-ex-use="${i}" data-mode="url" title="公版 / 开放获取图书：把全文网址填入“网址”，直接剖析全文">剖析全文</button>
       ${it.description ? `<button class="btn ghost small" type="button" data-ex-use="${i}" data-mode="text" title="把书名、作者与简介填入“粘贴”">以简介剖析</button>` : ""}`
    : `<button class="btn small" type="button" data-ex-use="${i}" data-mode="file" title="畅销书通常没有公开全文：请上传自己持有的电子书文件">上传电子书</button>
       ${it.description ? `<button class="btn ghost small" type="button" data-ex-use="${i}" data-mode="text" title="把书名、作者与简介填入“粘贴”">以简介剖析</button>` : ""}`;
  return `<article class="ex-card">
    ${it.image ? `<img class="ex-cover ${isPaper ? "paper" : ""}" src="${esc(it.image)}" alt="" loading="lazy" referrerpolicy="no-referrer">` : `<div class="ex-cover ex-ph ${isPaper ? "paper" : ""}">${isPaper ? "论文" : "书"}</div>`}
    <div class="ex-main">
      <div class="ex-title">${it.rank ? `<span class="ex-rank">${esc(it.rank)}</span>` : ""}${it.url ? `<a href="${esc(it.url)}" target="_blank" rel="noopener noreferrer">${esc(it.title)}</a>` : esc(it.title)}</div>
      ${it.authors ? `<div class="ex-auth">${esc(it.authors)}</div>` : ""}
      ${(it.meta || []).length ? `<div class="ex-meta">${it.meta.map((m) => `<span>${esc(m)}</span>`).join("")}</div>` : ""}
      ${desc}
      <div class="ex-actions">${actions}<span class="ex-links">${links}</span></div>
    </div>
  </article>`;
}

function renderExplore() {
  const X = S.explore; const src = exSrc();
  if (!src) { $("#main").innerHTML = `<div class="notice err">没有可用的探索来源。</div>`; return; }
  const group = (kind, name) => `<div class="ex-group"><span class="ex-gname">${name}</span>${X.sources.filter((s) => s.kind === kind).map((s) =>
    `<button type="button" class="ex-src ${s.key === src.key ? "on" : ""} ${s.enabled ? "" : "off"}" data-ex-src="${esc(s.key)}">${esc(s.label)}${s.enabled ? "" : " · 未启用"}</button>`).join("")}</div>`;
  let body = "";
  if (!src.enabled) {
    body = `<div class="notice">${esc(src.label)}需要 <code>${esc(src.needs_key)}</code>。在 developer.nytimes.com 免费注册应用、启用 Books API 后填入即可，保存后立即生效。
      <div style="margin-top:8px"><button class="btn small" type="button" data-cfg-secret="${esc(src.needs_key)}">🔑 配置 ${esc(src.needs_key)}</button></div></div>`;
  } else if (X.loading) {
    body = `<p class="muted ex-loading">正在获取榜单…</p>`;
  } else if (X.error) {
    body = `<div class="notice err">${esc(X.error)}</div>`;
  } else if (X.data) {
    const d = X.data;
    body = `${d.warning ? `<div class="notice err">${esc(d.warning)}</div>` : ""}
      <div class="ex-status muted">${d.list_title ? `${esc(d.list_title)} · ` : ""}${d.items.length} 条${d.note ? ` · ${esc(d.note)}` : ""} · 获取于 ${esc(fmtTime(d.fetched_at))}${d.cached && !d.stale ? "（缓存）" : ""}</div>
      ${d.items.length ? `<div class="ex-list">${d.items.map(exCard).join("")}</div>` : `<p class="muted">这个榜单暂时是空的。</p>`}`;
  }
  $("#main").innerHTML = `<section class="explore">
    <header class="lib-head">
      <div><div class="kicker">探索</div><h1 class="rep-title">从书单与热榜挑选要剖析的内容</h1></div>
      <div class="toolbar">
        ${src.options.length > 1 ? `<select id="ex-option" aria-label="榜单">${src.options.map((o) => `<option value="${esc(o.value)}" ${o.value === exOpt() ? "selected" : ""}>${esc(o.label)}</option>`).join("")}</select>` : ""}
        ${src.enabled ? `<button class="btn ghost small" type="button" data-ex-refresh="1" ${X.loading ? "disabled" : ""}>刷新</button>` : ""}
        ${src.homepage ? `<a class="btn ghost small" href="${esc(src.homepage)}" target="_blank" rel="noopener noreferrer">原站 ↗</a>` : ""}
      </div>
    </header>
    <div class="ex-groups">${group("book", "书单")}${group("paper", "论文热榜")}</div>
    <p class="muted ex-intro">${esc(src.desc)} 论文与公版书可一键把全文网址填入左侧表单；畅销书一般没有公开全文，请上传自己持有的电子书，或先用简介做一次轻量剖析。</p>
    ${body}
  </section>`;
}

function useExploreItem(i, mode) {
  const it = S.explore.data?.items?.[i];
  if (!it) return;
  const src = exSrc();
  const title = it.title || "";
  if (mode === "url" && it.ingest_url) {
    setSrc("url");
    $("#url-input").value = it.ingest_url;
    formMsg(`已填入《${title}》的全文网址。选好服务商与模型后点“开始五阶剖析”。`);
  } else if (mode === "text") {
    setSrc("text");
    $("#title-input").value = title;
    const lines = [
      `${it.kind === "paper" ? "论文" : "书名"}：${title}`,
      it.authors ? `作者：${it.authors}` : "",
      `来源：${src?.label || ""}${it.rank ? ` 第 ${it.rank} 名` : ""}`,
      it.url ? `链接：${it.url}` : "",
      "",
      `${it.kind === "paper" ? "摘要" : "内容简介"}：`,
      it.description || "",
    ].filter((x, k) => x || k === 4);
    $("#text-input").value = lines.join("\n");
    formMsg(it.kind === "paper" ? "已填入标题与摘要。只有摘要时剖析会较浅；想剖析全文请改用“剖析全文”。" : "已填入书名、作者与简介。只有简介时剖析会较浅；如有电子书，请改用“文件”上传全文。");
  } else {
    setSrc("file");
    formMsg(`请选择《${title}》的电子书文件（PDF / EPUB / DOCX / TXT）。`);
    $("#file-input").click();
  }
  const sec = $("#new-section");
  if (matchMedia("(max-width: 860px)").matches) sec?.scrollIntoView({ behavior: "smooth" });
  toast(`已选用：${title}`, 3000);
}

// ------------------------------------------------------------------ routing
function route() {
  const h = decodeURIComponent(location.hash.slice(1)).replace(/\/+$/, "").trim();
  if (h === "library") return openLibrary();
  if (h === "settings") return openSettings();
  if (h === "explore") return openExplore();
  if (h.startsWith("compare/")) return openCompare(h.slice(8));
  if (h && (S.jobs.some((j) => j.id === h) || h === "example" || /^\d{8}-\d{6}-[0-9a-z_-]+$/i.test(h))) {
    if (S.job?.id !== h || S.view !== "job") openJob(h);
    return;
  }
  renderEmpty();
}

// ------------------------------------------------------------------ events
let libSearchTimer = null;
document.addEventListener("click", async (e) => {
  if (e.target.id === "login-btn") { openLogin(); return; }
  if (e.target.id === "logout-btn") { doLogout(); return; }
  if (e.target.id === "set-save") { const ch = settingsChanges(); if (Object.keys(ch).length) await saveSettings(ch); return; }
  if (e.target.id === "set-reset") { renderSettings(); return; }
  const cs = e.target.closest("[data-cfg-secret]");
  if (cs && cs.dataset.cfgSecret) { openSecretKeyDialog(cs.dataset.cfgSecret); return; }
  if (e.target.closest("[data-cfg-cookies]")) { openMediaCookiesDialog(); return; }
  const sr = e.target.closest("[data-set-revert]");
  if (sr) { await saveSettings({ [sr.dataset.setRevert]: null }); return; }
  if (e.target.closest("[data-login-cancel]")) { $("#login-dlg").close(); return; }
  const t = e.target.closest("[data-tab]");
  if (t && !t.disabled) { S.tab = t.dataset.tab; await renderJob(false); return; }
  const v = e.target.closest("[data-ver]");
  if (v) { const [lv, i] = v.dataset.ver.split(":").map(Number); S.versionSel[lv] = i; await renderJob(false); return; }
  const rwv = e.target.closest("[data-rw-ver]");
  if (rwv) {
    const [mode, idxStr] = rwv.dataset.rwVer.split(":");
    const idx = Number(idxStr);
    if (mode === "job") { S.rwVer = idx; await renderJob(false); }
    else if (mode === "compare" && S.cmp) {
      S.cmp.rwVer = idx;
      S.cmp.sig = "";
      $("#main").innerHTML = renderCompare(S.cmp.jobs, S.cmp.rwInfo);
      runMermaid($("#main"));
    }
    return;
  }
  const h = e.target.closest("[data-job]");
  if (h) { openJob(h.dataset.job); return; }
  if (e.target.closest("[data-explore-open]")) { go("explore"); return; }
  const exs = e.target.closest("[data-ex-src]");
  if (exs) { S.explore.source = exs.dataset.exSrc; loadExplore(); return; }
  if (e.target.closest("[data-ex-refresh]")) { loadExplore(true); return; }
  const exu = e.target.closest("[data-ex-use]");
  if (exu) { useExploreItem(Number(exu.dataset.exUse), exu.dataset.mode); return; }
  if (e.target.closest("[data-src]")) { setSrc(e.target.closest("[data-src]").dataset.src); return; }
  if (e.target.closest("[data-quick]")) { S.quick = e.target.closest("[data-quick]").dataset.quick; renderHistory(); return; }
  if (e.target.closest("#open-library, [data-goto-lib]")) { if (location.hash === "#library") openLibrary(); else location.hash = "library"; return; }

  // —— 模型状态 / 对比 / 导出 / 深度改写
  const hc = e.target.closest("[data-hcheck]");
  if (hc) { const [p, m] = splitKey(hc.dataset.hcheck); checkModel(p, m); return; }
  if (e.target.id === "open-health") { openHealth(); return; }
  if (e.target.id === "hcheck-all") { checkAllHealth(); return; }
  const cp = e.target.closest("[data-compare]");
  if (cp) {
    e.stopPropagation();
    const hash = (cp.dataset.compare || "").trim() || docHashOf(S.job);
    if (hash) go(`compare/${hash}`);
    else toast("未获取到原文指纹，请刷新后重试。");
    return;
  }
  if (e.target.id === "cmp-btn") {
    const hash = docHashOf(S.job);
    if (hash) go(`compare/${hash}`);
    else toast("未获取到原文指纹，请刷新后重试。");
    return;
  }
  if (e.target.id === "cmp-retry-btn") {
    if (S.cmp?.spec) openCompare(S.cmp.spec);
    return;
  }
  if (e.target.id === "rerun-btn") { try { await rerunDialog(S.job); } catch (err) { alert(err.message); } return; }
  if (e.target.id === "resume-btn") { try { await busy(e.target, "恢复中…", () => resumeJob(S.job)); } catch (err) { alert(err.message); } return; }
  if (e.target.id === "resume-switch-btn") { try { await resumeJob(S.job, { switchModel: true }); } catch (err) { alert(err.message); } return; }
  const dr = e.target.closest("[data-resume]");
  if (dr) { e.stopPropagation(); try { await busy(dr, "恢复中…", () => resumeJob(dr.dataset.resume)); } catch (err) { alert(err.message); } return; }
  const drs = e.target.closest("[data-resume-switch]");
  if (drs) { e.stopPropagation(); try { await resumeJob(drs.dataset.resumeSwitch, { switchModel: true }); } catch (err) { alert(err.message); } return; }
  if (e.target.id === "cmp-rerun") { const j = S.cmp?.jobs?.[0]; if (j) { try { await rerunDialog(j); } catch (err) { alert(err.message); } } return; }
  if (e.target.id === "exp-html") { try { await exportHTML(S.job, e.target); } catch (err) { alert(`导出失败：${err.message}`); } return; }
  if (e.target.id === "exp-pdf") { try { await exportPDF(S.job, e.target); } catch (err) { alert(`导出失败：${err.message}`); } return; }
  if (e.target.id === "exp-docx") { try { await exportDocx(S.job, e.target); } catch (err) { alert(`导出失败：${err.message}`); } return; }
  if (e.target.id === "cmp-exp-html") { if (S.cmp?.jobs?.length) { try { await exportCompareHTML(S.cmp.jobs, S.cmp.rwInfo, e.target); } catch (err) { alert(`导出失败：${err.message}`); } } return; }
  if (e.target.id === "cmp-exp-pdf") { if (S.cmp?.jobs?.length) { try { await exportComparePDF(S.cmp.jobs, S.cmp.rwInfo, e.target); } catch (err) { alert(`导出失败：${err.message}`); } } return; }
  if (e.target.id === "cmp-exp-docx") { if (S.cmp?.jobs?.length) { try { await exportCompareDocx(S.cmp.jobs, S.cmp.rwInfo, e.target); } catch (err) { alert(`导出失败：${err.message}`); } } return; }
  if (e.target.id === "rewrite-btn") {
    if (S.job?.rewrite && (["queued", "running", "done"].includes(S.job.rewrite.status) || rewriteVersionsOf(S.job.rewrite).length)) {
      S.tab = "rewrite"; await renderJob(false);
      $("#tabs")?.scrollIntoView({ behavior: "smooth", block: "start" });
    } else {
      try { await openJobRewriteDialog(S.job); } catch (err) { alert(err.message); }
    }
    return;
  }
  if (e.target.id === "rw-regen-btn") { try { await openJobRewriteDialog(S.job); } catch (err) { alert(err.message); } return; }
  if (e.target.id === "rw-cancel-btn") {
    if (S.job) { await api(`/api/jobs/${S.job.id}/rewrite/cancel`, { method: "POST" }); toast("正在停止深度改写…"); }
    return;
  }
  if (e.target.id === "rw-copy-btn") { await copyRewriteText(S.job?.rewrite, S.rwVer); return; }
  if (e.target.id === "rw-exp-html") {
    if (S.job?.rewrite) {
      try { await exportRewriteHTML({ mode: "job", rw: S.job.rewrite, verIdx: S.rwVer, origTitle: reportTitle(S.job), sourceJobId: S.job.id, charCount: S.job.document?.char_count, btn: e.target }); }
      catch (err) { alert(`导出失败：${err.message}`); }
    }
    return;
  }
  if (e.target.id === "rw-exp-pdf") {
    if (S.job?.rewrite) {
      try { await exportRewritePDF({ mode: "job", rw: S.job.rewrite, verIdx: S.rwVer, origTitle: reportTitle(S.job), sourceJobId: S.job.id, charCount: S.job.document?.char_count, btn: e.target }); }
      catch (err) { alert(`导出失败：${err.message}`); }
    }
    return;
  }
  if (e.target.id === "rw-exp-docx") {
    if (S.job?.rewrite) {
      try { await exportRewriteDocx({ mode: "job", rw: S.job.rewrite, verIdx: S.rwVer, origTitle: reportTitle(S.job), jobId: S.job.id, charCount: S.job.document?.char_count, btn: e.target }); }
      catch (err) { alert(`导出失败：${err.message}`); }
    }
    return;
  }
  if (e.target.id === "rw-del-btn" || e.target.id === "rw-del-all-btn") {
    if (S.job?.rewrite) {
      try { await deleteJobRewrite(S.job, { version: null }); } catch (err) { alert(`删除失败：${err.message}`); }
    }
    return;
  }
  if (e.target.id === "rw-del-ver-btn") {
    if (S.job?.rewrite) {
      const ver = Number(e.target.dataset.ver);
      try { await deleteJobRewrite(S.job, { version: Number.isFinite(ver) && ver > 0 ? ver : null }); }
      catch (err) { alert(`删除失败：${err.message}`); }
    }
    return;
  }
  if (e.target.id === "cmp-rewrite-btn") {
    if (S.cmp?.rwInfo?.rewrite && (["queued", "running", "done"].includes(S.cmp.rwInfo.rewrite.status) || rewriteVersionsOf(S.cmp.rwInfo.rewrite).length)) {
      $("#cmp-rewrite-sec")?.scrollIntoView({ behavior: "smooth", block: "start" });
    } else if (S.cmp?.jobs?.length) {
      try { await openCompareRewriteDialog(S.cmp.jobs, S.cmp.rwInfo); } catch (err) { alert(err.message); }
    }
    return;
  }
  if (e.target.id === "cmp-rw-regen-btn") {
    if (S.cmp?.jobs?.length) { try { await openCompareRewriteDialog(S.cmp.jobs, S.cmp.rwInfo); } catch (err) { alert(err.message); } }
    return;
  }
  if (e.target.id === "cmp-rw-cancel-btn") {
    if (S.cmp?.jobs?.length) {
      await api("/api/compare/rewrite/cancel", {
        method: "POST",
        headers: { "content-type": "application/json" },
        body: JSON.stringify({ ids: S.cmp.jobs.map((j) => j.id), compare_key: S.cmp.rwInfo?.compare_key || "" }),
      });
      toast("正在停止跨模型深度改写…");
    }
    return;
  }
  if (e.target.id === "cmp-rw-copy-btn") { await copyRewriteText(S.cmp?.rwInfo?.rewrite, S.cmp?.rwVer); return; }
  if (e.target.id === "cmp-rw-exp-html") {
    if (S.cmp?.jobs?.length && S.cmp?.rwInfo?.rewrite) {
      const first = S.cmp.jobs[0];
      try { await exportRewriteHTML({ mode: "compare", rw: S.cmp.rwInfo.rewrite, verIdx: S.cmp.rwVer, origTitle: compareTitle(S.cmp.jobs), sourceJobId: first.id, charCount: first.document?.char_count, btn: e.target }); }
      catch (err) { alert(`导出失败：${err.message}`); }
    }
    return;
  }
  if (e.target.id === "cmp-rw-exp-pdf") {
    if (S.cmp?.jobs?.length && S.cmp?.rwInfo?.rewrite) {
      const first = S.cmp.jobs[0];
      try { await exportRewritePDF({ mode: "compare", rw: S.cmp.rwInfo.rewrite, verIdx: S.cmp.rwVer, origTitle: compareTitle(S.cmp.jobs), sourceJobId: first.id, charCount: first.document?.char_count, btn: e.target }); }
      catch (err) { alert(`导出失败：${err.message}`); }
    }
    return;
  }
  if (e.target.id === "cmp-rw-exp-docx") {
    if (S.cmp?.jobs?.length && S.cmp?.rwInfo?.rewrite) {
      const first = S.cmp.jobs[0];
      try { await exportRewriteDocx({ mode: "compare", rw: S.cmp.rwInfo.rewrite, verIdx: S.cmp.rwVer, origTitle: compareTitle(S.cmp.jobs), compareIds: S.cmp.jobs.map((j) => j.id), charCount: first.document?.char_count, btn: e.target }); }
      catch (err) { alert(`导出失败：${err.message}`); }
    }
    return;
  }
  if (e.target.id === "cmp-rw-del-btn" || e.target.id === "cmp-rw-del-all-btn") {
    if (S.cmp?.jobs?.length && S.cmp?.rwInfo?.rewrite) {
      try { await deleteCompareRewrite(S.cmp.jobs, S.cmp.rwInfo, { version: null }); }
      catch (err) { alert(`删除失败：${err.message}`); }
    }
    return;
  }
  if (e.target.id === "cmp-rw-del-ver-btn") {
    if (S.cmp?.jobs?.length && S.cmp?.rwInfo?.rewrite) {
      const ver = Number(e.target.dataset.ver);
      try { await deleteCompareRewrite(S.cmp.jobs, S.cmp.rwInfo, { version: Number.isFinite(ver) && ver > 0 ? ver : null }); }
      catch (err) { alert(`删除失败：${err.message}`); }
    }
    return;
  }

  // —— 资料库
  const star = e.target.closest("[data-star]");
  if (star) {
    e.stopPropagation();
    const j = S.jobs.find((x) => x.id === star.dataset.star);
    if (j) { await saveLibrary(j.id, { starred: !j.starred }); await loadHistory(); }
    return;
  }
  if (e.target.closest("[data-check]")) { return; } // 由 change 事件处理
  const fm = e.target.closest("[data-facet-more]");
  if (fm) { const L = libState(); const k = fm.dataset.facetMore; L.more.has(k) ? L.more.delete(k) : L.more.add(k); renderLibrary(); return; }
  const fc = e.target.closest("[data-facet-clear]");
  if (fc) { const L = libState(); delete L.sel[fc.dataset.facetClear]; L.limit = 200; saveLibState(); renderLibrary(); return; }
  const uf = e.target.closest("[data-unfacet]");
  if (uf) { const L = libState(); L.sel[uf.dataset.unfacet]?.delete(uf.dataset.v); saveLibState(); renderLibrary(); return; }
  if (e.target.id === "lib-clear") { const L = libState(); L.sel = {}; L.q = ""; saveLibState(); renderLibrary(); return; }
  if (e.target.closest("[data-lib-more]")) { libState().limit += 200; renderLibrary(); return; }
  if (e.target.closest("[data-dismiss-notice]")) { libState().notice = ""; renderLibrary(); return; }
  const bk = e.target.closest("[data-bulk]");
  if (bk) { try { await bulkAction(bk.dataset.bulk); } catch (err) { alert(err.message); } return; }
  if (e.target.id === "lib-import") { $("#import-input").click(); return; }
  const row = e.target.closest("[data-open]");
  if (row && !e.target.closest("input, button, a, label")) { openJob(row.dataset.open); return; }

  // —— 报告页
  if (e.target.id === "cancel-btn") {
    await api(`/api/jobs/${S.job.id}/cancel`, { method: "POST" });
    toast("正在停止当前调用并保存断点，稍后可随时点“继续剖析”恢复。");
    return;
  }
  if (e.target.id === "del-btn" && confirm("删除这份剖析记录？删除后无法恢复，建议先导出 JSON 备份。")) {
    await api(`/api/jobs/${S.job.id}`, { method: "DELETE" }); history.replaceState(null, "", "#"); await loadHistory(); renderEmpty();
    return;
  }
  if (e.target.id === "vis-btn") {
    try {
      const want = S.job.visibility === "private" ? "public" : "private";
      const res = await api(`/api/jobs/${S.job.id}/library`, { method: "PATCH", headers: { "content-type": "application/json" }, body: JSON.stringify({ visibility: want }) });
      S.job.visibility = res.visibility; $("#head").innerHTML = header(S.job); loadHistory();
      toast(res.visibility === "public" ? (S.job.status === "done" ? "已设为访客可见：未登录的访客也能浏览和导出这条记录。" : "已设为访客可见：完成后访客即可浏览。") : "已设为仅管理员可见：访客看不到这条记录。");
    } catch (err) { alert(err.message); }
    return;
  }
  if (e.target.id === "star-btn") { await saveLibrary(S.job.id, { starred: !S.job.library?.starred }); $("#head").innerHTML = header(S.job); loadHistory(); return; }
  if (e.target.id === "org-btn") { S.orgOpen = !S.orgOpen; $("#head").innerHTML = header(S.job); return; }
  if (e.target.id === "org-cancel") { S.orgOpen = false; $("#head").innerHTML = header(S.job); return; }
  const sg = e.target.closest("[data-sugg]");
  if (sg) { const inp = $("#org-tags"); inp.value = [inp.value.trim(), sg.dataset.sugg].filter(Boolean).join(", "); sg.remove(); return; }
  if (e.target.id === "org-save") {
    try {
      await saveLibrary(S.job.id, { title: $("#org-title").value, shelf: $("#org-shelf").value, tags: $("#org-tags").value, note: $("#org-note").value });
      S.orgOpen = false; $("#head").innerHTML = header(S.job); loadHistory();
    } catch (err) { alert(err.message); }
  }
});

document.addEventListener("change", (e) => {
  if (e.target.matches("[data-set]")) { updateSettingsDirty(); return; }
  if (e.target.id === "ex-option") { S.explore.option[S.explore.source] = e.target.value; loadExplore(); return; }
  const L = S.lib;
  if (e.target.matches("[data-facet]")) {
    const k = e.target.dataset.facet; L.sel[k] = L.sel[k] || new Set();
    e.target.checked ? L.sel[k].add(e.target.value) : L.sel[k].delete(e.target.value);
    L.limit = 200; saveLibState(); renderLibrary(); return;
  }
  if (e.target.matches("[data-check]")) {
    e.target.checked ? L.checked.add(e.target.dataset.check) : L.checked.delete(e.target.dataset.check);
    renderLibrary(); return;
  }
  if (e.target.id === "lib-check-all") {
    const items = libFiltered();
    if (e.target.checked) items.forEach((j) => L.checked.add(j.id)); else items.forEach((j) => L.checked.delete(j.id));
    renderLibrary(); return;
  }
  if (e.target.id === "lib-sort") { L.sort = e.target.value; saveLibState(); renderLibrary(); return; }
  if (e.target.id === "lib-group") { L.group = e.target.value; saveLibState(); renderLibrary(); return; }
  if (e.target.id === "lib-detail") { L.detail = e.target.checked; saveLibState(); renderLibrary(); return; }
  if (e.target.id === "import-input") { const files = [...e.target.files]; e.target.value = ""; importFiles(files); return; }
  if (e.target.id === "provider-select") { LS.set("provider", e.target.value); renderModelSelect(); return; }
  if (e.target.id === "model-select") { $("#model-custom-wrap").classList.toggle("hidden", e.target.value !== CUSTOM); saveModelChoice(); renderHealthLine(); renderCmpList(); return; }
  if (e.target.matches("[data-cmp]")) {
    const set = new Set(LS.get("cmpExtra", []));
    e.target.checked ? set.add(e.target.dataset.cmp) : set.delete(e.target.dataset.cmp);
    LS.set("cmpExtra", [...set]); renderCmpList(); return;
  }
  if (e.target.id === "strict-input") { LS.set("strict", e.target.checked); }
});

document.addEventListener("input", (e) => {
  if (e.target.matches("[data-set]")) { updateSettingsDirty(); return; }
  if (e.target.id === "side-search") { renderHistory(); return; }
  if (e.target.id === "model-custom") { saveModelChoice(); renderHealthLine(); return; }
  if (e.target.id === "lib-search") {
    clearTimeout(libSearchTimer);
    const val = e.target.value;
    libSearchTimer = setTimeout(() => { const L = libState(); L.q = val; L.limit = 200; saveLibState(); S._libFocus = true; renderLibrary(); }, 160);
  }
});

document.addEventListener("keydown", (e) => {
  if (e.key === "Enter" && e.target.id === "side-search") {
    // 回车：把侧栏的搜索带到资料库里查看全部结果
    libState().q = e.target.value; saveLibState();
    if (location.hash === "#library") openLibrary(); else location.hash = "library";
  }
  if (e.key === "/" && !e.target.closest("input, textarea, select") && S.view === "library") { e.preventDefault(); $("#lib-search")?.focus(); }
});

document.addEventListener("submit", (e) => {
  if (e.target.matches("[data-login-form]")) { e.preventDefault(); doLogin(e.target); }
});

function bindForm() {
  $("#analyze-form").addEventListener("submit", submit);
  $("#rounds-input").addEventListener("input", (e) => { $("#rounds-val").textContent = e.target.value; });
  const input = $("#file-input"), drop = $("#drop");
  const setFile = (f) => { S.file = f; $("#fname").textContent = f ? `${f.name} · ${(f.size / 1024 / 1024).toFixed(2)} MB` : ""; };
  input.addEventListener("change", () => setFile(input.files[0]));
  ["dragenter", "dragover"].forEach((ev) => drop.addEventListener(ev, (e) => { e.preventDefault(); drop.classList.add("over"); }));
  ["dragleave", "drop"].forEach((ev) => drop.addEventListener(ev, (e) => { e.preventDefault(); drop.classList.remove("over"); }));
  drop.addEventListener("drop", (e) => { const f = e.dataTransfer.files[0]; if (f) setFile(f); });
}

async function init() {
  bindForm();
  S.quick = "all";
  try { S.session = await api("/api/session"); } catch { S.session = { role: "guest", public_access: true }; }
  document.body.classList.toggle("guest", !isAdmin());
  renderAccount();
  if (!isAdmin() && S.session.public_access === false) { renderPrivateLogin(); return; }
  const [fw, cfg] = await Promise.all([api("/api/framework"), api("/api/config")]);
  S.orders = fw.orders; S.labels = fw.labels; S.config = cfg;
  S.health = { ...(cfg.health || {}) };
  $("#rounds-input").value = cfg.default_max_rounds; $("#rounds-val").textContent = cfg.default_max_rounds;
  $("#cfg-line").textContent = `输出语言：${cfg.language}`;
  if (isAdmin()) {
    $("#strict-input").checked = LS.get("strict", cfg.strict_orders !== false);
    renderProviderSelect();
  } else {
    renderGuestIntro();
  }
  await loadHistory();
  window.addEventListener("hashchange", route);
  route();
}

init();
