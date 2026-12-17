from __future__ import annotations

import csv
import io
import zipfile
from contextlib import closing
from dataclasses import dataclass, field
from pathlib import Path

from docx import Document
from openpyxl import load_workbook
from pypdf import PdfReader


@dataclass
class ParsedSection:
    text: str
    metadata: dict = field(default_factory=dict)


def table(rows):
    it = iter(rows)
    header = next(it, ())
    lines = [" | ".join(str(x or "") for x in header)]
    for row in it:
        if len(lines) > 20000 or len(row) > 256:
            raise ValueError("Table too large")
        lines.append("; ".join(f"{h}: {v}" for h, v in zip(header, row) if v is not None))
    return "\n".join(lines)


class FileParser:
    def parse(self, data: bytes, filename: str) -> list[ParsedSection]:
        ext = Path(filename).suffix.lower()
        if not data or len(data) > 20000000:
            raise ValueError("Invalid size")
        if ext in {".docx", ".xlsx"}:
            with zipfile.ZipFile(io.BytesIO(data)) as archive:
                if (
                    len(archive.filelist) > 1000
                    or sum(f.file_size for f in archive.filelist) > 24000000
                ):
                    raise ValueError("Archive too large")
            if ext == ".docx":
                doc = Document(io.BytesIO(data))
                return [
                    ParsedSection(
                        "\n".join(
                            [p.text for p in doc.paragraphs]
                            + [
                                table([[c.text for c in r.cells] for r in t.rows])
                                for t in doc.tables
                            ]
                        )
                    )
                ]
            with closing(load_workbook(io.BytesIO(data), read_only=True, data_only=True)) as book:
                sections = []
                for sheet in book:
                    if (sheet.max_column or 0) > 256 or (sheet.max_row or 0) > 20000:
                        raise ValueError("Sheet too large")
                    sections.append(ParsedSection(table(sheet.values), {"sheet": sheet.title}))
                return sections
        if ext == ".pdf" and data.startswith(b"%PDF-"):
            pdf = PdfReader(io.BytesIO(data))
            if pdf.is_encrypted or len(pdf.pages) > 150:
                raise ValueError("Unsupported PDF")
            return [
                ParsedSection(page.extract_text() or "", {"page": i})
                for i, page in enumerate(pdf.pages, 1)
            ]
        if ext in {".txt", ".csv"} and b"\x00" not in data:
            text = data.decode("utf-8-sig")
            return [ParsedSection(table(csv.reader(io.StringIO(text))) if ext == ".csv" else text)]
        raise ValueError("Unsupported file")
