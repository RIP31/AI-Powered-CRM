from httpx import AsyncClient
from sqlalchemy import update
from sqlalchemy.ext.asyncio import AsyncSession

from app.modules.leads.models import Lead
from tests.conftest import Org, auth_headers

H = auth_headers
STRONG = {
    "first_name": "Ana",
    "last_name": "Costa",
    "email": "ana@globex.example.com",
    "phone": "+1-555-0101",
    "company_name": "Globex",
    "job_title": "CEO",
    "source": "referral",
    "priority": "high",
    "estimated_value": "90000",
}
WEAK = {
    "first_name": "Joe",
    "last_name": "Bloggs",
    "email": "joe123@gmail.com",
    "source": "cold_call",
    "priority": "low",
}


async def test_new_leads_are_scored_and_explained(client: AsyncClient, acme: Org) -> None:
    strong = (await client.post("/api/v1/leads", json=STRONG, headers=H(acme.rep_a))).json()
    weak = (await client.post("/api/v1/leads", json=WEAK, headers=H(acme.rep_a))).json()

    assert 0 <= weak["score"] < strong["score"] <= 100
    assert strong["score_band"] == "hot" and weak["score_band"] == "cold"
    assert strong["score_model_version"].startswith("demo-")
    factors = {f["key"]: f for f in strong["score_factors"]}
    assert factors["source"]["detail"] == "Referral" and factors["source"]["impact"] > 0
    assert any(f["impact"] < 0 for f in weak["score_factors"])


async def test_score_follows_edits_and_activities(client: AsyncClient, acme: Org) -> None:
    lead = (await client.post("/api/v1/leads", json=WEAK, headers=H(acme.rep_a))).json()
    edited = (
        await client.patch(
            f"/api/v1/leads/{lead['id']}", json={"source": "referral"}, headers=H(acme.rep_a)
        )
    ).json()
    assert edited["score"] > lead["score"]

    for i in range(3):
        r = await client.post(
            "/api/v1/activities",
            json={"type": "call", "subject": f"Call {i}", "lead_id": lead["id"]},
            headers=H(acme.rep_a),
        )
        assert r.status_code == 201, r.text
    after = (await client.get(f"/api/v1/leads/{lead['id']}", headers=H(acme.rep_a))).json()
    assert after["score"] > edited["score"]


async def test_sort_by_score_puts_unscored_last(
    client: AsyncClient, acme: Org, session: AsyncSession
) -> None:
    await client.post("/api/v1/leads", json=WEAK, headers=H(acme.rep_a))
    await client.post("/api/v1/leads", json=STRONG, headers=H(acme.rep_a))
    unscored = (
        await client.post(
            "/api/v1/leads", json={"first_name": "No", "last_name": "Score"}, headers=H(acme.rep_a)
        )
    ).json()
    await session.execute(update(Lead).where(Lead.id == unscored["id"]).values(score=None))
    for sort, expected in (
        ("-score", ["Costa", "Bloggs", "Score"]),
        ("score", ["Bloggs", "Costa", "Score"]),
    ):
        items = (
            await client.get("/api/v1/leads", params={"sort": sort}, headers=H(acme.rep_a))
        ).json()["items"]
        assert [i["last_name"] for i in items] == expected


async def test_model_card_and_rescore_permissions(client: AsyncClient, acme: Org) -> None:
    card = (await client.get("/api/v1/scoring/model", headers=H(acme.rep_a))).json()
    assert card["demo_model"] is True
    assert set(card["comparison"]) == {"logistic_regression", "random_forest", "gradient_boosting"}
    assert card["test_metrics"]["roc_auc"] > 0.7

    await client.post("/api/v1/leads", json=STRONG, headers=H(acme.rep_a))
    denied = await client.post("/api/v1/scoring/rescore", headers=H(acme.manager))
    assert denied.status_code == 403
    done = await client.post("/api/v1/scoring/rescore", headers=H(acme.admin))
    assert done.status_code == 200 and done.json()["scored"] == 1
