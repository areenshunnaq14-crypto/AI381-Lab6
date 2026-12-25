"""Lab 5: an Evidently drift report on deliberately shifted requests.

    python drift/drift_report.py            ->  reports/drift_report.html

Reference = the training data. Current = 500 requests where customers are newer and pay more
(the kind of shift a pricing change or a marketing campaign causes).
"""

from pathlib import Path

import numpy as np
import pandas as pd
from evidently import Report
from evidently.presets import DataDriftPreset

FEATURES = ["tenure_months", "monthly_charges", "contract", "internet_service", "support_calls"]


def shifted_requests(ref: pd.DataFrame, n: int = 500, seed: int = 7) -> pd.DataFrame:
    rng = np.random.default_rng(seed)
    cur = ref.sample(n, replace=True, random_state=seed).reset_index(drop=True)
    cur["tenure_months"] = (cur["tenure_months"] * 0.4).round().astype(int)  # newer customers
    cur["monthly_charges"] = (cur["monthly_charges"] * 1.25 + rng.normal(0, 5, n)).round(2)  # higher prices
    cur.loc[rng.random(n) < 0.3, "contract"] = "month-to-month"  # fewer long contracts
    return cur


def main() -> Path:
    ref = pd.read_csv("data/churn_v1.csv")[FEATURES]
    cur = shifted_requests(ref)
    snapshot = Report([DataDriftPreset()]).run(reference_data=ref, current_data=cur)
    out = Path("reports")
    out.mkdir(exist_ok=True)
    snapshot.save_html(str(out / "drift_report.html"))
    drifted = [m for m in snapshot.dict()["metrics"] if "ValueDrift" in m.get("metric_name", "")]
    for m in drifted:
        print(m["metric_name"], m["value"])
    print(f"saved {out / 'drift_report.html'}")
    return out / "drift_report.html"


if __name__ == "__main__":
    main()
