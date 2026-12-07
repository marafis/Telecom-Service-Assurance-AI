import math
from google import genai
from google.genai import types


EMBEDDING_MODEL = "gemini-embedding-001"
EMBEDDING_DIMENSIONS = 768


class EmbeddingServiceError(RuntimeError):
    """Raised when embedding generation fails."""


class EmbeddingService:
    """
    Generates document and query embeddings using Vertex AI.
    """

    def __init__(self, client: genai.Client | None = None):
        self.client = (
            client if client is not None else genai.Client()
        )

    def embed_document(self, text: str) -> list[float]:
        return self._embed(
            text=text,
            task_type="RETRIEVAL_DOCUMENT",
        )

    def embed_query(self, text: str) -> list[float]:
        return self._embed(
            text=text,
            task_type="RETRIEVAL_QUERY",
        )

    def _embed(
            self,
            text: str,
            task_type: str,
    ) -> list[float]:

        if not text or not text.strip():
            raise ValueError("Embedding input cannot be empty.")

        try:
            response = self.client.models.embed_content(
                model=EMBEDDING_MODEL,
                contents=text,
                config=types.EmbedContentConfig(
                    task_type=task_type,
                    output_dimensionality=EMBEDDING_DIMENSIONS,
                ),
            )

            if not response.embeddings:
                raise EmbeddingServiceError(
                    "Embedding response contains no vectors."
                )

            values = response.embeddings[0].values

            if values is None:
                raise EmbeddingServiceError(
                    "Embedding response contains no vector values."
                )

            vector = [float(value) for value in values]

            if len(vector) != EMBEDDING_DIMENSIONS:
                raise EmbeddingServiceError(
                    "Unexpected embedding dimensionality."
                )

            if not all(math.isfinite(value) for value in vector):
                raise EmbeddingServiceError(
                    "Embedding contains invalid numeric values."
                )

            return vector

        except EmbeddingServiceError:
            raise

        except Exception as exc:
            raise EmbeddingServiceError(
                "Google Vertex AI embedding generation failed."
            ) from exc
