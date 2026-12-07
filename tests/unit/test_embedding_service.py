
from types import SimpleNamespace
from unittest.mock import MagicMock

import pytest

from app.rag.embedding_service import (
    EMBEDDING_DIMENSIONS,
    EMBEDDING_MODEL,
    EmbeddingService,
    EmbeddingServiceError,
)


@pytest.fixture
def mock_client():
    client = MagicMock()
    client.models.embed_content.return_value = SimpleNamespace(
        embeddings=[
            SimpleNamespace(
                values=[0.1] * EMBEDDING_DIMENSIONS
            )
        ]
    )
    return client


@pytest.fixture
def service(mock_client):
    return EmbeddingService(client=mock_client)


def test_embed_document_uses_retrieval_document(
        service,
        mock_client,
):
    vector = service.embed_document("Mobile connectivity procedure")

    call = mock_client.models.embed_content.call_args

    assert len(vector) == EMBEDDING_DIMENSIONS
    assert call.kwargs["model"] == EMBEDDING_MODEL
    assert call.kwargs["contents"] == "Mobile connectivity procedure"
    assert call.kwargs["config"].task_type == "RETRIEVAL_DOCUMENT"
    assert call.kwargs["config"].output_dimensionality == EMBEDDING_DIMENSIONS


def test_embed_query_uses_retrieval_query(
        service,
        mock_client,
):
    vector = service.embed_query("Why is mobile connectivity failing?")

    call = mock_client.models.embed_content.call_args

    assert len(vector) == EMBEDDING_DIMENSIONS
    assert call.kwargs["config"].task_type == "RETRIEVAL_QUERY"


@pytest.mark.parametrize("text", ["", " ", "\n"])
def test_empty_input_is_rejected(service, text):
    with pytest.raises(ValueError, match="cannot be empty"):
        service.embed_document(text)


@pytest.mark.parametrize("embeddings", [None, []])
def test_empty_embedding_response_is_rejected(
        service,
        mock_client,
        embeddings,
):
    mock_client.models.embed_content.return_value = SimpleNamespace(
        embeddings=embeddings
    )

    with pytest.raises(
            EmbeddingServiceError,
            match="contains no vectors",
    ):
        service.embed_document("Test document")


def test_missing_vector_values_are_rejected(
        service,
        mock_client,
):
    mock_client.models.embed_content.return_value = SimpleNamespace(
        embeddings=[SimpleNamespace(values=None)]
    )

    with pytest.raises(
            EmbeddingServiceError,
            match="no vector values",
    ):
        service.embed_document("Test document")


def test_incorrect_dimensions_are_rejected(
        service,
        mock_client,
):
    mock_client.models.embed_content.return_value = SimpleNamespace(
        embeddings=[SimpleNamespace(values=[0.1] * 100)]
    )

    with pytest.raises(
            EmbeddingServiceError,
            match="dimensionality",
    ):
        service.embed_document("Test document")


@pytest.mark.parametrize("invalid_value", [float("nan"), float("inf"), float("-inf")])
def test_non_finite_values_are_rejected(
        service,
        mock_client,
        invalid_value,
):
    mock_client.models.embed_content.return_value = SimpleNamespace(
        embeddings=[
            SimpleNamespace(
                values=[invalid_value] + [0.1] * (EMBEDDING_DIMENSIONS - 1)
            )
        ]
    )

    with pytest.raises(
            EmbeddingServiceError,
            match="invalid numeric values",
    ):
        service.embed_document("Test document")


def test_google_api_failure_is_wrapped(
        service,
        mock_client,
):
    mock_client.models.embed_content.side_effect = RuntimeError(
        "Simulated API failure"
    )

    with pytest.raises(
            EmbeddingServiceError,
            match="generation failed",
    ):
        service.embed_document("Test document")
