"""Lab 3: the promotion gate. Only a better model, within the latency budget, becomes @champion.

    MLFLOW_TRACKING_URI=http://localhost:5000 python -m src.train.promote

Exit code 1 = the gate blocked the challenger (the GitHub Actions job fails and the current
champion keeps serving). On success, the champion is exported to artifacts/ for the image build,
with metadata that links the image to the commit and the MLflow run (lineage).
"""

import json
import os
import shutil
import sys
from pathlib import Path

import joblib
import mlflow
from mlflow import MlflowClient

from src.train.experiment import LATENCY_BUDGET_MS, REPORTS
from src.train.train import DATA_FILE

MODEL_NAME = "churn"
TOLERANCE = 0.01  # a challenger may not be worse than the champion by more than this
OUT = Path("artifacts")


def main() -> int:
    mlflow.set_tracking_uri(os.getenv("MLFLOW_TRACKING_URI", "sqlite:///mlflow.db"))
    client = MlflowClient()
    new = json.loads((REPORTS / "challenger.json").read_text())

    try:
        champ = client.get_model_version_by_alias(MODEL_NAME, "champion")
        old = client.get_run(champ.run_id).data.metrics
    except Exception:
        champ, old = None, None

    fast = new["p95_latency_ms"] <= LATENCY_BUDGET_MS
    if old is None:
        verdict, reason = True, "no champion yet: the first model becomes champion"
    else:
        drop = old["f1_new_customers"] - new["f1_new_customers"]
        auc_drop = old["auc"] - new["auc"]
        verdict = fast and drop <= TOLERANCE and auc_drop <= TOLERANCE
        reason = (
            f"challenger f1_new_customers={new['f1_new_customers']:.3f} auc={new['auc']:.3f} "
            f"p95={new['p95_latency_ms']:.1f}ms vs champion v{champ.version} "
            f"f1_new_customers={old['f1_new_customers']:.3f} auc={old['auc']:.3f}"
        )

    summary = os.getenv("GITHUB_STEP_SUMMARY")
    if not verdict:
        msg = f"Gate FAILED: keeping the current champion. {reason}"
        print(msg)
        if summary:
            Path(summary).open("a").write(f"### Promotion gate: blocked\n{msg}\n")
        return 1

    mv = mlflow.register_model(new["model_uri"], MODEL_NAME)
    client.set_registered_model_alias(MODEL_NAME, "champion", mv.version)
    print(f"Gate passed: {reason}. churn v{mv.version} is now @champion")

    OUT.mkdir(exist_ok=True)
    local = mlflow.artifacts.download_artifacts(f"models:/{MODEL_NAME}@champion")
    model = mlflow.sklearn.load_model(local)
    joblib.dump(model, OUT / "model.joblib")
    meta = {
        "model_version": os.getenv("GITHUB_SHA", "local")[:7],
        "registry_version": f"{MODEL_NAME} v{mv.version} @champion",
        "mlflow_run_id": new["run_id"],
        "candidate": new["candidate"],
        "data_file": DATA_FILE,
        "auc": new["auc"],
        "f1_new_customers": new["f1_new_customers"],
    }
    (OUT / "metadata.json").write_text(json.dumps(meta, indent=2))
    shutil.copy(REPORTS / "candidates.md", OUT / "candidates.md")
    if summary:
        Path(summary).open("a").write(f"### Promotion gate: passed\n{reason}\n\n`{json.dumps(meta)}`\n")
    return 0


if __name__ == "__main__":
    sys.exit(main())
