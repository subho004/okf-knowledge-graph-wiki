"use strict";

// ---------- API ----------
const V1 = "/api/v1";

async function unwrap(res) {
  const body = await res.json();
  if (!res.ok || body.status === "error") {
    throw new Error(body.message || `Request failed (${res.status})`);
  }
  return body.data;
}
const api = {
  listProjects: () => fetch(`${V1}/projects?page_size=100`).then(unwrap),
  getProject: (id) => fetch(`${V1}/projects/${id}/details`).then(unwrap),
  createProject: (name, description, files) => {
    const form = new FormData();
    form.append("name", name);
    form.append("description", description);
    files.forEach((f) => form.append("files", f));
    return fetch(`${V1}/projects`, { method: "POST", body: form }).then(unwrap);
  },
  listPages: (id) => fetch(`${V1}/projects/${id}/pages?page_size=100`).then(unwrap),
  getPage: (id, slug) => fetch(`${V1}/projects/${id}/pages/${slug}`).then(unwrap),
  getGraph: (id) => fetch(`${V1}/projects/${id}/graph`).then(unwrap),
  health: (id) => fetch(`${V1}/projects/${id}/health`).then(unwrap),
  jobStream: (jobId) => `${V1}/jobs/${jobId}/stream`,
  chatStream: (id, q) => `${V1}/projects/${id}/chat/stream?q=${encodeURIComponent(q)}`,
};

// ---------- Helpers ----------
const $ = (sel, root = document) => root.querySelector(sel);
const main = $("#main");
const state = { projectId: null, projectName: "", pages: [], selectedSlug: null };

function esc(s) {
  return String(s ?? "").replace(/[&<>"']/g, (c) =>
    ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c]),
  );
}
function badgeClass(score) {
  return score >= 0.8 ? "green" : score >= 0.5 ? "yellow" : "red";
}
const TYPE_COLORS = {
  service: "#5b8cff",
  database: "#e3873c",
  api: "#3fb950",
  queue: "#b57edc",
  worker: "#4bc4c4",
  glossary: "#8b94ad",
};
const REL_COLORS = {
  CALLS: "#5b8cff",
  READS_FROM: "#e3873c",
  PUBLISHES_TO: "#b57edc",
  USES: "#4bc4c4",
  EXPOSES: "#3fb950",
};
const relColor = (r) => REL_COLORS[r] || "#5b6484";

// ---------- Router ----------
const PROJECT_VIEWS = new Set(["explorer", "graph", "chat", "health"]);
let activeSSE = null;

function closeSSE() {
  if (activeSSE) { activeSSE.close(); activeSSE = null; }
}

function setView(view, arg) {
  closeSSE();
  document.querySelectorAll(".nav-link").forEach((a) =>
    a.classList.toggle("active", a.dataset.view === view),
  );
  const views = {
    projects: renderProjects,
    upload: renderUpload,
    processing: renderProcessing,
    explorer: renderExplorer,
    graph: renderGraph,
    chat: renderChat,
    health: renderHealth,
  };
  (views[view] || renderProjects)(arg);
}

function openProject(id, name) {
  state.projectId = id;
  state.projectName = name || "Project";
  state.selectedSlug = null;
  $("#nav-project").classList.remove("hidden");
  $("#nav-project-name").textContent = state.projectName;
  setView("explorer");
}

document.querySelectorAll(".nav-link").forEach((a) => {
  a.addEventListener("click", () => {
    const v = a.dataset.view;
    if (PROJECT_VIEWS.has(v) && !state.projectId) return;
    setView(v);
  });
});

// ---------- Projects ----------
async function renderProjects() {
  main.innerHTML = `
    <div class="page-header spread">
      <div><h1>Projects</h1><p>Upload knowledge artifacts and explore the generated OKF bundle.</p></div>
      <button class="btn" id="new-btn">➕ New Project</button>
    </div>
    <div id="projects-list" class="muted">Loading…</div>`;
  $("#new-btn").onclick = () => setView("upload");
  try {
    const data = await api.listProjects();
    const list = $("#projects-list");
    if (!data.items.length) {
      list.className = "";
      list.innerHTML = `<div class="center-empty card">No projects yet. Create one to get started.
        <button class="btn" id="empty-new">Upload files</button></div>`;
      $("#empty-new").onclick = () => setView("upload");
      return;
    }
    list.className = "grid";
    list.innerHTML = data.items
      .map((p) => {
        const cls = p.status === "complete" ? "green" : p.status === "error" ? "red" : "yellow";
        const health = p.status === "complete"
          ? `<span class="badge ${badgeClass(p.health_score)}">Health ${Math.round(p.health_score * 100)}%</span>` : "";
        return `<div class="card proj" data-id="${p.id}" data-name="${esc(p.name)}" data-status="${p.status}" style="cursor:pointer">
          <div class="spread"><h3 style="margin:0">${esc(p.name)}</h3><span class="badge ${cls}">${p.status}</span></div>
          <p class="muted" style="min-height:34px">${esc(p.description) || "No description"}</p>
          <div class="spread"><span class="faint">${new Date(p.created_at + "Z").toLocaleString()}</span>${health}</div>
        </div>`;
      })
      .join("");
    list.querySelectorAll(".proj").forEach((c) => {
      c.onclick = () => {
        if (c.dataset.status === "complete") openProject(c.dataset.id, c.dataset.name);
        else { state.projectName = c.dataset.name; state.projectId = c.dataset.id; renderProcessingFor(c.dataset.id); }
      };
    });
  } catch (e) {
    $("#projects-list").innerHTML = `<div class="badge red">${esc(e.message)}</div>`;
  }
}

// ---------- Upload ----------
function renderUpload() {
  const files = [];
  main.innerHTML = `
    <div class="page-header"><h1>New Project</h1><p>Drop your files, name the project, and start processing.</p></div>
    <div class="card" style="max-width:720px">
      <div class="dropzone" id="dz">
        <div style="font-size:30px">📤</div>
        <div style="font-weight:600">Drag &amp; drop files here, or click to browse</div>
        <div class="faint" style="margin-top:6px;font-size:12px">ZIP, PDF, DOCX, PPTX, XLSX, Swagger/OpenAPI, SQL DDL, Markdown</div>
        <input type="file" id="file-input" multiple hidden />
      </div>
      <div id="chips"></div>
      <div style="margin-top:18px;display:grid;gap:12px">
        <div><label class="field">Project name</label><input class="input" id="name" placeholder="Acme Corp Backend" /></div>
        <div><label class="field">Description (optional)</label><textarea class="textarea" id="desc" placeholder="What is this knowledge base about?"></textarea></div>
      </div>
      <div id="err"></div>
      <div class="row" style="margin-top:18px">
        <button class="btn" id="start" disabled>Start Processing</button>
        <span class="faint" id="count">0 file(s) added</span>
      </div>
    </div>`;

  const dz = $("#dz"), input = $("#file-input"), chips = $("#chips"), start = $("#start");
  const refresh = () => {
    chips.innerHTML = files
      .map((f, i) => `<span class="chip">${esc(f.name)} <button data-i="${i}">✕</button></span>`)
      .join("");
    chips.querySelectorAll("button").forEach((b) =>
      (b.onclick = () => { files.splice(+b.dataset.i, 1); refresh(); }));
    $("#count").textContent = `${files.length} file(s) added`;
    start.disabled = !($("#name").value.trim() && files.length);
  };
  const add = (list) => { for (const f of list) files.push(f); refresh(); };

  dz.onclick = () => input.click();
  input.onchange = () => add(input.files);
  dz.ondragover = (e) => { e.preventDefault(); dz.classList.add("active"); };
  dz.ondragleave = () => dz.classList.remove("active");
  dz.ondrop = (e) => { e.preventDefault(); dz.classList.remove("active"); add(e.dataTransfer.files); };
  $("#name").oninput = refresh;

  start.onclick = async () => {
    start.disabled = true; start.textContent = "Starting…";
    try {
      const res = await api.createProject($("#name").value.trim(), $("#desc").value.trim(), files);
      state.projectId = res.project_id;
      state.projectName = $("#name").value.trim();
      renderProcessing(res.job_id);
    } catch (e) {
      $("#err").innerHTML = `<div class="badge red" style="margin-top:12px">${esc(e.message)}</div>`;
      start.disabled = false; start.textContent = "Start Processing";
    }
  };
}

// ---------- Processing (SSE) ----------
const STAGES = ["Source Adapter", "Structure Analyzer", "Dependency Graph",
  "LLM Concept Extractor", "Knowledge Linker", "OKF Page Generator", "Embedder & Indexer"];

async function renderProcessingFor(projectId) {
  // Entered from a still-processing project card: poll status then stream.
  try {
    const p = await api.getProject(projectId);
    if (p.status === "complete") return openProject(projectId, p.name);
  } catch (_) { /* fall through to view */ }
  renderProcessing(null);
}

function renderProcessing(jobId) {
  main.innerHTML = `
    <div class="page-header"><h1>Processing</h1><p>Running the 7-stage pipeline. This updates live over SSE.</p></div>
    <div class="card" style="max-width:640px">
      <div id="stages">${STAGES.map((s, i) =>
        `<div class="stage" data-stage="${i + 1}">
           <span class="stage-icon">○</span>
           <div style="flex:1">
             <div class="spread"><span class="s-label faint">Stage ${i + 1}: ${s}</span><span class="s-count faint"></span></div>
             <div class="progress-bar hidden"><span style="width:0%"></span></div>
           </div>
         </div>`).join("")}</div>
      <div id="status" class="row" style="margin-top:16px"><span class="spinner"></span> <span class="muted">Working…</span></div>
    </div>`;

  if (!jobId) { $("#status").innerHTML = `<span class="muted">Reconnecting… open the project from Projects when ready.</span>`; return; }

  const setStage = (cur, prog, done, total, finished) => {
    document.querySelectorAll(".stage").forEach((row) => {
      const n = +row.dataset.stage;
      const icon = $(".stage-icon", row), label = $(".s-label", row);
      const bar = $(".progress-bar", row), count = $(".s-count", row);
      const isDone = finished || n < cur, isActive = !isDone && n === cur;
      icon.textContent = isDone ? "✅" : isActive ? "⏳" : "○";
      label.className = isDone || isActive ? "s-label" : "s-label faint";
      bar.classList.toggle("hidden", !isActive);
      if (isActive) { $("span", bar).style.width = `${(prog || 0) * 100}%`; count.textContent = total ? `${done}/${total}` : ""; }
      else count.textContent = "";
    });
  };

  const es = new EventSource(api.jobStream(jobId));
  activeSSE = es;
  es.addEventListener("progress", (e) => {
    const d = JSON.parse(e.data);
    setStage(d.stage, d.stage_progress, d.items_done, d.items_total, false);
    $("#status").innerHTML = `<span class="spinner"></span> <span class="muted">${
      d.eta_seconds != null ? `~${d.eta_seconds}s remaining` : "Working…"}</span>`;
  });
  es.addEventListener("complete", () => {
    setStage(8, 1, 0, 0, true);
    $("#status").innerHTML = `<span class="badge green">Complete — opening explorer…</span>`;
    es.close();
    setTimeout(() => openProject(state.projectId, state.projectName), 900);
  });
  es.addEventListener("error", (e) => {
    if (e.data) {
      let msg = "Failed"; try { msg = JSON.parse(e.data).message; } catch (_) {}
      $("#status").innerHTML = `<span class="badge red">${esc(msg)}</span>`;
      es.close();
    }
  });
}

// ---------- Explorer ----------
async function renderExplorer(slug) {
  main.innerHTML = `
    <div class="page-header"><h1>Knowledge Explorer</h1><p>Browse the generated OKF pages. Wiki-links navigate between pages.</p></div>
    <div class="explorer">
      <div class="tree card" id="tree"><div class="muted">Loading…</div></div>
      <div id="reader" style="overflow:hidden;display:flex;flex-direction:column">
        <div class="center-empty">Select a page to read it.</div>
      </div>
    </div>`;
  try {
    const data = await api.listPages(state.projectId);
    state.pages = data.items;
    const groups = {};
    for (const p of data.items) (groups[p.type] ||= []).push(p);
    const tree = $("#tree");
    tree.innerHTML = Object.entries(groups)
      .map(([type, items]) => `<div class="label">${esc(type)}</div>` +
        items.map((p) => `<div class="tree-item" data-slug="${esc(p.slug)}">${esc(p.title)}</div>`).join(""))
      .join("");
    tree.querySelectorAll(".tree-item").forEach((it) =>
      (it.onclick = () => selectPage(it.dataset.slug)));
    const first = slug || (data.items[0] && data.items[0].slug);
    if (first) selectPage(first);
  } catch (e) {
    $("#tree").innerHTML = `<div class="badge red">${esc(e.message)}</div>`;
  }
}

async function selectPage(slug) {
  state.selectedSlug = slug;
  document.querySelectorAll(".tree-item").forEach((it) =>
    it.classList.toggle("active", it.dataset.slug === slug));
  const reader = $("#reader");
  reader.innerHTML = `<div class="muted">Loading…</div>`;
  try {
    const page = await api.getPage(state.projectId, slug);
    reader.innerHTML = `
      <div class="spread" style="margin-bottom:10px">
        <span class="faint">${esc(page.slug)}</span>
        <span class="badge ${badgeClass(page.freshness_score)}">Freshness ${Math.round(page.freshness_score * 100)}%</span>
      </div>
      <div class="markdown" id="md"></div>`;
    renderMarkdown($("#md"), page.content_md);
  } catch (e) {
    reader.innerHTML = `<div class="badge red">${esc(e.message)}</div>`;
  }
}

function stripFrontmatter(md) {
  if (md.startsWith("---")) {
    const end = md.indexOf("\n---", 3);
    if (end !== -1) return md.slice(md.indexOf("\n", end + 1) + 1);
  }
  return md;
}

function renderMarkdown(container, md) {
  container.innerHTML = window.marked.parse(stripFrontmatter(md));
  // Render mermaid code blocks.
  container.querySelectorAll("code.language-mermaid").forEach(async (code, i) => {
    const pre = code.closest("pre");
    try {
      const { svg } = await window.mermaid.render(`mmd-${Date.now()}-${i}`, code.textContent);
      const div = document.createElement("div");
      div.style.textAlign = "center";
      div.innerHTML = svg;
      pre.replaceWith(div);
    } catch (_) { /* leave as code */ }
  });
  // Intercept wiki-links (../services/x.md) -> internal navigation.
  container.querySelectorAll("a").forEach((a) => {
    const href = a.getAttribute("href") || "";
    if (href.endsWith(".md")) {
      a.onclick = (e) => { e.preventDefault(); selectPage(href.replace(/^\.\.\//, "").replace(/\.md$/, "")); };
    } else if (href.startsWith("http")) {
      a.target = "_blank"; a.rel = "noreferrer";
    }
  });
}

// ---------- Graph (SVG) ----------
const COL_ORDER = ["glossary", "database", "queue", "worker", "service", "api"];

async function renderGraph() {
  main.innerHTML = `
    <div class="page-header spread" style="align-items:flex-start">
      <div><h1>Dependency Graph</h1><p>Click a node to open its OKF page.</p></div>
      <div style="display:flex;flex-direction:column;gap:8px;align-items:flex-end">
        <div class="legend">${COL_ORDER.map((t) =>
          `<span><span class="dot" style="background:${TYPE_COLORS[t]}"></span>${t}</span>`).join("")}</div>
        <div class="legend">${Object.entries(REL_COLORS).map(([r, c]) =>
          `<span><span class="dot" style="background:${c}"></span>${r}</span>`).join("")}</div>
      </div>
    </div>
    <div class="graph-wrap" id="gwrap"><div class="muted" style="padding:20px">Loading graph…</div></div>`;
  try {
    const g = await api.getGraph(state.projectId);
    drawGraph($("#gwrap"), g);
  } catch (e) {
    $("#gwrap").innerHTML = `<div class="badge red" style="margin:20px">${esc(e.message)}</div>`;
  }
}

function drawGraph(wrap, g) {
  if (!g.nodes.length) { wrap.innerHTML = `<div class="center-empty">No graph nodes.</div>`; return; }
  const COL_W = 200, ROW_H = 74, PAD = 40, NW = 150, NH = 40;
  const cols = {};
  COL_ORDER.forEach((t) => (cols[t] = []));
  g.nodes.forEach((n) => { (cols[n.type] || (cols[n.type] = [])).push(n); });
  const pos = {};
  let colIndex = 0, maxRows = 0;
  const orderedTypes = Object.keys(cols).filter((t) => cols[t].length);
  orderedTypes.forEach((t) => {
    cols[t].forEach((n, r) => {
      pos[n.id] = { x: PAD + colIndex * COL_W, y: PAD + r * ROW_H, node: n };
    });
    maxRows = Math.max(maxRows, cols[t].length);
    colIndex++;
  });
  const width = Math.max(PAD * 2 + colIndex * COL_W, 600);
  const height = PAD * 2 + maxRows * ROW_H;

  // Colour edges by relationship instead of labelling each one (too dense).
  const edges = g.links.map((l) => {
    const s = pos[l.source], t = pos[l.target];
    if (!s || !t) return "";
    const x1 = s.x + NW / 2, y1 = s.y + NH, x2 = t.x + NW / 2, y2 = t.y;
    const c = relColor(l.relationship);
    return `<line x1="${x1}" y1="${y1}" x2="${x2}" y2="${y2}" stroke="${c}" stroke-width="1.5" stroke-opacity="0.5" marker-end="url(#arrow-${c.slice(1)})"/>`;
  }).join("");

  const usedColors = [...new Set(g.links.map((l) => relColor(l.relationship)))];
  const markers = usedColors
    .map((c) => `<marker id="arrow-${c.slice(1)}" markerWidth="8" markerHeight="8" refX="7" refY="3" orient="auto">
      <path d="M0,0 L6,3 L0,6 Z" fill="${c}"/></marker>`)
    .join("");

  const nodes = Object.values(pos).map(({ x, y, node }) => {
    const color = TYPE_COLORS[node.type] || TYPE_COLORS.glossary;
    const label = node.label.length > 20 ? node.label.slice(0, 19) + "…" : node.label;
    return `<g class="gnode" data-slug="${esc(node.okf_slug || "")}">
      <rect x="${x}" y="${y}" width="${NW}" height="${NH}" rx="8" fill="${color}" stroke="rgba(255,255,255,.2)"/>
      <text x="${x + NW / 2}" y="${y + NH / 2 + 4}" fill="#fff" font-size="12" font-weight="600" text-anchor="middle">${esc(label)}</text>
    </g>`;
  }).join("");

  wrap.innerHTML = `<svg width="${width}" height="${height}" xmlns="http://www.w3.org/2000/svg">
    <defs>${markers}</defs>
    ${edges}${nodes}</svg>`;
  wrap.querySelectorAll(".gnode").forEach((n) =>
    (n.onclick = () => { if (n.dataset.slug) openProject(state.projectId, state.projectName), setView("explorer", n.dataset.slug); }));
}

// ---------- Chat (SSE) ----------
function renderChat() {
  main.innerHTML = `
    <div class="page-header"><h1>Ask the Knowledge Base</h1><p>Answers are grounded in your OKF pages and cite their sources.</p></div>
    <div class="chat">
      <div class="chat-log" id="log"><div class="center-empty">Try: “What does the payment service depend on?”</div></div>
      <div class="chat-input">
        <input class="input" id="q" placeholder="Type your question…" />
        <button class="btn" id="send">Send</button>
      </div>
    </div>`;
  const log = $("#log"), input = $("#q"), send = $("#send");
  const scroll = () => (log.scrollTop = log.scrollHeight);

  const ask = () => {
    const q = input.value.trim();
    if (!q || send.disabled) return;
    if (log.querySelector(".center-empty")) log.innerHTML = "";
    input.value = "";
    send.disabled = true; input.disabled = true;
    log.insertAdjacentHTML("beforeend", `<div class="msg user">${esc(q)}</div>`);
    const bubble = document.createElement("div");
    bubble.className = "msg assistant";
    const contentEl = document.createElement("div");
    contentEl.style.whiteSpace = "normal";
    contentEl.textContent = "…";
    bubble.appendChild(contentEl);
    log.appendChild(bubble); scroll();

    let answer = "";
    const es = new EventSource(api.chatStream(state.projectId, q));
    activeSSE = es;
    es.onmessage = (e) => {
      const d = JSON.parse(e.data);
      if (d.type === "delta") { answer += d.content || ""; contentEl.innerHTML = window.marked.parse(answer); scroll(); }
      else if (d.type === "done") {
        if (d.sources && d.sources.length) {
          const src = document.createElement("div");
          src.className = "sources";
          src.textContent = "Sources: " + d.sources.join(" · ");
          bubble.appendChild(src);
        }
        es.close(); send.disabled = false; input.disabled = false; input.focus(); scroll();
      }
    };
    es.onerror = () => { es.close(); send.disabled = false; input.disabled = false; if (!answer) contentEl.textContent = "⚠ Stream error"; };
  };
  send.onclick = ask;
  input.onkeydown = (e) => e.key === "Enter" && ask();
  input.focus();
}

// ---------- Health ----------
async function renderHealth() {
  main.innerHTML = `
    <div class="page-header"><h1>Documentation Health</h1><p>Coverage, links, and freshness across the knowledge base.</p></div>
    <div id="health" class="muted">Loading…</div>`;
  try {
    const h = await api.health(state.projectId);
    const bar = (label, v) => {
      const color = v >= 0.8 ? "var(--success)" : v >= 0.5 ? "var(--warning)" : "var(--danger)";
      return `<div class="metric card"><span class="faint">${label}</span><span class="value">${Math.round(v * 100)}%</span>
        <div class="progress-bar"><span style="width:${Math.round(v * 100)}%;background:${color}"></span></div></div>`;
    };
    $("#health").className = "";
    $("#health").innerHTML = `
      <div class="spread" style="margin-bottom:18px">
        <div><div class="faint">Overall Score</div><div style="font-size:40px;font-weight:700">${Math.round(h.score * 100)}%</div></div>
        <div class="faint">${h.total_pages} pages</div>
      </div>
      <div class="grid" style="margin-bottom:20px">${bar("Coverage", h.coverage)}${bar("Link Health", h.link_health)}${bar("Avg Freshness", h.avg_freshness)}</div>
      <div class="card"><h3>Issues (${h.issues.length})</h3>${
        h.issues.length ? h.issues.map((i) => `<div class="row" style="padding:6px 0">⚠ <span>${esc(i)}</span></div>`).join("")
        : `<div class="badge green">No issues found 🎉</div>`}</div>`;
  } catch (e) {
    $("#health").innerHTML = `<div class="badge red">${esc(e.message)}</div>`;
  }
}

// ---------- Boot ----------
setView("projects");
