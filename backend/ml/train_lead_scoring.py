"""Train and compare lead-scoring models on synthetic data, then save the best one.

    uv run python -m ml.train_lead_scoring            # from backend/

Writes app/modules/scoring/model/lead_scoring.joblib (the model bundle the API loads) and
model_card.json (what it is, how it was trained, how well it did). Deterministic for a seed.

This is a DEMO MODEL: the data is synthetic (app/synthetic/leads.py), so the metrics show the
pipeline works end to end, not how it would perform on a real sales team's leads.
"""

import argparse
import json
import platform
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

import joblib
import numpy as np
import sklearn
from sklearn.base import ClassifierMixin, clone
from sklearn.calibration import CalibratedClassifierCV
from sklearn.ensemble import HistGradientBoostingClassifier, RandomForestClassifier
from sklearn.linear_model import LogisticRegression
from sklearn.metrics import average_precision_score, brier_score_loss, log_loss, roc_auc_score
from sklearn.model_selection import StratifiedKFold, cross_val_score, train_test_split
from sklearn.pipeline import make_pipeline
from sklearn.preprocessing import StandardScaler

from app.modules.scoring.features import FEATURE_NAMES, extract
from app.synthetic.leads import generate_leads

MODEL_DIR = Path(__file__).resolve().parents[1] / "app" / "modules" / "scoring" / "model"
BANDS = {"hot": 0.5, "warm": 0.25}  # probability thresholds; below warm is cold


def candidates(seed: int) -> dict[str, ClassifierMixin]:
    return {
        "logistic_regression": make_pipeline(StandardScaler(), LogisticRegression(max_iter=1000)),
        "random_forest": RandomForestClassifier(
            n_estimators=200, max_depth=8, min_samples_leaf=20, n_jobs=-1, random_state=seed
        ),
        "gradient_boosting": HistGradientBoostingClassifier(
            max_iter=200, learning_rate=0.05, max_leaf_nodes=15, random_state=seed
        ),
    }


def reference_row(x: np.ndarray) -> list[float]:
    """A 'typical lead' used to explain scores: each feature at its median (one-hots at mode)."""
    ref = np.median(x, axis=0)
    source_cols = [i for i, n in enumerate(FEATURE_NAMES) if n.startswith("source_")]
    ref[source_cols] = 0.0
    ref[source_cols[int(np.argmax(x[:, source_cols].sum(axis=0)))]] = 1.0
    return [float(v) for v in ref]


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--rows", type=int, default=20_000)
    parser.add_argument("--seed", type=int, default=7)
    parser.add_argument("--out", type=Path, default=MODEL_DIR)
    args = parser.parse_args()

    leads = generate_leads(args.rows, seed=args.seed)
    x = np.array([extract(lead, lead.activity_count) for lead in leads])
    y = np.array([int(lead.converted) for lead in leads])
    oracle = np.array([lead.true_probability for lead in leads])
    x_train, x_test, y_train, y_test, _, oracle_test = train_test_split(
        x, y, oracle, test_size=0.2, stratify=y, random_state=args.seed
    )

    folds = StratifiedKFold(n_splits=5, shuffle=True, random_state=args.seed)
    comparison: dict[str, dict[str, float]] = {}
    for name, model in candidates(args.seed).items():
        cv = cross_val_score(clone(model), x_train, y_train, cv=folds, scoring="roc_auc")
        comparison[name] = {"cv_roc_auc_mean": float(cv.mean()), "cv_roc_auc_std": float(cv.std())}
        print(f"{name:22s} CV ROC AUC {cv.mean():.4f} ± {cv.std():.4f}")

    best_name = max(comparison, key=lambda n: comparison[n]["cv_roc_auc_mean"])
    # Calibrate so a score of 70 means roughly a 70% chance, whichever model wins.
    final = CalibratedClassifierCV(candidates(args.seed)[best_name], method="sigmoid", cv=5)
    final.fit(x_train, y_train)
    p_test = final.predict_proba(x_test)[:, 1]
    test_metrics = {
        "roc_auc": float(roc_auc_score(y_test, p_test)),
        "pr_auc": float(average_precision_score(y_test, p_test)),
        "brier": float(brier_score_loss(y_test, p_test)),
        "log_loss": float(log_loss(y_test, p_test)),
        "oracle_roc_auc": float(roc_auc_score(y_test, oracle_test)),
        "base_rate": float(y_test.mean()),
    }
    print(f"winner: {best_name}; test {json.dumps(test_metrics, indent=None)}")

    version = f"demo-{datetime.now(UTC):%Y%m%d}-{best_name}"
    card: dict[str, Any] = {
        "name": "Lead scoring",
        "version": version,
        "demo_model": True,
        "disclaimer": (
            "Demo model trained on synthetic leads. Scores show how the feature works; they are "
            "not predictions about your real customers."
        ),
        "algorithm": best_name,
        "calibration": "sigmoid (Platt), 5-fold",
        "trained_at": datetime.now(UTC).isoformat(timespec="seconds"),
        "training_rows": int(len(y_train)),
        "test_rows": int(len(y_test)),
        "seed": args.seed,
        "features": list(FEATURE_NAMES),
        "label": "lead converted (vs not)",
        "bands": BANDS,
        "comparison": comparison,
        "test_metrics": test_metrics,
        "sklearn_version": sklearn.__version__,
        "python_version": platform.python_version(),
    }
    args.out.mkdir(parents=True, exist_ok=True)
    joblib.dump(
        {
            "model": final,
            "features": list(FEATURE_NAMES),
            "reference": reference_row(x_train),
            "card": card,
        },
        args.out / "lead_scoring.joblib",
        compress=3,
    )
    (args.out / "model_card.json").write_text(json.dumps(card, indent=2) + "\n")
    print(f"saved {args.out / 'lead_scoring.joblib'}")


if __name__ == "__main__":
    main()
