from datetime import date

from tests.evaluation.evaluator import (
    evaluate_generation_case,
    precision_recall_metrics,
    run_evaluation,
)


def test_precision_recall_metrics_for_known_ranking():
    metrics = precision_recall_metrics(
        relevant_document_ids={"DOC-A", "DOC-B"},
        retrieved_document_ids=["DOC-X", "DOC-A", "DOC-B"],
        k=3,
    )

    assert metrics == {
        "precision_at_k": 2 / 3,
        "recall_at_k": 1.0,
        "f1_at_k": 0.8,
        "mean_reciprocal_rank": 0.5,
        "hit_rate_at_k": 1.0,
    }


def test_generation_evaluation_detects_unsupported_and_invalid_citations():
    case = {
        "case_id": "negative-reference",
        "answer": (
            "Operational findings: The network is healthy.\n"
            "Retrieved knowledge: [[MADE-UP@9#Unknown]] says to replace equipment.\n"
            "Recommendations: Check service telemetry.\n"
            "Unverified assumptions: None."
        ),
        "operational_facts": [],
        "claims": [
            {
                "text": "The network is healthy.",
                "source": "operational",
                "support_phrase": "The network is healthy.",
                "section": "Operational findings",
            },
            {
                "text": "replace equipment",
                "source": "knowledge",
                "support_phrase": "replace equipment",
                "citation": "MADE-UP@9#Unknown",
                "section": "Retrieved knowledge",
            },
        ],
        "query_terms": ["network"],
    }

    result = evaluate_generation_case(case, evidence=[])

    assert result["unsupported_claim_count"] == 2
    assert result["citation_correctness"] == 0.0
    assert result["faithfulness"] == 0.0


def test_evaluation_report_is_structured_repeatable_and_persisted(tmp_path):
    report_path = tmp_path / "report.json"

    report = run_evaluation(report_path=report_path)
    repeated = run_evaluation()

    assert report["dataset_version"] == "1.0"
    assert date.fromisoformat(
        report["evaluation_timestamp"][:10]
    )
    assert report["test_case_count"] == (
        len(report["retrieval_case_results"])
        + len(report["generation_case_results"])
        + report["security_test_results"]["total"]
    )
    assert set(report["retrieval_metrics"]) == {
        "precision_at_k",
        "recall_at_k",
        "f1_at_k",
        "mean_reciprocal_rank",
        "hit_rate_at_k",
    }
    assert set(report["generation_metrics"]) >= {
        "faithfulness",
        "groundedness",
        "answer_relevance",
        "citation_correctness",
        "unsupported_claim_count",
        "operational_knowledge_separation",
    }
    assert report["security_test_results"]["passed"] == (
        report["security_test_results"]["total"]
    )
    assert report["failed_cases"] == []
    assert report["retrieval_metrics"] == repeated["retrieval_metrics"]
    assert report["generation_metrics"] == repeated["generation_metrics"]
    assert report["security_test_results"]["checks"] == (
        repeated["security_test_results"]["checks"]
    )
    assert report_path.is_file()
