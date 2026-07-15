from __future__ import annotations
import logging
from typing import Optional
import numpy as np
from src.config import settings
logger = logging.getLogger(__name__)

class Embedder:

    def __init__(self, model_name: Optional[str]=None) -> None:
        self._model_name = model_name or settings.embeddings.model
        self._model = None
        self._batch_size = settings.embeddings.batch_size

    def _load_model(self) -> None:
        if self._model is not None:
            return
        try:
            from sentence_transformers import SentenceTransformer
        except ImportError as exc:
            raise ImportError('sentence-transformers is required for embedding generation. Install it with: pip install sentence-transformers') from exc
        logger.info('Loading embedding model: %s', self._model_name)
        self._model = SentenceTransformer(self._model_name)
        logger.info('Embedding model loaded — dimension=%d', self.dimension)

    def embed(self, texts: list[str]) -> list[list[float]]:
        if not texts:
            return []
        self._load_model()
        all_embeddings: list[np.ndarray] = []
        for batch_start in range(0, len(texts), self._batch_size):
            batch = texts[batch_start:batch_start + self._batch_size]
            logger.debug('Embedding batch %d–%d of %d texts.', batch_start, batch_start + len(batch), len(texts))
            embeddings = self._model.encode(batch, show_progress_bar=False, convert_to_numpy=True)
            all_embeddings.append(embeddings)
        combined = np.vstack(all_embeddings)
        return combined.tolist()

    def embed_single(self, text: str) -> list[float]:
        result = self.embed([text])
        return result[0]

    @property
    def dimension(self) -> int:
        self._load_model()
        return self._model.get_sentence_embedding_dimension()