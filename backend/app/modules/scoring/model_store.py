"""Loads the trained lead-scoring bundle once per process.

The bundle is a joblib pickle produced by ml/train_lead_scoring.py and committed to this repo.
Pickles can run code when loaded, so only ever load a file this project built; never a path that
comes from a request or an upload.
"""

import logging
from dataclasses import dataclass
from functools import lru_cache
from pathlib import Path
from typing import Any

import joblib
import numpy as np
import sklearn

from app.modules.scoring.features import FEATURE_NAMES

logger = logging.getLogger(__name__)
MODEL_PATH = Path(__file__).parent / "model" / "lead_scoring.joblib"


@dataclass(frozen=True)
class ScoringModel:
    model: Any
    reference: np.ndarray
    card: dict[str, Any]

    @property
    def version(self) -> str:
        return str(self.card["version"])

    @property
    def bands(self) -> dict[str, float]:
        return {k: float(v) for k, v in self.card["bands"].items()}

    def predict(self, rows: np.ndarray) -> np.ndarray:
        return self.model.predict_proba(rows)[:, 1]  # type: ignore[no-any-return]


@lru_cache(maxsize=1)
def load_model(path: Path = MODEL_PATH) -> ScoringModel | None:
    """The model, or None when no trained model is present (scoring is then switched off)."""
    if not path.exists():
        logger.warning("lead scoring model not found at %s; scoring disabled", path)
        return None
    bundle = joblib.load(path)
    if list(bundle["features"]) != list(FEATURE_NAMES):
        raise RuntimeError("Lead scoring model features do not match the code; retrain it")
    card = bundle["card"]
    if card.get("sklearn_version") != sklearn.__version__:
        logger.warning(
            "lead scoring model was trained with scikit-learn %s, running %s; retrain to be safe",
            card.get("sklearn_version"),
            sklearn.__version__,
        )
    return ScoringModel(bundle["model"], np.asarray(bundle["reference"], dtype=float), card)
