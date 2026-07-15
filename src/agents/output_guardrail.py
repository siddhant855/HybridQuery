import time
from typing import Any
from src.agents.state import AgentState
_pii_detector = None

def get_pii_detector():
    global _pii_detector
    if _pii_detector is None:
        try:
            from src.guardrails.pii_detector import PIIDetector
            # Only redact truly sensitive PII in outputs — NOT person names
            # Names are essential context in document Q&A answers
            output_entities = ['PHONE_NUMBER', 'EMAIL_ADDRESS', 'CREDIT_CARD', 'US_SSN', 'IP_ADDRESS']
            _pii_detector = PIIDetector(entities=output_entities)
        except RuntimeError:
            _pii_detector = None
    return _pii_detector

def output_guardrail_node(state: AgentState) -> dict[str, Any]:
    start_time = time.perf_counter()
    final_answer = state.get('final_answer', '')
    output_safe = True
    output_redacted = final_answer
    flags = []
    detector = get_pii_detector()
    if detector:
        res = detector.redact_output(final_answer)
        output_redacted = res.redacted_text
        if res.was_redacted:
            flags.append({'type': 'pii_redaction', 'details': f'Redacted {len(res.entities_found)} entities.'})
    end_time = time.perf_counter()
    duration_ms = int((end_time - start_time) * 1000)
    return {'output_safe': output_safe, 'output_redacted': output_redacted, 'guardrail_flags': state.get('guardrail_flags', []) + flags, 'agent_hops': [{'agent': 'output_guardrail', 'start_time': start_time, 'end_time': end_time, 'duration_ms': duration_ms, 'tokens': 0, 'status': 'success'}]}