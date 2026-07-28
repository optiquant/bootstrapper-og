"use strict";

// Drives the local runner (bootstrapper.service.local) from the browser. The runner runs on the
// user's own machine, so http://127.0.0.1 is reachable and CORS-allowed even when this page is
// served over https from GitHub Pages.
//
// Non-technical flow: the page offers a double-clickable starter script for the visitor's OS,
// then polls /health in the background and unlocks the build/search steps the moment the engine
// comes up. No manual "connect" step is required (but an Advanced box still allows a custom URL).

const el = (id) => document.getElementById(id);
const state = { base: null, sessionId: null, connected: false, pollTimer: 0 };

const POLL_MS = 2500;

const LAUNCHERS = {
  windows: { href: "./launchers/bootstrapper-search-windows.bat", label: "Windows" },
  mac: { href: "./launchers/bootstrapper-search-macos.zip", label: "Mac" },
  linux: { href: "./launchers/bootstrapper-search-linux.sh", label: "Linux" },
};

function base() {
  return el("runner-base").value.trim().replace(/\/+$/, "");
}

// Busy buttons get a CSS spinner (see .btn[data-busy]) and are locked while work is in flight.
function setBusy(btn, busy) {
  btn.dataset.busy = String(busy);
  btn.disabled = busy;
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

// fetch() rejects with TypeError when the engine itself is unreachable (vs. an HTTP error).
const isNetworkError = (err) => err instanceof TypeError;

function setHint(id, msg, kind) {
  const node = el(id);
  node.className = "source-hint" + (kind ? " " + kind : "");
  node.innerHTML = msg;
}

// ---- setup panel -----------------------------------------------------------------------------

function detectOS() {
  const probe = `${navigator.userAgentData?.platform || navigator.platform || ""} ${
    navigator.userAgent || ""
  }`.toLowerCase();
  if (probe.includes("win")) return "windows";
  if (probe.includes("mac")) return "mac";
  return "linux";
}

function wireDownloads() {
  const os = detectOS();
  const main = el("dl-main");
  main.href = LAUNCHERS[os].href;
  main.textContent = `⬇ Download for ${LAUNCHERS[os].label}`;
  el("dl-alt").innerHTML =
    "also for " +
    Object.keys(LAUNCHERS)
      .filter((k) => k !== os)
      .map((k) => `<a href="${LAUNCHERS[k].href}" download>${LAUNCHERS[k].label}</a>`)
      .join(" · ");
  if (os === "windows") el("path").placeholder = "C:\\Users\\you\\Documents";
}

// ---- connection state ------------------------------------------------------------------------

function setConnected(on) {
  state.connected = on;
  el("setup").hidden = on;
  for (const id of ["path", "embedding", "index-family", "build"]) el(id).disabled = !on;
  if (!on) {
    state.sessionId = null;
    for (const id of ["query", "k", "search"]) el(id).disabled = true;
  }
}

function schedulePoll() {
  clearTimeout(state.pollTimer);
  state.pollTimer = setTimeout(() => ping(false), POLL_MS);
}

async function ping(manual) {
  clearTimeout(state.pollTimer);
  if (manual) setBusy(el("ping"), true);
  try {
    const h = await req("GET", "/health");
    state.base = base();
    const firstConnect = !state.connected;
    setConnected(true);
    setHint(
      "runner-hint",
      `<span class="dot"></span>Connected — the engine is running on this computer ` +
        `(${h.sessions} active session${h.sessions === 1 ? "" : "s"}).`,
      "ok"
    );
    if (firstConnect && !state.sessionId) {
      setHint("build-hint", "Choose a folder and press Build.", "");
      el("path").focus();
    }
  } catch (err) {
    state.base = null;
    setConnected(false);
    setHint(
      "runner-hint",
      `<span class="pulse"></span>Waiting for the engine — download the starter above and ` +
        `double-click it; this page connects by itself.`,
      ""
    );
    setHint("build-hint", "Waiting for the engine (step 1).", "");
    schedulePoll();
  } finally {
    if (manual) setBusy(el("ping"), false);
  }
}

// Something failed mid-session because the engine went away: fall back to the setup flow.
function engineLost(hintId) {
  for (const id of ["build", "search"]) el(id).dataset.busy = "false";
  setConnected(false);
  setHint(
    hintId,
    "Lost the engine — its window may have been closed. Start it again and this page will reconnect.",
    "error"
  );
  schedulePoll();
}

// ---- 2. build --------------------------------------------------------------------------------

async function build() {
  const path = el("path").value.trim();
  if (!path) {
    setHint("build-hint", "Enter a folder path first.", "error");
    return;
  }
  setBusy(el("build"), true);
  setHint("build-hint", "Reading and indexing the folder… (large folders take a while)", "");
  try {
    const info = await req("POST", "/sessions", {
      path,
      embedding_id: el("embedding").value,
      index_family: el("index-family").value,
    });
    state.sessionId = info.session_id;
    setHint(
      "build-hint",
      `<span class="dot"></span>Indexed <strong>${info.n_documents}</strong> files into ` +
        `<strong>${info.n_chunks}</strong> searchable passages (${info.embedding_id} · ${info.index_family}).`,
      "ok"
    );
    for (const id of ["query", "k", "search"]) el(id).disabled = false;
    el("results").innerHTML = "";
    el("query").focus();
  } catch (err) {
    if (isNetworkError(err)) return engineLost("build-hint");
    setHint("build-hint", `Build failed: ${err.message}`, "error");
  } finally {
    if (state.connected) setBusy(el("build"), false);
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
    if (isNetworkError(err)) {
      el("results").innerHTML = "";
      return engineLost("build-hint");
    }
    el("results").innerHTML = `<p class="source-hint error">Search failed: ${err.message}</p>`;
  } finally {
    if (state.connected) setBusy(el("search"), false);
  }
}

// ---- wiring ----------------------------------------------------------------------------------

el("ping").addEventListener("click", () => ping(true));
el("build").addEventListener("click", build);
el("search").addEventListener("click", search);
el("runner-base").addEventListener("keydown", (e) => {
  if (e.key === "Enter") ping(true);
});
el("path").addEventListener("keydown", (e) => {
  if (e.key === "Enter") build();
});
el("query").addEventListener("keydown", (e) => {
  if (e.key === "Enter") search();
});

wireDownloads();
ping(false);
