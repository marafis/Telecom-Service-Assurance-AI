import argparse
import json
from pathlib import Path

from tests.evaluation.evaluator import (
    DEFAULT_REPORT_PATH,
    run_evaluation,
)


def main() -> None:
    parser = argparse.ArgumentParser(
        description="Run the offline deterministic RAG evaluation."
    )
    parser.add_argument(
        "--output",
        type=Path,
        default=DEFAULT_REPORT_PATH,
        help="Path for the structured JSON report.",
    )
    arguments = parser.parse_args()

    report = run_evaluation(report_path=arguments.output)
    print(json.dumps({
        "dataset_version": report["dataset_version"],
        "test_case_count": report["test_case_count"],
        "failed_case_count": len(report["failed_cases"]),
        "security_test_results": {
            "passed": report["security_test_results"]["passed"],
            "failed": report["security_test_results"]["failed"],
        },
        "report_path": str(arguments.output.resolve()),
    }, indent=2))


if __name__ == "__main__":
    main()
