from __future__ import annotations
import logging
from dataclasses import dataclass, field
from typing import List
from src.config import settings
logger = logging.getLogger(__name__)
_PRESIDIO_AVAILABLE = False
_PRESIDIO_IMPORT_ERROR: str | None = None
try:
    from presidio_analyzer import AnalyzerEngine
    from presidio_anonymizer import AnonymizerEngine
    _PRESIDIO_AVAILABLE = True
except ImportError as exc:
    _PRESIDIO_IMPORT_ERROR = f'Presidio is not installed or spaCy models are missing: {exc}. Install with: pip install presidio-analyzer presidio-anonymizer && python -m spacy download en_core_web_lg'
    logger.warning(_PRESIDIO_IMPORT_ERROR)

@dataclass(frozen=True)
class PIIEntity:
    entity_type: str
    start: int
    end: int
    score: float
    text: str

@dataclass(frozen=True)
class RedactionResult:
    redacted_text: str
    entities_found: list[PIIEntity]
    was_redacted: bool

class PIIDetector:
    _DEFAULT_THRESHOLD: float = 0.5
    _OUTPUT_THRESHOLD: float = 0.3

    def __init__(self, entities: list[str] | None=None) -> None:
        if not _PRESIDIO_AVAILABLE:
            raise RuntimeError(f'PIIDetector cannot be initialised: {_PRESIDIO_IMPORT_ERROR}')
        self._entities: list[str] = list(entities) if entities is not None else list(settings.guardrails.pii_entities)
        self._analyzer = AnalyzerEngine()
        self._anonymizer = AnonymizerEngine()

    def _analyze(self, text: str, threshold: float=_DEFAULT_THRESHOLD) -> list[PIIEntity]:
        results = self._analyzer.analyze(text=text, entities=self._entities, language='en', score_threshold=threshold)
        entities: list[PIIEntity] = []
        for r in results:
            entities.append(PIIEntity(entity_type=r.entity_type, start=r.start, end=r.end, score=r.score, text=text[r.start:r.end]))
        return entities

    def _redact_with_threshold(self, text: str, threshold: float) -> RedactionResult:
        entities = self._analyze(text, threshold=threshold)
        if not entities:
            return RedactionResult(redacted_text=text, entities_found=[], was_redacted=False)
        analyzer_results = self._analyzer.analyze(text=text, entities=self._entities, language='en', score_threshold=threshold)
        anonymized = self._anonymizer.anonymize(text=text, analyzer_results=analyzer_results)
        return RedactionResult(redacted_text=anonymized.text, entities_found=entities, was_redacted=True)

    def detect(self, text: str) -> list[PIIEntity]:
        if not text or not text.strip():
            return []
        return self._analyze(text, threshold=self._DEFAULT_THRESHOLD)

    def redact(self, text: str) -> RedactionResult:
        if not text or not text.strip():
            return RedactionResult(redacted_text=text, entities_found=[], was_redacted=False)
        return self._redact_with_threshold(text, threshold=self._DEFAULT_THRESHOLD)

    def redact_output(self, text: str) -> RedactionResult:
        if not text or not text.strip():
            return RedactionResult(redacted_text=text, entities_found=[], was_redacted=False)
        return self._redact_with_threshold(text, threshold=self._OUTPUT_THRESHOLD)