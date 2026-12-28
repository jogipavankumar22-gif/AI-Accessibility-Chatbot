import hashlib
from typing import Dict, List, Tuple
import numpy as np

try:
    import faiss  # type: ignore
    from sentence_transformers import SentenceTransformer  # type: ignore
except ImportError:
    faiss = None
    SentenceTransformer = None


class VectorSearchService:
    """
    Optional FAISS + HuggingFace SentenceTransformer document retrieval service.
    Falls back to lightweight deterministic hashed n-gram cosine similarity when
    optional ML packages are not installed.
    """

    def __init__(self) -> None:
        self._model = None
        self._documents: List[Dict[str, str]] = []
        self._vectors: List[np.ndarray] = []
        self._faiss_index = None

    def _embed_text(self, text: str) -> np.ndarray:
        if SentenceTransformer is not None:
            if self._model is None:
                self._model = SentenceTransformer("all-MiniLM-L6-v2")
            vec = self._model.encode([text], normalize_embeddings=True)[0]
            return np.asarray(vec, dtype=np.float32)

        # Lightweight deterministic bag-of-words/trigram hashing fallback (dim=256)
        dim = 256
        vec = np.zeros(dim, dtype=np.float32)
        tokens = text.lower().split()
        for tok in tokens:
            digest = int(hashlib.md5(tok.encode("utf-8")).hexdigest(), 16)
            vec[digest % dim] += 1.0
        norm = np.linalg.norm(vec)
        if norm > 0:
            vec /= norm
        return vec

    def index_document(self, doc_id: str, title: str, text: str, user_id: str = "") -> None:
        if not text.strip():
            return
        vec = self._embed_text(text[:4000])
        self._documents.append({"doc_id": doc_id, "user_id": user_id, "title": title, "snippet": text[:300]})
        self._vectors.append(vec)
        if faiss is not None:
            if self._faiss_index is None:
                self._faiss_index = faiss.IndexFlatIP(len(vec))
            self._faiss_index.add(np.expand_dims(vec, axis=0))

    def search(self, query: str, top_k: int = 3, user_id: str = "") -> List[Tuple[Dict[str, str], float]]:
        if not self._documents:
            return []
        q_vec = self._embed_text(query)
        results: List[Tuple[Dict[str, str], float]] = []
        for idx, doc in enumerate(self._documents):
            if user_id and doc.get("user_id") != user_id:
                continue
            score = float(np.dot(self._vectors[idx], q_vec))
            clean_doc = {k: v for k, v in doc.items() if k != "user_id"}
            results.append((clean_doc, score))
        results.sort(key=lambda item: item[1], reverse=True)
        return results[:top_k]


vector_service = VectorSearchService()
