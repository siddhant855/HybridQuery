from __future__ import annotations
import logging
import time
from datetime import datetime, timezone
from typing import Any
from src.agents.state import AgentState
logger = logging.getLogger(__name__)
_injection_detector = None
_pii_detector = None
_scope_checker = None

def _get_injection_detector():
    global _injection_detector
    if _injection_detector is None:
        from src.guardrails.injection_detector import InjectionDetector
        _injection_detector = InjectionDetector()
    return _injection_detector

def _get_pii_detector():
    global _pii_detector
    if _pii_detector is None:
        from src.guardrails.pii_detector import PIIDetector
        _pii_detector = PIIDetector()
    return _pii_detector

def _get_scope_checker():
    global _scope_checker
    if _scope_checker is None:
        from src.guardrails.scope_checker import ScopeChecker
        _scope_checker = ScopeChecker()
    return _scope_checker

def input_guardrail_node(state: AgentState) -> dict[str, Any]:
    start = time.perf_counter()
    start_ts = datetime.now(timezone.utc).isoformat()
    question: str = state.get('question', '')
    flags: list[dict[str, Any]] = list(state.get('guardrail_flags', []))
    hops: list[dict[str, Any]] = list(state.get('agent_hops', []))
    tokens_used = 0
    status = 'success'
    try:
        is_safe = True
        redacted_question = question
        try:
            detector = _get_injection_detector()
            injection_result = detector.detect(question)
            if not injection_result.is_safe:
                is_safe = False
                flags.append({'check': 'injection_detection', 'passed': False, 'detail': getattr(injection_result, 'details', 'Potential prompt injection detected.')})
                logger.warning('Injection detected in question: %s', getattr(injection_result, 'details', ''))
            else:
                flags.append({'check': 'injection_detection', 'passed': True})
        except Exception as exc:
            logger.error('Injection detector error: %s', exc, exc_info=True)
            flags.append({'check': 'injection_detection', 'passed': False, 'detail': f'Detector error: {exc}'})
            is_safe = False
        try:
            pii = _get_pii_detector()
            pii_result = pii.redact(question)
            redacted_question = pii_result.redacted_text
            if pii_result.was_redacted:
                flags.append({'check': 'pii_detection', 'passed': True, 'detail': f"PII entities redacted: {len(pii_result.entities_found)} found"})
            else:
                flags.append({'check': 'pii_detection', 'passed': True})
        except Exception as exc:
            logger.error('PII detector error: %s', exc, exc_info=True)
            flags.append({'check': 'pii_detection', 'passed': True, 'detail': f'Detector error (non-blocking): {exc}'})
        try:
            scope = _get_scope_checker()
            # We don't have available_tables or available_docs in this state easily, so we just check pattern scope
            scope_result = scope.check(question)
            if not scope_result.in_scope:
                is_safe = False
                flags.append({'check': 'scope_check', 'passed': False, 'detail': getattr(scope_result, 'reason', 'Question out of scope.')})
                logger.warning('Question out of scope: %s', getattr(scope_result, 'reason', ''))
            else:
                flags.append({'check': 'scope_check', 'passed': True})
        except Exception as exc:
            logger.error('Scope checker error: %s', exc, exc_info=True)
            flags.append({'check': 'scope_check', 'passed': True, 'detail': f'Checker error (non-blocking): {exc}'})
        result: dict[str, Any] = {'input_safe': is_safe, 'input_redacted': redacted_question, 'guardrail_flags': flags}
        if not is_safe:
            result['route'] = 'blocked'
            result['final_answer'] = "I'm sorry, but I can't process this request. It was flagged by our safety checks. Please rephrase your question and try again."
    except Exception as exc:
        logger.exception('Unexpected error in input_guardrail_node')
        status = 'error'
        result = {'input_safe': False, 'input_redacted': question, 'guardrail_flags': flags, 'route': 'blocked', 'final_answer': 'An internal error occurred during safety checks. Please try again later.', 'error': str(exc)}
    end = time.perf_counter()
    duration_ms = int((end - start) * 1000)
    hops.append({'agent': 'input_guardrail', 'start_time': start_ts, 'end_time': datetime.now(timezone.utc).isoformat(), 'duration_ms': duration_ms, 'tokens': tokens_used, 'status': status})
    result['agent_hops'] = hops
    return result