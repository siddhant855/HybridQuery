from __future__ import annotations
import csv
import io
import logging
from dataclasses import dataclass, field
from pathlib import Path
from typing import Union
from src.config import settings
logger = logging.getLogger(__name__)

@dataclass
class ParsedSection:
    text: str
    metadata: dict = field(default_factory=dict)

class FileParser:
    _EXTENSION_MAP: dict[str, str] = {'.pdf': '_parse_pdf', '.docx': '_parse_docx', '.xlsx': '_parse_excel', '.xls': '_parse_excel', '.csv': '_parse_csv'}

    def parse(self, file_path_or_bytes: Union[str, Path, bytes], filename: str) -> list[ParsedSection]:
        ext = Path(filename).suffix.lower()
        if ext not in settings.ingestion.supported_extensions:
            raise ValueError(f"Unsupported file extension '{ext}'. Supported: {settings.ingestion.supported_extensions}")
        if isinstance(file_path_or_bytes, (str, Path)):
            path = Path(file_path_or_bytes)
            if not path.exists():
                raise FileNotFoundError(f'File not found: {path}')
            file_bytes = path.read_bytes()
        else:
            file_bytes = file_path_or_bytes
        if not file_bytes:
            logger.warning('Empty file received: %s', filename)
            return []
        max_bytes = settings.ingestion.max_file_size_mb * 1024 * 1024
        if len(file_bytes) > max_bytes:
            raise ValueError(f"File '{filename}' exceeds maximum size of {settings.ingestion.max_file_size_mb} MB.")
        handler_name = self._EXTENSION_MAP.get(ext)
        if handler_name is None:
            raise ValueError(f"No parser registered for extension '{ext}'.")
        handler = getattr(self, handler_name)
        try:
            if ext in {'.xlsx', '.xls'}:
                sections = handler(file_bytes, filename)
            else:
                sections = handler(file_bytes)
        except Exception as exc:
            logger.error("Failed to parse '%s': %s", filename, exc)
            raise
        for section in sections:
            section.metadata.setdefault('source_file', filename)
        return sections

    def _parse_pdf(self, file_bytes: bytes) -> list[ParsedSection]:
        try:
            from PyPDF2 import PdfReader
        except ImportError as exc:
            raise ImportError('PyPDF2 is required for PDF parsing. Install it with: pip install PyPDF2') from exc
        sections: list[ParsedSection] = []
        try:
            reader = PdfReader(io.BytesIO(file_bytes))
            if reader.is_encrypted:
                try:
                    reader.decrypt('')
                except Exception:
                    logger.warning('Password-protected PDF — cannot decrypt.')
                    return []
            for page_num, page in enumerate(reader.pages, start=1):
                try:
                    text = page.extract_text() or ''
                except Exception as page_exc:
                    logger.warning('Could not extract text from page %d: %s', page_num, page_exc)
                    text = ''
                text = text.strip()
                if text:
                    sections.append(ParsedSection(text=text, metadata={'page_number': page_num, 'source_type': 'pdf'}))
        except Exception as exc:
            logger.error('Corrupted or unreadable PDF: %s', exc)
            return []
        return sections

    def _parse_docx(self, file_bytes: bytes) -> list[ParsedSection]:
        try:
            from docx import Document
        except ImportError as exc:
            raise ImportError('python-docx is required for DOCX parsing. Install it with: pip install python-docx') from exc
        sections: list[ParsedSection] = []
        try:
            doc = Document(io.BytesIO(file_bytes))
        except Exception as exc:
            logger.error('Corrupted or unreadable DOCX: %s', exc)
            return []
        current_heading: str | None = None
        current_paragraphs: list[str] = []

        def _flush_section() -> None:
            text = '\n'.join(current_paragraphs).strip()
            if text:
                meta: dict = {'source_type': 'docx'}
                if current_heading:
                    meta['heading'] = current_heading
                sections.append(ParsedSection(text=text, metadata=meta))
        for para in doc.paragraphs:
            style_name = (para.style.name or '').lower() if para.style else ''
            if 'heading' in style_name:
                _flush_section()
                current_heading = para.text.strip() or None
                current_paragraphs = []
                if current_heading:
                    current_paragraphs.append(current_heading)
            else:
                stripped = para.text.strip()
                if stripped:
                    current_paragraphs.append(stripped)
        _flush_section()
        for table_idx, table in enumerate(doc.tables, start=1):
            rows_text: list[str] = []
            for row in table.rows:
                cells = [cell.text.strip() for cell in row.cells]
                rows_text.append('| ' + ' | '.join(cells) + ' |')
            if len(rows_text) > 1:
                num_cols = len(table.rows[0].cells)
                separator = '| ' + ' | '.join(['---'] * num_cols) + ' |'
                rows_text.insert(1, separator)
            table_text = '\n'.join(rows_text).strip()
            if table_text:
                sections.append(ParsedSection(text=table_text, metadata={'source_type': 'docx', 'table_index': table_idx}))
        return sections

    def _parse_excel(self, file_bytes: bytes, filename: str) -> list[ParsedSection]:
        try:
            from openpyxl import load_workbook
        except ImportError as exc:
            raise ImportError('openpyxl is required for Excel parsing. Install it with: pip install openpyxl') from exc
        sections: list[ParsedSection] = []
        try:
            wb = load_workbook(io.BytesIO(file_bytes), read_only=True, data_only=True)
        except Exception as exc:
            logger.error("Corrupted or unreadable Excel file '%s': %s", filename, exc)
            return []
        for sheet_name in wb.sheetnames:
            ws = wb[sheet_name]
            rows = list(ws.iter_rows(values_only=True))
            if not rows:
                continue
            headers = [str(h) if h is not None else '' for h in rows[0]]
            lines: list[str] = []
            for row in rows[1:]:
                parts: list[str] = []
                for header, value in zip(headers, row):
                    if value is not None:
                        parts.append(f'{header}: {value}')
                if parts:
                    lines.append('; '.join(parts))
            text = '\n'.join(lines).strip()
            if text:
                sections.append(ParsedSection(text=text, metadata={'sheet_name': sheet_name, 'source_type': 'excel'}))
        try:
            wb.close()
        except Exception:
            pass
        return sections

    def _parse_csv(self, file_bytes: bytes) -> list[ParsedSection]:
        sections: list[ParsedSection] = []
        try:
            text_content = file_bytes.decode('utf-8-sig')
        except UnicodeDecodeError:
            try:
                text_content = file_bytes.decode('latin-1')
            except UnicodeDecodeError as exc:
                logger.error('Unable to decode CSV: %s', exc)
                return []
        reader = csv.reader(io.StringIO(text_content))
        rows = list(reader)
        if not rows:
            return []
        headers = rows[0]
        lines: list[str] = []
        for row in rows[1:]:
            parts: list[str] = []
            for header, value in zip(headers, row):
                value = value.strip()
                if value:
                    parts.append(f'{header}: {value}')
            if parts:
                lines.append('; '.join(parts))
        text = '\n'.join(lines).strip()
        if text:
            sections.append(ParsedSection(text=text, metadata={'source_type': 'csv'}))
        return sections