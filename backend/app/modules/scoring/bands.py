from app.modules.scoring.model_store import load_model

DEFAULT_BANDS = {"hot": 0.5, "warm": 0.25}


def band_for(score: int | None) -> str | None:
    """hot / warm / cold, using the thresholds saved with the model."""
    if score is None:
        return None
    model = load_model()
    bands = model.bands if model else DEFAULT_BANDS
    if score >= bands["hot"] * 100:
        return "hot"
    if score >= bands["warm"] * 100:
        return "warm"
    return "cold"
