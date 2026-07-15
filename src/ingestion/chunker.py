from __future__ import annotations
import logging
import re
from dataclasses import dataclass, field
from typing import Optional
from src.config import settings
from src.ingestion.file_parser import ParsedSection
logger = logging.getLogger(__name__)
_SENTENCE_BOUNDARY_RE = re.compile('(?<=[.!?])\\s+')

@dataclass
class DocumentChunk:
    content: str
    metadata: dict = field(default_factory=dict)
    chunk_index: int = 0

class TextChunker:

    def __init__(self, chunk_size: Optional[int]=None, chunk_overlap: Optional[int]=None) -> None:
        self.chunk_size = chunk_size or settings.ingestion.chunk_size
        self.chunk_overlap = chunk_overlap or settings.ingestion.chunk_overlap
        if self.chunk_overlap >= self.chunk_size:
            raise ValueError(f'chunk_overlap ({self.chunk_overlap}) must be smaller than chunk_size ({self.chunk_size}).')

    def chunk(self, sections: list[ParsedSection]) -> list[DocumentChunk]:
        all_chunks: list[DocumentChunk] = []
        for section in sections:
            if not section.text or not section.text.strip():
                continue
            chunks = self._split_text(section.text, section.metadata)
            all_chunks.extend(chunks)
        return all_chunks

    def _split_text(self, text: str, metadata: dict) -> list[DocumentChunk]:
        text = text.strip()
        if not text:
            return []
        if len(text) <= self.chunk_size:
            return [DocumentChunk(content=text, metadata={**metadata, 'chunk_index': 0}, chunk_index=0)]
        sentences = _SENTENCE_BOUNDARY_RE.split(text)
        sentences = [s.strip() for s in sentences if s.strip()]
        if not sentences:
            return []
        chunks: list[DocumentChunk] = []
        current_sentences: list[str] = []
        current_length = 0
        chunk_index = 0
        for sentence in sentences:
            sentence_len = len(sentence)
            if sentence_len > self.chunk_size:
                if current_sentences:
                    chunk_text = ' '.join(current_sentences).strip()
                    if chunk_text:
                        chunks.append(DocumentChunk(content=chunk_text, metadata={**metadata, 'chunk_index': chunk_index}, chunk_index=chunk_index))
                        chunk_index += 1
                    current_sentences = []
                    current_length = 0
                for start in range(0, sentence_len, self.chunk_size - self.chunk_overlap):
                    fragment = sentence[start:start + self.chunk_size].strip()
                    if fragment:
                        chunks.append(DocumentChunk(content=fragment, metadata={**metadata, 'chunk_index': chunk_index}, chunk_index=chunk_index))
                        chunk_index += 1
                continue
            projected = current_length + sentence_len
            if current_sentences:
                projected += 1
            if projected > self.chunk_size and current_sentences:
                chunk_text = ' '.join(current_sentences).strip()
                if chunk_text:
                    chunks.append(DocumentChunk(content=chunk_text, metadata={**metadata, 'chunk_index': chunk_index}, chunk_index=chunk_index))
                    chunk_index += 1
                overlap_sentences: list[str] = []
                overlap_len = 0
                for s in reversed(current_sentences):
                    if overlap_len + len(s) + (1 if overlap_sentences else 0) > self.chunk_overlap:
                        break
                    overlap_sentences.insert(0, s)
                    overlap_len += len(s) + (1 if len(overlap_sentences) > 1 else 0)
                current_sentences = overlap_sentences
                current_length = sum((len(s) for s in current_sentences)) + max(0, len(current_sentences) - 1)
            current_sentences.append(sentence)
            current_length += sentence_len + (1 if len(current_sentences) > 1 else 0)
        if current_sentences:
            chunk_text = ' '.join(current_sentences).strip()
            if chunk_text:
                chunks.append(DocumentChunk(content=chunk_text, metadata={**metadata, 'chunk_index': chunk_index}, chunk_index=chunk_index))
        logger.debug('Split text (%d chars) into %d chunks (size=%d, overlap=%d).', len(text), len(chunks), self.chunk_size, self.chunk_overlap)
        return chunks