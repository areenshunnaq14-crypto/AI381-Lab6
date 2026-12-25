
"""Lab 6: Evaluate the agent on the golden set and fail when quality is too low."""

import argparse
import json
import re
import sys
from pathlib import Path

from llm import agent, settings

HERE = Path(__file__).parent
ARABIC_DIGITS = str.maketrans("٠١٢٣٤٥٦٧٨٩", "0123456789")

JUDGE = (
    "You are a strict grader. Question: {q}\n"
    "Expected key facts: {e}\n"
    "Answer to grade: {a}\n"
    "Score 1 to 5: 5 = correct, complete, short and in the question's language; "
    "3 = partly right; 1 = wrong or invented. "
    "Reply with only: SCORE: <number>"
)


def normalise(text: str) -> str:
    """Normalize Arabic-Indic digits and letter case."""
    return text.translate(ARABIC_DIGITS).lower()


def exact(answer: str, expected: list[str]) -> bool:
    """Check whether any expected string appears in the answer."""
    return any(normalise(item) in normalise(answer) for item in expected)


def judge(client, model: str, question: str, expected: list[str], answer: str) -> float:
    """Ask the LLM to grade an answer from 1 to 5, then scale it to 0..1."""
    reply = client.chat.completions.create(
        model=model,
        messages=[
            {
                "role": "user",
                "content": JUDGE.format(
                    q=question,
                    e=", ".join(expected),
                    a=answer,
                ),
            }
        ],
        temperature=0,
        max_tokens=20,
        extra_body=settings.NO_THINKING,
    )

    content = agent.strip_thinking(reply.choices[0].message.content or "")
    found = re.search(r"SCORE:\s*([1-5])", content, re.IGNORECASE)

    return (int(found.group(1)) - 1) / 4 if found else 0.0


def validate_golden(rows: list[dict]) -> None:
    """Validate the golden set structure and minimum requirements."""
    if not rows:
        raise ValueError("Golden set is empty.")

    if len(rows) < 20:
        raise ValueError(
            f"Golden set must contain at least 20 questions. Found: {len(rows)}"
        )

    arabic_count = sum(row.get("lang") == "ar" for row in rows)
    if arabic_count < 5:
        raise ValueError(
            f"Golden set must contain at least 5 Arabic questions. Found: {arabic_count}"
        )

    valid_types = {"rag", "tool", "refusal"}

    for index, row in enumerate(rows, start=1):
        required_fields = {"id", "lang", "type", "question", "expected"}

        missing = required_fields - row.keys()
        if missing:
            raise ValueError(
                f"Question {index} is missing fields: {', '.join(sorted(missing))}"
            )

        if row["type"] not in valid_types:
            raise ValueError(
                f"Invalid type in question {row['id']}: {row['type']}"
            )

        if not isinstance(row["expected"], list) or not row["expected"]:
            raise ValueError(
                f"Question {row['id']} must have a non-empty expected list."
            )


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument(
        "--golden",
        default=str(HERE / "golden.jsonl"),
    )
    parser.add_argument("--threshold", type=float, default=0.7)
    parser.add_argument(
        "--no-judge",
        action="store_true",
        help="Exact match only",
    )
    parser.add_argument(
        "--types",
        default="",
        help="Only selected types, for example rag,refusal",
    )
    parser.add_argument(
        "--out",
        default="reports/llm_eval.json",
    )

    args = parser.parse_args()

    if not 0 <= args.threshold <= 1:
        print("ERROR: Threshold must be between 0 and 1.")
        return 1

    golden_path = Path(args.golden)

    if not golden_path.exists():
        print(f"ERROR: Golden set file not found: {golden_path}")
        return 1

    try:
        rows = [
            json.loads(line)
            for line in golden_path.read_text(encoding="utf-8").splitlines()
            if line.strip()
        ]

        validate_golden(rows)

    except (json.JSONDecodeError, ValueError) as err:
        print(f"ERROR: Invalid golden set: {err}")
        return 1

    if args.types:
        selected_types = {
            item.strip()
            for item in args.types.split(",")
            if item.strip()
        }

        rows = [row for row in rows if row["type"] in selected_types]

        if not rows:
            print("ERROR: No questions match the selected types.")
            return 1

    print(f"Running evaluation on {len(rows)} questions...")

    try:
        client = agent.get_client()
        model = settings.model()

        results = []

        for row in rows:
            output = agent.answer(
                row["question"],
                client=client,
                model=model,
            )

            answer = output["answer"]
            exact_match = exact(answer, row["expected"])

            score = (
                None
                if args.no_judge
                else judge(
                    client,
                    model,
                    row["question"],
                    row["expected"],
                    answer,
                )
            )

            results.append(
                {
                    "id": row["id"],
                    "lang": row["lang"],
                    "type": row["type"],
                    "exact": exact_match,
                    "judge": score,
                    "answer": answer,
                }
            )

            shown_score = "-" if score is None else f"{score:.2f}"

            print(
                f"{row['id']:5s} {row['type']:8s} {row['lang']} "
                f"exact={'yes' if exact_match else 'NO '} "
                f"judge={shown_score}"
            )

    except Exception as err:
        print(f"ERROR: Evaluation failed: {err}")
        return 1

    exact_rate = sum(row["exact"] for row in results) / len(results)

    judge_rate = (
        None
        if args.no_judge
        else sum(row["judge"] for row in results) / len(results)
    )

    by_lang = {}

    for lang in {row["lang"] for row in results}:
        language_results = [
            row["exact"] for row in results if row["lang"] == lang
        ]
        by_lang[lang] = sum(language_results) / len(language_results)

    summary = {
        "questions": len(results),
        "exact_match": exact_rate,
        "judge": judge_rate,
        "exact_by_language": by_lang,
        "threshold": args.threshold,
    }

    output_path = Path(args.out)
    output_path.parent.mkdir(parents=True, exist_ok=True)

    report = json.dumps(
        {
            "summary": summary,
            "results": results,
        },
        ensure_ascii=False,
        indent=2,
    )

    output_path.write_text(report, encoding="utf-8")

    print("\nEvaluation summary:")
    print(json.dumps(summary, ensure_ascii=False, indent=2))

    try:
        import mlflow

        mlflow.set_experiment("lab6-eval")

        with mlflow.start_run(run_name="golden-set"):
            metrics = {"exact_match": exact_rate}

            if judge_rate is not None:
                metrics["judge"] = judge_rate

            mlflow.log_metrics(metrics)
            mlflow.log_artifact(str(output_path))

    except Exception as err:
        print(f"MLflow logging skipped: {err}")

    failed = (
        exact_rate < args.threshold
        or (judge_rate is not None and judge_rate < args.threshold)
    )

    print(
        "FAILED: quality below the threshold"
        if failed
        else "PASSED"
    )

    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main())
