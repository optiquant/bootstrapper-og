"""Local-folder adapter: ingest a directory of mixed-media files as an unlabeled corpus.

Points the engine at any folder on disk -- including a Box Drive (or other cloud-drive) mount,
which simply appears as a local path -- and ingests **everything it can read**:

- **PDFs** are page-segmented (via ``pypdf``).
- **Office documents** (``.docx`` / ``.pptx`` / ``.xlsx``, their macro variants, and OpenDocument
  ``.odt`` / ``.odp`` / ``.ods``) are unzipped and their XML text extracted with the standard
  library -- no extra dependencies. Slides and sheets map to pages.
- **HTML / XML / SVG** are tag-stripped to their visible text.
- **Jupyter notebooks** contribute their code and markdown cell sources.
- **Code, config and data files** (``.py``, ``.js``, ``.json``, ``.yaml``, ``.csv``, ...) are
  read verbatim, as is any unknown file that sniffs as UTF-8 text.
- **Everything else** (images, audio, video, archives, ...) is indexed by a one-line metadata
  stub -- name, kind and size -- so every file in the folder is at least findable by name.

Hidden files, VCS/vendor/build directories (``.git``, ``node_modules``, ``__pycache__``, ...)
and symlinks are skipped. A single unreadable or corrupt file degrades to its metadata stub
rather than sinking the whole ingest.

It yields :class:`Document` objects but no queries: there is no ground truth, so it drives
interactive *search* (:mod:`bootstrapper.core.search`), not the labeled evaluation sweep.
All file I/O lives here; the engine core stays dataset-agnostic.
"""

from __future__ import annotations

import json
import os
import re
import zipfile
from collections.abc import Iterator
from html import unescape
from pathlib import Path
from xml.etree import ElementTree

from bootstrapper.core.chunking import Chunker, TokenWindowChunker
from bootstrapper.datasets.base import Document, Query

#: The pre-mixed-media ingest set. No longer the default (which is "every file"); retained so
#: existing callers that passed it explicitly keep their exact behavior.
DEFAULT_EXTENSIONS: tuple[str, ...] = (".pdf", ".txt", ".md", ".markdown")

#: Directory names never descended into (on top of the "starts with a dot" rule): vendor, build
#: and cache trees would drown the corpus in generated noise.
SKIP_DIRS: frozenset[str] = frozenset(
    {
        "node_modules",
        "__pycache__",
        "venv",
        "env",
        "site-packages",
        "dist",
        "build",
        "target",
        "out",
        "coverage",
        "htmlcov",
    }
)

#: Read verbatim as UTF-8 text: docs, code, scripts, config and data formats.
TEXT_SUFFIXES: frozenset[str] = frozenset(
    {
        # prose & docs
        ".txt", ".text", ".md", ".markdown", ".rst", ".adoc", ".org", ".log", ".tex", ".bib",
        # code
        ".py", ".pyi", ".pyx", ".js", ".mjs", ".cjs", ".jsx", ".ts", ".tsx", ".java", ".kt",
        ".kts", ".scala", ".groovy", ".c", ".h", ".cc", ".cpp", ".cxx", ".hpp", ".hh", ".cs",
        ".go", ".rs", ".rb", ".erb", ".php", ".swift", ".m", ".mm", ".pl", ".pm", ".lua", ".r",
        ".jl", ".dart", ".hs", ".ex", ".exs", ".erl", ".clj", ".cljs", ".elm", ".zig", ".nim",
        # shells & automation
        ".sh", ".bash", ".zsh", ".fish", ".ps1", ".psm1", ".bat", ".cmd", ".mk", ".make",
        ".cmake", ".gradle", ".bzl", ".nix", ".dockerfile",
        # config & data
        ".json", ".jsonl", ".ndjson", ".yaml", ".yml", ".toml", ".ini", ".cfg", ".conf",
        ".properties", ".csv", ".tsv", ".psv", ".sql", ".graphql", ".proto", ".avsc", ".tf",
        ".tfvars", ".hcl", ".lock",
        # web templates & styles
        ".css", ".scss", ".sass", ".less", ".vue", ".svelte", ".astro", ".ejs", ".hbs",
        ".mustache", ".njk", ".twig", ".liquid", ".pug",
        # subtitles & translations
        ".srt", ".vtt", ".po",
    }
)

#: Markup whose tags are stripped down to the visible text.
MARKUP_SUFFIXES: frozenset[str] = frozenset({".html", ".htm", ".xhtml", ".xml", ".svg", ".rss"})

#: Office Open XML (zip + XML, parsed with the standard library).
_OOXML_SUFFIXES: frozenset[str] = frozenset(
    {".docx", ".docm", ".pptx", ".pptm", ".xlsx", ".xlsm"}
)

#: OpenDocument (zip + XML; all visible text lives in content.xml).
_ODF_SUFFIXES: frozenset[str] = frozenset({".odt", ".odp", ".ods"})

#: Friendly kind labels for the metadata stub of files we cannot extract text from.
_BINARY_KINDS: dict[str, str] = {
    **dict.fromkeys((".png", ".jpg", ".jpeg", ".gif", ".webp", ".bmp", ".tiff", ".heic", ".ico"), "image"),
    **dict.fromkeys((".mp3", ".wav", ".flac", ".m4a", ".ogg", ".aac"), "audio file"),
    **dict.fromkeys((".mp4", ".mov", ".avi", ".mkv", ".webm", ".m4v"), "video file"),
    **dict.fromkeys((".zip", ".tar", ".gz", ".tgz", ".bz2", ".xz", ".7z", ".rar"), "archive"),
    **dict.fromkeys((".doc", ".ppt", ".xls"), "legacy Office document (re-save as .docx/.pptx/.xlsx to index its text)"),
    **dict.fromkeys((".exe", ".dll", ".so", ".dylib", ".bin", ".o", ".a", ".class", ".pyc", ".wasm"), "binary"),
    **dict.fromkeys((".ttf", ".otf", ".woff", ".woff2"), "font"),
    **dict.fromkeys((".db", ".sqlite", ".sqlite3", ".parquet", ".feather"), "data file"),
    **dict.fromkeys((".key", ".numbers", ".pages"), "Apple iWork document"),
}

#: Size caps: beyond these a file degrades to its metadata stub instead of being parsed.
_MAX_TEXT_BYTES = 8 * 1024 * 1024
_MAX_RICH_BYTES = 64 * 1024 * 1024

_W_NS = "http://schemas.openxmlformats.org/wordprocessingml/2006/main"
_A_NS = "http://schemas.openxmlformats.org/drawingml/2006/main"
_S_NS = "http://schemas.openxmlformats.org/spreadsheetml/2006/main"


def _read_text(file: Path) -> str:
    return file.read_text(encoding="utf-8", errors="replace")


def _strip_markup(raw: str) -> str:
    raw = re.sub(r"(?is)<(script|style)\b.*?</\1\s*>", " ", raw)
    raw = re.sub(r"(?s)<[^>]+>", " ", raw)
    raw = unescape(raw)
    raw = re.sub(r"[ \t\r\f]+", " ", raw)
    return re.sub(r"\n\s*\n\s*\n+", "\n\n", raw)


def _pdf_pages(file: Path) -> list[str]:
    # Lazy import: only a PDF in the folder pulls the PDF stack.
    from pypdf import PdfReader

    reader = PdfReader(str(file))
    return [(page.extract_text() or "") for page in reader.pages]


def _docx_pages(file: Path) -> list[str]:
    with zipfile.ZipFile(file) as z:
        root = ElementTree.fromstring(z.read("word/document.xml"))
    paragraphs = [
        "".join(t.text or "" for t in p.iter(f"{{{_W_NS}}}t"))
        for p in root.iter(f"{{{_W_NS}}}p")
    ]
    return ["\n".join(p for p in paragraphs if p.strip())]


def _pptx_pages(file: Path) -> list[str]:
    """One page per slide, in slide order."""
    pages: list[str] = []
    with zipfile.ZipFile(file) as z:
        slides = sorted(
            (n for n in z.namelist() if re.fullmatch(r"ppt/slides/slide\d+\.xml", n)),
            key=lambda n: int(re.sub(r"\D", "", n)),
        )
        for name in slides:
            root = ElementTree.fromstring(z.read(name))
            lines = [
                "".join(t.text or "" for t in p.iter(f"{{{_A_NS}}}t"))
                for p in root.iter(f"{{{_A_NS}}}p")
            ]
            pages.append("\n".join(line for line in lines if line.strip()))
    return pages


def _xlsx_pages(file: Path) -> list[str]:
    """One page per worksheet: rows as tab-separated visible cell values."""
    pages: list[str] = []
    with zipfile.ZipFile(file) as z:
        shared: list[str] = []
        if "xl/sharedStrings.xml" in z.namelist():
            shared_root = ElementTree.fromstring(z.read("xl/sharedStrings.xml"))
            shared = [
                "".join(t.text or "" for t in si.iter(f"{{{_S_NS}}}t"))
                for si in shared_root.iter(f"{{{_S_NS}}}si")
            ]
        sheets = sorted(
            (n for n in z.namelist() if re.fullmatch(r"xl/worksheets/sheet\d+\.xml", n)),
            key=lambda n: int(re.sub(r"\D", "", n)),
        )
        for name in sheets:
            root = ElementTree.fromstring(z.read(name))
            rows: list[str] = []
            for row in root.iter(f"{{{_S_NS}}}row"):
                cells: list[str] = []
                for cell in row.iter(f"{{{_S_NS}}}c"):
                    kind = cell.get("t", "n")
                    if kind == "s":
                        v = cell.find(f"{{{_S_NS}}}v")
                        idx = int(v.text) if v is not None and v.text else -1
                        cells.append(shared[idx] if 0 <= idx < len(shared) else "")
                    elif kind == "inlineStr":
                        cells.append("".join(t.text or "" for t in cell.iter(f"{{{_S_NS}}}t")))
                    else:
                        v = cell.find(f"{{{_S_NS}}}v")
                        cells.append(v.text or "" if v is not None else "")
                if any(c.strip() for c in cells):
                    rows.append("\t".join(cells))
            pages.append("\n".join(rows))
    return pages


def _odf_pages(file: Path) -> list[str]:
    """OpenDocument text/presentation/spreadsheet: all visible text lives in content.xml."""
    with zipfile.ZipFile(file) as z:
        root = ElementTree.fromstring(z.read("content.xml"))
    return [re.sub(r"\n\s*\n\s*\n+", "\n\n", "\n".join(t for t in root.itertext() if t.strip()))]


def _notebook_pages(file: Path) -> list[str]:
    """Jupyter notebooks: code + markdown cell sources, in order."""
    nb = json.loads(_read_text(file))
    cells: list[str] = []
    for cell in nb.get("cells", []):
        source = cell.get("source", "")
        cells.append("".join(source) if isinstance(source, list) else str(source))
    return ["\n\n".join(c for c in cells if c.strip())]


def _looks_like_text(sample: bytes) -> bool:
    """UTF-8 sniff for unknown extensions: decodable and overwhelmingly printable."""
    if not sample or b"\x00" in sample:
        return False
    try:
        text = sample.decode("utf-8")
    except UnicodeDecodeError as exc:
        if exc.start < len(sample) - 3:  # not just a multibyte char cut off at the sample edge
            return False
        text = sample[: exc.start].decode("utf-8")
    if not text:
        return False
    control = sum(1 for ch in text if ord(ch) < 32 and ch not in "\t\n\r\f")
    return control / len(text) < 0.03


def _human_size(n: int) -> str:
    size = float(n)
    for unit in ("B", "KB", "MB", "GB"):
        if size < 1024 or unit == "GB":
            return f"{size:.0f} {unit}" if unit == "B" else f"{size:.1f} {unit}"
        size /= 1024
    return f"{n} B"


def _stub_page(rel: str, file: Path) -> str:
    """The one-line metadata document for files we cannot extract text from."""
    try:
        size = file.stat().st_size
    except OSError:
        size = 0
    suffix = file.suffix.lower()
    kind = _BINARY_KINDS.get(suffix, f"{suffix.lstrip('.')} file" if suffix else "file")
    return f"[file] {file.name} — {kind}, {_human_size(size)}. Path: {rel}"


class LocalFolderAdapter:
    """An unlabeled corpus read from a local directory tree.

    ``path`` is scanned recursively. By default (``extensions=None``) **every** regular file is
    ingested: parseable formats contribute their extracted text, and anything unreadable is
    represented by a one-line name/kind/size stub so it is still findable. Passing an explicit
    ``extensions`` tuple restricts the scan to those suffixes (the pre-mixed-media contract).
    ``doc_id`` is the path relative to ``path`` (stable and human-readable). Parse errors on a
    single file degrade it to its stub rather than failing the whole ingest.
    """

    labeled = False

    def __init__(
        self,
        path: Path | str,
        extensions: tuple[str, ...] | None = None,
        window: int = 256,
        overlap: int = 32,
    ) -> None:
        self.path = Path(path).expanduser()
        if not self.path.is_dir():
            raise NotADirectoryError(f"not a directory: {self.path}")
        self.extensions = tuple(e.lower() for e in extensions) if extensions is not None else None
        self.id = f"local-folder:{self.path.name}"
        self._chunker = TokenWindowChunker(window=window, overlap=overlap)

    @property
    def chunker(self) -> Chunker:
        return self._chunker

    def _files(self) -> list[Path]:
        out: list[Path] = []
        for dirpath, dirnames, filenames in os.walk(self.path):
            dirnames[:] = sorted(
                d for d in dirnames if not d.startswith(".") and d.lower() not in SKIP_DIRS
            )
            for name in sorted(filenames):
                if name.startswith("."):
                    continue
                file = Path(dirpath) / name
                if file.is_symlink():
                    continue
                if self.extensions is not None and file.suffix.lower() not in self.extensions:
                    continue
                out.append(file)
        return out

    def _pages(self, file: Path) -> tuple[list[str], str]:
        """Extracted pages plus the parser that produced them ("stub" = nothing extracted)."""
        suffix = file.suffix.lower()
        size = file.stat().st_size
        if suffix == ".pdf" and size <= _MAX_RICH_BYTES:
            return _pdf_pages(file), "pdf"
        if suffix in _OOXML_SUFFIXES and size <= _MAX_RICH_BYTES:
            if suffix.startswith(".doc"):
                return _docx_pages(file), "docx"
            if suffix.startswith(".ppt"):
                return _pptx_pages(file), "pptx"
            return _xlsx_pages(file), "xlsx"
        if suffix in _ODF_SUFFIXES and size <= _MAX_RICH_BYTES:
            return _odf_pages(file), "odf"
        if suffix == ".ipynb" and size <= _MAX_TEXT_BYTES:
            return _notebook_pages(file), "notebook"
        if suffix in MARKUP_SUFFIXES and size <= _MAX_TEXT_BYTES:
            return [_strip_markup(_read_text(file))], "markup"
        if suffix in TEXT_SUFFIXES and size <= _MAX_TEXT_BYTES:
            return [_read_text(file)], "text"
        if suffix not in _BINARY_KINDS and size <= _MAX_TEXT_BYTES:
            with file.open("rb") as fh:
                sample = fh.read(8192)
            if _looks_like_text(sample):
                return [_read_text(file)], "text"
        return [], "stub"

    def documents(self) -> Iterator[Document]:
        for file in self._files():
            rel = file.relative_to(self.path).as_posix()
            try:
                pages, parser = self._pages(file)
            except Exception:  # a single corrupt/unreadable file must not sink the ingest
                pages, parser = [], "stub"
            if not any(p.strip() for p in pages):
                pages, parser = [_stub_page(rel, file)], "stub"
            yield Document(
                doc_id=rel,
                pages=pages,
                meta={
                    "source": "local-folder",
                    "path": str(file),
                    "suffix": file.suffix.lower(),
                    "parser": parser,
                },
            )

    def queries(self) -> list[Query]:
        # Unlabeled corpus: no ground truth. Evaluation needs synthetic queries (Gate 3).
        return []
