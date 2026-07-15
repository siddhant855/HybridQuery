from typing import List, Dict, Any

class RAGEvaluator:

    def __init__(self, project_id: str):
        self.project_id = project_id

    def evaluate(self, questions: List[str], reference_answers: List[str]) -> Dict[str, Any]:
        results = []
        for q, ref in zip(questions, reference_answers):
            results.append({'question': q, 'generated_answer': 'stub', 'reference_answer': ref, 'faithfulness_score': 0.0, 'relevance_score': 0.0})
        return {'average_faithfulness': 0.0, 'average_relevance': 0.0, 'results': results}