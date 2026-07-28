"""LocalFolderAdapter: ingest a directory of mixed-media files as an unlabeled corpus."""

from __future__ import annotations

import zipfile
from pathlib import Path

import pytest

from bootstrapper.datasets.base import Document
from bootstrapper.datasets.folder import DEFAULT_EXTENSIONS, LocalFolderAdapter

_W = "http://schemas.openxmlformats.org/wordprocessingml/2006/main"
_A = "http://schemas.openxmlformats.org/drawingml/2006/main"
_S = "http://schemas.openxmlformats.org/spreadsheetml/2006/main"


def _make_docx(path: Path, paragraphs: list[str]) -> None:
    body = "".join(f"<w:p><w:r><w:t>{p}</w:t></w:r></w:p>" for p in paragraphs)
    xml = f'<?xml version="1.0"?><w:document xmlns:w="{_W}"><w:body>{body}</w:body></w:document>'
    with zipfile.ZipFile(path, "w") as z:
        z.writestr("word/document.xml", xml)


def _make_pptx(path: Path, slides: list[list[str]]) -> None:
    with zipfile.ZipFile(path, "w") as z:
        for i, lines in enumerate(slides, start=1):
            runs = "".join(f"<a:p><a:r><a:t>{line}</a:t></a:r></a:p>" for line in lines)
            xml = f'<?xml version="1.0"?><p:sld xmlns:p="ns" xmlns:a="{_A}">{runs}</p:sld>'
            z.writestr(f"ppt/slides/slide{i}.xml", xml)


def _make_xlsx(path: Path, rows: list[list[str]]) -> None:
    shared = "".join(f"<si><t>{cell}</t></si>" for row in rows for cell in row)
    sheet_rows, n = [], 0
    for row in rows:
        cells = ""
        for _ in row:
            cells += f'<c t="s"><v>{n}</v></c>'
            n += 1
        sheet_rows.append(f"<row>{cells}</row>")
    with zipfile.ZipFile(path, "w") as z:
        z.writestr(
            "xl/sharedStrings.xml", f'<?xml version="1.0"?><sst xmlns="{_S}">{shared}</sst>'
        )
        z.writestr(
            "xl/worksheets/sheet1.xml",
            f'<?xml version="1.0"?><worksheet xmlns="{_S}">'
            f"<sheetData>{''.join(sheet_rows)}</sheetData></worksheet>",
        )


def _corpus(root: Path) -> None:
    (root / "a.txt").write_text("the quick brown fox jumps over the lazy dog", encoding="utf-8")
    (root / "sub").mkdir()
    (root / "sub" / "b.md").write_text("# Title\n\nsphinx of black quartz", encoding="utf-8")
    (root / "data.csv").write_text("city,population\nzurich,415367", encoding="utf-8")
    (root / "tool.py").write_text("def grault() -> int:\n    return 42\n", encoding="utf-8")
    (root / "page.html").write_text(
        "<html><head><style>body{color:red}</style><script>var corge=1;</script></head>"
        "<body><h1>Waldo &amp; Fred</h1></body></html>",
        encoding="utf-8",
    )
    (root / "notebook.ipynb").write_text(
        '{"cells": [{"cell_type": "markdown", "source": ["# Garply notes"]},'
        ' {"cell_type": "code", "source": ["print(\'xyzzy\')"]}]}',
        encoding="utf-8",
    )
    _make_docx(root / "report.docx", ["Quarterly plugh report", "All metrics nominal"])
    _make_pptx(root / "deck.pptx", [["Slide one thud"], ["Slide two grunt"]])
    _make_xlsx(root / "table.xlsx", [["item", "price"], ["flange", "12.50"]])
    (root / "photo.png").write_bytes(b"\x89PNG\r\n\x1a\n" + b"\x00" * 64)
    (root / "README").write_text("extensionless waldo readme", encoding="utf-8")  # sniffed
    (root / "blob").write_bytes(bytes(range(256)) * 8)  # extensionless binary -> stub
    # skipped entirely:
    (root / ".git").mkdir()
    (root / ".git" / "config").write_text("[core]", encoding="utf-8")
    (root / "node_modules").mkdir()
    (root / "node_modules" / "x.js").write_text("var hidden;", encoding="utf-8")
    (root / ".hidden.txt").write_text("secret", encoding="utf-8")


def _docs_by_id(adapter: LocalFolderAdapter) -> dict[str, Document]:
    return {d.doc_id: d for d in adapter.documents()}


def test_mixed_media_ingests_every_file(tmp_path: Path) -> None:
    _corpus(tmp_path)
    adapter = LocalFolderAdapter(tmp_path)

    assert adapter.labeled is False
    assert adapter.queries() == []

    docs = _docs_by_id(adapter)
    assert set(docs) == {
        "a.txt",
        "sub/b.md",
        "data.csv",
        "tool.py",
        "page.html",
        "notebook.ipynb",
        "report.docx",
        "deck.pptx",
        "table.xlsx",
        "photo.png",
        "README",
        "blob",
    }  # hidden files, .git/ and node_modules/ never appear; posix relative ids

    text = {doc_id: "\n".join(d.pages) for doc_id, d in docs.items()}
    assert "quick brown fox" in text["a.txt"]
    assert "zurich" in text["data.csv"]
    assert "grault" in text["tool.py"]
    assert "plugh" in text["report.docx"]
    assert "xyzzy" in text["notebook.ipynb"] and "Garply" in text["notebook.ipynb"]
    assert "flange" in text["table.xlsx"] and "12.50" in text["table.xlsx"]
    assert "waldo" in text["README"]
    for d in docs.values():
        assert d.meta["source"] == "local-folder"
        assert d.pages and any(p.strip() for p in d.pages)


def test_parser_metadata_and_page_mapping(tmp_path: Path) -> None:
    _corpus(tmp_path)
    docs = _docs_by_id(LocalFolderAdapter(tmp_path))

    parsers = {doc_id: d.meta["parser"] for doc_id, d in docs.items()}
    assert parsers["report.docx"] == "docx"
    assert parsers["deck.pptx"] == "pptx"
    assert parsers["table.xlsx"] == "xlsx"
    assert parsers["notebook.ipynb"] == "notebook"
    assert parsers["page.html"] == "markup"
    assert parsers["tool.py"] == "text"
    assert parsers["README"] == "text"
    assert parsers["photo.png"] == "stub"
    assert parsers["blob"] == "stub"

    deck = docs["deck.pptx"]
    assert len(deck.pages) == 2  # one page per slide
    assert "thud" in deck.pages[0] and "grunt" in deck.pages[1]


def test_markup_is_stripped_to_visible_text(tmp_path: Path) -> None:
    _corpus(tmp_path)
    page = "\n".join(_docs_by_id(LocalFolderAdapter(tmp_path))["page.html"].pages)
    assert "Waldo & Fred" in page
    assert "corge" not in page and "color:red" not in page  # script/style dropped, tags gone


def test_binaries_are_findable_by_name_stub(tmp_path: Path) -> None:
    _corpus(tmp_path)
    stub = "\n".join(_docs_by_id(LocalFolderAdapter(tmp_path))["photo.png"].pages)
    assert "photo.png" in stub and "image" in stub


def test_corrupt_office_file_degrades_to_stub(tmp_path: Path) -> None:
    (tmp_path / "broken.docx").write_bytes(b"this is not a zip archive")
    docs = _docs_by_id(LocalFolderAdapter(tmp_path))
    assert docs["broken.docx"].meta["parser"] == "stub"
    assert "broken.docx" in docs["broken.docx"].pages[0]


def test_explicit_extensions_restrict_the_scan(tmp_path: Path) -> None:
    _corpus(tmp_path)
    adapter = LocalFolderAdapter(tmp_path, extensions=DEFAULT_EXTENSIONS)
    assert set(_docs_by_id(adapter)) == {"a.txt", "sub/b.md"}


def test_missing_directory_raises(tmp_path: Path) -> None:
    with pytest.raises(NotADirectoryError):
        LocalFolderAdapter(tmp_path / "does-not-exist")
