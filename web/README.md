# `web/` — public run explorer (GitHub Pages)

The **public, non-technical frontend** of bootstrapper-og: a static, browser-based run explorer
that anyone can open to browse retrieval-evaluation runs — recall, nDCG and MRR with bootstrap
confidence intervals, plus latency, build time and index memory — without touching Python or a
terminal.

**Live:** https://optiquant.github.io/bootstrapper-og/index.html

It is a pure static site, deployed to GitHub Pages by
[`.github/workflows/pages.yml`](../.github/workflows/pages.yml) on every push to `main` that
touches `web/`. That workflow uploads **`web/` as the site root** and must stay the *only*
Pages deployment — a second workflow deploying a different artifact (e.g. the repo root) races
it and replaces the site with one that has no `index.html` at its root, which is exactly how
the published URL broke once before. Two pages:

- **[`index.html`](https://optiquant.github.io/bootstrapper-og/index.html)** — the **run
  explorer**: browse frozen evaluation runs (read-only API or the bundled sample).
- **[`search.html`](https://optiquant.github.io/bootstrapper-og/search.html)** — **search your
  docs**: drives the local runner (`bootstrapper-search`) to index a folder on your machine —
  mixed media: PDFs, Office documents, code, notebooks, HTML, plain text, with a name/kind/size
  stub for true binaries — and search it interactively. See
  [Search your own documents](../README.md#search-your-own-documents-local-runner).

## One-click engine starters (`launchers/`)

`search.html` needs the local runner to be running on the visitor's machine. For non-technical
users the page offers OS-detected, double-clickable starters under [`launchers/`](launchers/):

| file | for | notes |
|------|-----|-------|
| `bootstrapper-search-windows.bat` | Windows | committed with **CRLF** line endings (`.gitattributes` pins `-text`) — cmd.exe needs them |
| `bootstrapper-search-macos.zip` | macOS | zip of the `.command` so the executable bit survives the download; regenerate the zip whenever the `.command` changes |
| `bootstrapper-search-macos.command` | macOS | the script inside the zip, committed plainly for review |
| `bootstrapper-search-linux.sh` | Linux | run with `bash bootstrapper-search-linux.sh` |

Each starter checks for Python 3.11+ (sending the user to python.org if missing), installs
`bootstrapper-og[api]` from the GitHub `main` archive into `~/.bootstrapper-og` /
`%USERPROFILE%\.bootstrapper-og` on first run, then launches the runner on
`http://127.0.0.1:8011`. The page polls `/health` every few seconds while disconnected and
unlocks the build/search steps automatically when the engine appears.

**No admin rights anywhere**, and two constraints that keep it that way:

- **Install under the profile root, never `%LOCALAPPDATA%`.** Python installed from the
  Microsoft Store redirects `AppData\Local` writes into a per-app sandbox
  (`...\Packages\PythonSoftwareFoundation.Python.3.11_qbz5n2kfra8p0\LocalCache\...`), so a venv
  created there is *invisible* at the path the script asked for and the next command fails with
  "The system cannot find the path specified". `%USERPROFILE%` is not virtualized.
- **Launch with `python -m bootstrapper.service.local`, not the `bootstrapper-search` shim.**
  The `-m` form does not depend on console-script `.exe`/bin shims being generated or on PATH.

Each starter verifies the venv interpreter actually exists after `venv` creation and that the
package imports, reusing an existing install only when both hold — so a half-finished or
sandboxed install self-heals on the next run instead of failing forever. Failures are reported
per step (no Python / venv not created / download failed / import failed), never as a single
misleading "check your internet connection".

Regenerate the macOS zip after editing the `.command` (from `web/launchers/`):

```python
import stat, zipfile
from pathlib import Path
info = zipfile.ZipInfo("bootstrapper-search-macos.command")
info.create_system = 3
info.external_attr = (stat.S_IFREG | 0o755) << 16
with zipfile.ZipFile("bootstrapper-search-macos.zip", "w", zipfile.ZIP_DEFLATED) as z:
    z.writestr(info, Path("bootstrapper-search-macos.command").read_bytes())
```

Branding lives in [`assets/`](assets/) — a copy of the repository logo
([`../assets/logo.svg`](../assets/logo.svg) / [`icon.svg`](../assets/icon.svg)), duplicated here
because the Pages artifact contains only `web/`. If the logo changes, re-copy it.

## How it fits the architecture

```
bootstrapper.core / datasets / config   ← the engine (pure Python SDK)
            │  imports
            ▼
bootstrapper.service  (FastAPI, the `api` extra)   ← HTTP boundary
            │  HTTP (JSON)
            ▼
web/  (this directory, GitHub Pages)               ← public, non-technical UI
```

The UI is a **client of the HTTP service**, never an importer of the engine. It speaks the same
JSON shape as `bootstrapper.service.app` (`/runs`, `/runs/{id}`, `/runs/{id}/metrics`) and can
read from two interchangeable sources:

| source | what it reads | when |
|--------|---------------|------|
| **Bundled sample** (default) | static JSON under [`data/`](data/) | so the Pages site works standalone, with the run committed to the repo |
| **Live API** | a running `bootstrapper-api` (enter its base URL) | your own data, locally or once deployed to a live URL |

The bundled fixtures mirror the API exactly, so switching sources changes only the base path.

## Run it locally

It is just static files — open `web/index.html` directly, or serve the folder:

```bash
python -m http.server -d web 8080      # http://localhost:8080
```

To drive it from real data, start the API in another terminal and point the **Live API** field
at it:

```bash
pip install -e ".[api]"
bootstrapper-api                       # http://127.0.0.1:8000 (CORS-enabled)
```

## Regenerating the bundled fixtures

The fixtures under `data/` are derived from the runs in the working directory. Regenerate them
whenever you commit a new sample run:

```python
import json
from pathlib import Path
from bootstrapper.core.run import RunStore

store, out = RunStore("."), Path("web/data")
out.mkdir(parents=True, exist_ok=True)
manifests = store.list_runs()
(out / "runs.json").write_text(json.dumps([m.model_dump() for m in manifests], indent=2))
for m in manifests:
    (out / f"{m.run_id}.json").write_text(m.model_dump_json(indent=2))
    (out / f"{m.run_id}.metrics.json").write_text(
        json.dumps(store.load_metrics(m.run_id).to_dict(orient="records"))
    )
```

## Status

- [x] Service-layer boundary scaffolded (`bootstrapper/service/`)
- [x] Frontend stack chosen — dependency-free static site (HTML/CSS/JS)
- [x] Read-only run browser wired to the API shape, with bundled-sample fallback
- [x] Deployed to GitHub Pages
- [x] Search-your-docs page wired to the local runner (`search.html`)
- [x] Project logo, high-contrast palette and smooth loading/interaction states
- [x] Mixed-media ingest (Office/code/notebooks/HTML + binary name stubs) in the local runner
- [x] One-click engine starters + automatic connect for non-technical users
- [ ] Point at the live API once it is deployed to a public URL
- [ ] Phase 2: measured evaluation over your own docs (synthetic queries, Gate 3)
