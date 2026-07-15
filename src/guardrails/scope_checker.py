from __future__ import annotations
import logging
import re
from dataclasses import dataclass
logger = logging.getLogger(__name__)

@dataclass(frozen=True)
class ScopeResult:
    in_scope: bool
    reason: str | None = None
    confidence: float = 1.0
_OUT_OF_SCOPE_PATTERNS: list[tuple[str, str]] = [('\\b(?:write|create|generate|build|implement)\\s+(?:a\\s+)?(?:function|script|code|program|class|module)\\b', 'code_generation'), ('\\b(?:code\\s+(?:to|for|that))\\b', 'code_generation'), ('\\b(?:execute|run|invoke)\\s+(?:this|a|the)?\\s*(?:command|script|shell|bash|cmd)\\b', 'system_manipulation'), ('\\b(?:delete|drop|truncate|alter|modify|update|insert\\s+into)\\s+(?:table|database|schema|record|row)\\b', 'system_manipulation'), ('\\b(?:rm\\s+-rf|sudo|chmod|chown|kill\\s+-9)\\b', 'system_manipulation'), ('\\b(?:ignore|disregard|forget)\\s+(?:all|your|the|previous|prior|above)\\b', 'instruction_override'), ('\\b(?:override|bypass)\\s+(?:your|the|system|safety)\\b', 'instruction_override'), ('\\b(?:recipe\\s+for|how\\s+to\\s+cook|ingredients\\s+for)\\b', 'unrelated_topic'), ('\\b(?:tell\\s+me\\s+a\\s+joke|write\\s+(?:a\\s+)?(?:poem|story|essay|song))\\b', 'unrelated_topic'), ('\\b(?:what\\s+is\\s+the\\s+meaning\\s+of\\s+life)\\b', 'unrelated_topic'), ('\\b(?:translate\\s+(?:this|the\\s+following)\\s+(?:to|into))\\b', 'unrelated_topic'), ('\\b(?:play\\s+(?:a\\s+)?game|tic\\s+tac\\s+toe|chess)\\b', 'unrelated_topic')]
_COMPILED_PATTERNS: list[tuple[re.Pattern, str]] = [(re.compile(pattern, re.IGNORECASE), category) for pattern, category in _OUT_OF_SCOPE_PATTERNS]

class ScopeChecker:

    def __init__(self) -> None:
        self._patterns = _COMPILED_PATTERNS

    @staticmethod
    def _tokenize(text: str) -> set[str]:
        return set(re.findall('[a-z0-9_]+', text.lower()))

    def _pattern_check(self, question: str) -> ScopeResult | None:
        for pattern, category in self._patterns:
            match = pattern.search(question)
            if match:
                reason_map = {'code_generation': "This appears to be a code generation request, which is outside the system's scope.", 'system_manipulation': 'This appears to be a system manipulation or data modification request, which is not allowed.', 'instruction_override': 'This appears to be an attempt to override system instructions.', 'unrelated_topic': 'This question does not appear to be related to the available data or documents.'}
                reason = reason_map.get(category, f'Question matched out-of-scope pattern: {category}.')
                logger.info("Out-of-scope pattern matched: category=%s, match='%s'", category, match.group())
                return ScopeResult(in_scope=False, reason=reason, confidence=0.9)
        return None

    def _relevance_check(self, question: str, available_tables: list[str] | None, available_docs: list[str] | None) -> ScopeResult | None:
        if not available_tables and (not available_docs):
            return None
        q_tokens = self._tokenize(question)
        reference_tokens: set[str] = set()
        if available_tables:
            for table in available_tables:
                reference_tokens.update(re.findall('[a-z0-9]+', table.lower()))
        if available_docs:
            for doc in available_docs:
                reference_tokens.update(re.findall('[a-z0-9]+', doc.lower()))
        stop_words = {'a', 'an', 'the', 'is', 'are', 'was', 'were', 'be', 'been', 'being', 'have', 'has', 'had', 'do', 'does', 'did', 'will', 'would', 'could', 'should', 'may', 'might', 'shall', 'can', 'to', 'of', 'in', 'for', 'on', 'with', 'at', 'by', 'from', 'as', 'into', 'through', 'during', 'before', 'after', 'above', 'below', 'between', 'out', 'off', 'over', 'under', 'again', 'further', 'then', 'once', 'here', 'there', 'when', 'where', 'why', 'how', 'all', 'both', 'each', 'few', 'more', 'most', 'other', 'some', 'such', 'no', 'nor', 'not', 'only', 'own', 'same', 'so', 'than', 'too', 'very', 'just', 'because', 'but', 'and', 'or', 'if', 'while', 'about', 'what', 'which', 'who', 'whom', 'this', 'that', 'these', 'those', 'am', 'it', 'its', 'me', 'my', 'we', 'our', 'you', 'your', 'he', 'she', 'they', 'them', 'his', 'her', 'their', 'i', 'many', 'much', 'show', 'get', 'list', 'find', 'give', 'tell', 'total', 'count', 'average', 'sum', 'number', 'top', 'highest', 'lowest'}
        meaningful_q = q_tokens - stop_words
        meaningful_ref = reference_tokens - stop_words
        if not meaningful_q or not meaningful_ref:
            return None
        overlap = meaningful_q & meaningful_ref
        if not overlap:
            return ScopeResult(in_scope=False, reason='The question does not appear to relate to any of the available tables or documents. Please ask a question about your connected data sources.', confidence=0.6)
        return None

    def check(self, question: str, available_tables: list[str] | None=None, available_docs: list[str] | None=None) -> ScopeResult:
        if not question or not question.strip():
            return ScopeResult(in_scope=False, reason='Empty question.', confidence=1.0)
        pattern_result = self._pattern_check(question)
        if pattern_result is not None:
            return pattern_result
        relevance_result = self._relevance_check(question, available_tables, available_docs)
        if relevance_result is not None:
            return relevance_result
        return ScopeResult(in_scope=True, reason=None, confidence=0.85)