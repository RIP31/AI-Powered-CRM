from typing import Any

from fastapi import APIRouter
from pydantic import BaseModel

from app.core.deps import CurrentUser, SessionDep
from app.core.exceptions import NotFoundError
from app.core.permissions import Permission
from app.modules.audit import service as audit
from app.modules.scoring.model_store import load_model
from app.modules.scoring.service import rescore_organization
from app.shared.crud import require

router = APIRouter(prefix="/scoring", tags=["scoring"])


class ModelCard(BaseModel):
    name: str
    version: str
    demo_model: bool
    disclaimer: str
    algorithm: str
    trained_at: str
    training_rows: int
    features: list[str]
    bands: dict[str, float]
    comparison: dict[str, dict[str, float]]
    test_metrics: dict[str, float]


class RescoreResult(BaseModel):
    scored: int
    model_version: str


@router.get("/model", response_model=ModelCard)
async def model_card(_: CurrentUser) -> dict[str, Any]:
    """What the lead-scoring model is, how it was trained and how it scored on held-out data."""
    model = load_model()
    if model is None:
        raise NotFoundError("No lead scoring model is installed")
    return model.card


@router.post("/rescore", response_model=RescoreResult)
async def rescore(actor: CurrentUser, session: SessionDep) -> RescoreResult:
    """Re-score every open lead in the organization, e.g. after installing a new model."""
    require(actor, Permission.SCORING_MANAGE)
    model = load_model()
    if model is None:
        raise NotFoundError("No lead scoring model is installed")
    scored = await rescore_organization(session, actor.organization_id)
    audit.record(
        session,
        organization_id=actor.organization_id,
        actor_id=actor.id,
        action="leads.rescored",
        entity_type="organization",
        entity_id=actor.organization_id,
        after={"scored": scored, "model_version": model.version},
    )
    await session.commit()
    return RescoreResult(scored=scored, model_version=model.version)
