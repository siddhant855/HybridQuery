import time
from typing import List, Dict, Any
from src.agents.graph import run_query
from src.db.connection_manager import ConnectionManager
from src.db.query_executor import QueryExecutor

class TextToSQLEvaluator:

    def __init__(self, project_id: str, db_dialect: str='postgresql'):
        self.project_id = project_id
        self.db_dialect = db_dialect

    def evaluate_test_cases(self, test_cases: List[Dict[str, Any]]) -> Dict[str, Any]:
        results = []
        total_valid = 0
        total_executed = 0
        for case in test_cases:
            question = case['question']
            start_time = time.perf_counter()
            try:
                state = run_query(question, self.project_id, self.db_dialect)
                sanitized_sql = state.get('sql_validation', {}).get('sanitized_sql', '')
                is_valid = state.get('sql_validation', {}).get('valid', False)
                sql_error = state.get('sql_error')
                executed_successfully = state.get('sql_result', {}).get('error') is None if state.get('sql_result') else False
                if is_valid:
                    total_valid += 1
                if executed_successfully:
                    total_executed += 1
                results.append({'question': question, 'generated_sql': sanitized_sql, 'is_valid': is_valid, 'executed_successfully': executed_successfully, 'error': sql_error, 'latency_ms': int((time.perf_counter() - start_time) * 1000)})
            except Exception as e:
                results.append({'question': question, 'error': str(e), 'is_valid': False, 'executed_successfully': False})
        metrics = {'total_cases': len(test_cases), 'valid_sql_rate': total_valid / len(test_cases) if test_cases else 0, 'execution_success_rate': total_executed / len(test_cases) if test_cases else 0, 'results': results}
        return metrics