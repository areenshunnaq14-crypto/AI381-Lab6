"""Lab 3: train three candidate models, track everything in MLflow, and pick a challenger.

    MLFLOW_TRACKING_URI=http://localhost:5000 python -m src.train.experiment

Each run logs parameters, metrics (overall and per slice), the data hash, the model signature
and the model itself. The best candidate is written to reports/challenger.json for the gate.
"""

import hashlib
import json
import os
import pickle
import time
from pathlib import Path

import mlflow
import numpy as np
import pandas as pd
from mlflow.models import infer_signature
from sklearn.ensemble import HistGradientBoostingClassifier, RandomForestClassifier
from sklearn.linear_model import LogisticRegression
from sklearn.metrics import f1_score, roc_auc_score
from sklearn.model_selection import train_test_split

from src import schema
from src.train.train import DATA_FILE, build_model

EXPERIMENT = "churn"
LATENCY_BUDGET_MS = 50
REPORTS = Path("reports")
# MLflow 3 saves scikit-learn models with skops (no pickle). Tree models need their node storage
# listed as trusted: we trained these models ourselves, so we trust exactly these two types.
TRUSTED_TYPES = ["sklearn.tree._tree.Tree", "sklearn.ensemble._hist_gradient_boosting.predictor.TreePredictor"]

CANDIDATES = {
    "logistic_regression": LogisticRegression(max_iter=1000, C=1.0),
    "random_forest": RandomForestClassifier(n_estimators=100, max_depth=8, random_state=42),
    "gradient_boosting": HistGradientBoostingClassifier(max_depth=4, learning_rate=0.08, random_state=42),
}


def split(data_file: str = DATA_FILE):
    df = schema.validate(pd.read_csv(data_file))
    X, y = df[schema.FEATURES], df[schema.TARGET]
    return train_test_split(X, y, test_size=0.25, random_state=42, stratify=y)


def p95_latency_ms(model, X: pd.DataFrame, n: int = 200) -> float:
    """Latency of a single-row prediction, the way the API calls the model."""
    rows = [X.iloc[[i % len(X)]] for i in range(n)]
    times = []
    for row in rows:
        t = time.perf_counter()
        model.predict_proba(row)
        times.append((time.perf_counter() - t) * 1000)
    return float(np.percentile(times, 95))


def evaluate(model, X_te, y_te) -> dict:
    proba = model.predict_proba(X_te)[:, 1]
    pred = proba > 0.5
    new = (X_te["tenure_months"] < 12).to_numpy()  # slice: customers in their first year
    m2m = (X_te["contract"] == "month-to-month").to_numpy()  # slice: month-to-month contracts
    return {
        "auc": roc_auc_score(y_te, proba),
        "f1": f1_score(y_te, pred),
        "f1_new_customers": f1_score(y_te[new], pred[new]),
        "f1_month_to_month": f1_score(y_te[m2m], pred[m2m]),
        "p95_latency_ms": p95_latency_ms(model, X_te),
        "model_size_kb": len(pickle.dumps(model)) / 1024,
    }


def main(data_file: str = DATA_FILE) -> dict:
    mlflow.set_tracking_uri(os.getenv("MLFLOW_TRACKING_URI", "sqlite:///mlflow.db"))
    mlflow.set_experiment(EXPERIMENT)
    X_tr, X_te, y_tr, y_te = split(data_file)
    data_hash = hashlib.sha256(Path(data_file).read_bytes()).hexdigest()[:12]
    results = []
    for name, clf in CANDIDATES.items():
        model = build_model()
        model.set_params(clf=clf)
        with mlflow.start_run(run_name=name) as run:
            model.fit(X_tr, y_tr)
            metrics = evaluate(model, X_te, y_te)
            mlflow.log_params(
                {
                    "candidate": name,
                    **{
                        f"clf__{k}": v
                        for k, v in clf.get_params().items()
                        if isinstance(v, (int, float, str)) and v is not None
                    },
                }
            )
            mlflow.log_metrics(metrics)
            mlflow.set_tags(
                {"data_file": data_file, "data_sha256": data_hash, "git_sha": os.getenv("GITHUB_SHA", "local")[:7]}
            )
            info = mlflow.sklearn.log_model(
                model,
                name="model",
                signature=infer_signature(X_te, model.predict_proba(X_te)),
                input_example=X_te.head(2),
                skops_trusted_types=TRUSTED_TYPES,
            )
            results.append(
                {
                    "candidate": name,
                    "run_id": run.info.run_id,
                    "model_uri": info.model_uri,
                    **{k: round(v, 4) for k, v in metrics.items()},
                }
            )
            print(
                f"{name:20s} auc={metrics['auc']:.3f} f1_new={metrics['f1_new_customers']:.3f} "
                f"p95={metrics['p95_latency_ms']:.1f}ms size={metrics['model_size_kb']:.0f}KB"
            )

    within = [r for r in results if r["p95_latency_ms"] <= LATENCY_BUDGET_MS] or results
    challenger = max(within, key=lambda r: (r["f1_new_customers"], r["auc"]))
    REPORTS.mkdir(exist_ok=True)
    (REPORTS / "challenger.json").write_text(json.dumps(challenger, indent=2))
    lines = [
        "| Candidate | AUC | F1 | F1 new customers | F1 month-to-month | p95 latency (ms) | Size (KB) |",
        "|---|---|---|---|---|---|---|",
    ]
    lines += [
        f"| {r['candidate']} | {r['auc']} | {r['f1']} | {r['f1_new_customers']} | {r['f1_month_to_month']} | "
        f"{r['p95_latency_ms']} | {r['model_size_kb']:.0f} |"
        for r in results
    ]
    (REPORTS / "candidates.md").write_text("\n".join(lines) + f"\n\nChallenger: **{challenger['candidate']}**\n")
    print(f"challenger: {challenger['candidate']} (run {challenger['run_id']})")
    return challenger


if __name__ == "__main__":
    main()
