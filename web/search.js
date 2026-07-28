"use strict";

// Drives the local runner (bootstrapper.service.local) from the browser. The runner is expected
// to run on the user's own machine, so http://127.0.0.1 is reachable and CORS-allowed even when
// this page is served over https from GitHub Pages.

const el = (id) => document.getElementById(id);
const state = { base: null, sessionId: null };

// Busy buttons get a CSS spinner (see .btn[data-busy]) and are locked while work is in flight.
function setBusy(btn, busy) {
  btn.dataset.busy = String(busy);
  btn.disabled = busy;
}

function base() {
  return el("runner-base").value.trim().replace(/\/+$/, "");
}

async function req(method, path, body) {
  const resp = await fetch(base() + path, {
    method,
    headers: { "Content-Type": "application/json", Accept: "application/json" },
    body: body ? JSON.stringify(body) : undefined,
  });
  if (!resp.ok) {
    let detail = `${resp.status} ${resp.statusText}`;
    try {
      const j = await resp.json();
      if (j.detail) detail = j.detail;
    } catch (_) {}
    throw new Error(detail);
  }
  return resp.json();
}

function setHint(id, msg, kind) {
  const node = el(id);
  node.className = "source-hint" + (kind ? " " + kind : "");
  node.innerHTML = msg;
}

// ---- 1. connect ------------------------------------------------------------------------------

async function ping() {
  setBusy(el("ping"), true);
  try {
    const h = await req("GET", "/health");
    state.base = base();
    setHint(
      "runner-hint",
      `<span class="dot"></span>Connected — ${h.sessions} active session(s).`,
      "ok"
    );
    el("build-hint").textContent = "Enter a folder path and press Build.";
  } catch (err) {
    state.base = null;
    setHint(
      "runner-hint",
      `Can't reach the runner at <code>${base()}</code> (${err.message}). ` +
        `Start it with <code>bootstrapper-search</code> and check the URL.`,
      "error"
    );
  } finally {
    setBusy(el("ping"), false);
  }
}

// ---- 2. build --------------------------------------------------------------------------------

async function build() {
  const path = el("path").value.trim();
  if (!path) {
    setHint("build-hint", "Enter a folder path first.", "error");
    return;
  }
  setBusy(el("build"), true);
  setHint("build-hint", "Building index… (large folders take a while)", "");
  try {
    const info = await req("POST", "/sessions", {
      path,
      embedding_id: el("embedding").value,
      index_family: el("index-family").value,
    });
    state.sessionId = info.session_id;
    setHint(
      "build-hint",
      `<span class="dot"></span>Indexed <strong>${info.n_documents}</strong> documents into ` +
        `<strong>${info.n_chunks}</strong> chunks (${info.embedding_id} · ${info.index_family}).`,
      "ok"
    );
    for (const id of ["query", "k", "search"]) el(id).disabled = false;
    el("results").innerHTML = "";
    el("query").focus();
  } catch (err) {
    setHint("build-hint", `Build failed: ${err.message}`, "error");
  } finally {
    setBusy(el("build"), false);
  }
}

// ---- 3. search -------------------------------------------------------------------------------

function escapeHtml(s) {
  return s.replace(/[&<>"']/g, (c) =>
    ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c])
  );
}

function renderHits(data) {
  if (!data.hits.length) {
    el("results").innerHTML = `<p class="source-hint">No matches for “${escapeHtml(data.query)}”.</p>`;
    return;
  }
  const rows = data.hits
    .map(
      (h, i) =>
        `<div class="hit" style="--i:${i}">` +
        `<div class="hit-head">` +
        `<span class="hit-doc">${escapeHtml(h.doc_id)}</span>` +
        `<span class="hit-meta">page ${h.page + 1}` +
        `<span class="score-pill">${h.score.toFixed(3)}</span></span>` +
        `</div>` +
        `<p class="hit-text">${escapeHtml(h.text)}</p>` +
        `</div>`
    )
    .join("");
  el("results").innerHTML = `<div class="section-label">${data.hits.length} passage(s)</div>${rows}`;
}

async function search() {
  const query = el("query").value.trim();
  if (!query || !state.sessionId) return;
  setBusy(el("search"), true);
  el("results").innerHTML =
    `<div aria-hidden="true">` +
    `<div class="skel" style="height:72px;margin-top:16px"></div>` +
    `<div class="skel" style="height:72px;margin-top:12px"></div>` +
    `</div>`;
  try {
    const data = await req("POST", `/sessions/${state.sessionId}/search`, {
      query,
      k: parseInt(el("k").value, 10) || 10,
    });
    renderHits(data);
  } catch (err) {
    el("results").innerHTML = `<p class="source-hint error">Search failed: ${err.message}</p>`;
  } finally {
    setBusy(el("search"), false);
  }
}

// ---- wiring ----------------------------------------------------------------------------------

el("ping").addEventListener("click", ping);
el("build").addEventListener("click", build);
el("search").addEventListener("click", search);
el("runner-base").addEventListener("keydown", (e) => {
  if (e.key === "Enter") ping();
});
el("path").addEventListener("keydown", (e) => {
  if (e.key === "Enter") build();
});
el("query").addEventListener("keydown", (e) => {
  if (e.key === "Enter") search();
});
ping();
