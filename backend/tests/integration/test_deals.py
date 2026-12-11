from httpx import AsyncClient

from tests.conftest import Org, auth_headers

H = auth_headers


async def _pipeline(client: AsyncClient, user) -> dict:  # type: ignore[no-untyped-def, type-arg]
    pipelines = (await client.get("/api/v1/pipelines", headers=H(user))).json()
    return next(p for p in pipelines if p["is_default"])


def _stage(pipeline: dict, name: str) -> str:  # type: ignore[type-arg]
    return next(s["id"] for s in pipeline["stages"] if s["name"] == name)


async def _deal(client: AsyncClient, user, **body):  # type: ignore[no-untyped-def]
    response = await client.post(
        "/api/v1/deals", json={"name": "Big deal", **body}, headers=H(user)
    )
    assert response.status_code == 201, response.text
    return response.json()


async def test_new_organization_gets_default_pipeline(client: AsyncClient) -> None:
    registered = await client.post(
        "/api/v1/auth/register",
        json={
            "organization_name": "Fresh",
            "full_name": "F",
            "email": "f@example.com",
            "password": "a-very-long-password",
        },
    )
    headers = {"Authorization": f"Bearer {registered.json()['access_token']}"}
    pipelines = (await client.get("/api/v1/pipelines", headers=headers)).json()
    assert len(pipelines) == 1 and pipelines[0]["is_default"]
    assert [s["name"] for s in pipelines[0]["stages"]] == [
        "Prospecting",
        "Qualification",
        "Proposal",
        "Negotiation",
        "Closed Won",
        "Closed Lost",
    ]


async def test_deal_lifecycle_records_history(client: AsyncClient, acme: Org) -> None:
    pipeline = await _pipeline(client, acme.rep_a)
    deal = await _deal(client, acme.rep_a, amount="1000.00")
    assert deal["stage_id"] == _stage(pipeline, "Prospecting")
    assert deal["status"] == "open"

    url = f"/api/v1/deals/{deal['id']}/move-stage"
    proposal = await client.post(
        url, json={"stage_id": _stage(pipeline, "Proposal")}, headers=H(acme.rep_a)
    )
    assert proposal.json()["status"] == "open"

    won = await client.post(
        url, json={"stage_id": _stage(pipeline, "Closed Won")}, headers=H(acme.rep_a)
    )
    assert won.json()["status"] == "won" and won.json()["closed_at"] is not None

    reopened = await client.post(
        url, json={"stage_id": _stage(pipeline, "Negotiation")}, headers=H(acme.rep_a)
    )
    assert reopened.json()["status"] == "open" and reopened.json()["closed_at"] is None

    no_reason = await client.post(
        url, json={"stage_id": _stage(pipeline, "Closed Lost")}, headers=H(acme.rep_a)
    )
    assert no_reason.status_code == 409
    lost = await client.post(
        url,
        json={"stage_id": _stage(pipeline, "Closed Lost"), "lost_reason": "Went with a competitor"},
        headers=H(acme.rep_a),
    )
    assert lost.json()["status"] == "lost"
    assert lost.json()["lost_reason"] == "Went with a competitor"

    history = (
        await client.get(f"/api/v1/deals/{deal['id']}/stage-history", headers=H(acme.rep_a))
    ).json()
    names = {s["id"]: s["name"] for s in pipeline["stages"]}
    assert [names[h["to_stage_id"]] for h in history] == [
        "Prospecting",
        "Proposal",
        "Closed Won",
        "Negotiation",
        "Closed Lost",
    ]
    assert history[0]["from_stage_id"] is None


async def test_stage_must_belong_to_deals_pipeline(client: AsyncClient, acme: Org) -> None:
    other = await client.post(
        "/api/v1/pipelines",
        json={
            "name": "Renewals",
            "stages": [
                {"name": "Due", "win_probability": "0.5"},
                {"name": "Renewed", "win_probability": "1", "is_won": True},
                {"name": "Churned", "win_probability": "0", "is_lost": True},
            ],
        },
        headers=H(acme.admin),
    )
    assert other.status_code == 201
    deal = await _deal(client, acme.rep_a)
    response = await client.post(
        f"/api/v1/deals/{deal['id']}/move-stage",
        json={"stage_id": other.json()["stages"][0]["id"]},
        headers=H(acme.rep_a),
    )
    assert response.status_code == 404


async def test_board_totals_and_scoping(client: AsyncClient, acme: Org) -> None:
    pipeline = await _pipeline(client, acme.rep_a)
    proposal = _stage(pipeline, "Proposal")
    await _deal(client, acme.rep_a, amount="1000.00", stage_id=proposal)
    await _deal(client, acme.rep_a, amount="500.00", stage_id=proposal)
    await _deal(client, acme.outsider, amount="9999.00", stage_id=proposal)

    board = (
        await client.get(f"/api/v1/pipelines/{pipeline['id']}/board", headers=H(acme.rep_a))
    ).json()
    column = next(c for c in board["columns"] if c["stage"]["name"] == "Proposal")
    assert column["deal_count"] == 2
    assert column["total_amount"] == "1500.00"
    assert column["weighted_amount"] == "750.00"  # 1500 x 0.50

    admin_board = (
        await client.get(f"/api/v1/pipelines/{pipeline['id']}/board", headers=H(acme.admin))
    ).json()
    admin_column = next(c for c in admin_board["columns"] if c["stage"]["name"] == "Proposal")
    assert admin_column["total_amount"] == "11499.00"


async def test_pipeline_creation_rules(client: AsyncClient, acme: Org) -> None:
    body = {
        "name": "P",
        "stages": [
            {"name": "A", "win_probability": "0.5"},
            {"name": "B", "win_probability": "1", "is_won": True},
        ],
    }
    missing_lost = await client.post("/api/v1/pipelines", json=body, headers=H(acme.admin))
    assert missing_lost.status_code == 422
    body["stages"].append({"name": "C", "win_probability": "0", "is_lost": True})
    assert (
        await client.post("/api/v1/pipelines", json=body, headers=H(acme.manager))
    ).status_code == 403
    assert (
        await client.post("/api/v1/pipelines", json=body, headers=H(acme.admin))
    ).status_code == 201
    assert (
        await client.post("/api/v1/pipelines", json=body, headers=H(acme.admin))
    ).status_code == 409


async def test_deal_validation(client: AsyncClient, acme: Org) -> None:
    negative = await client.post(
        "/api/v1/deals", json={"name": "X", "amount": "-1"}, headers=H(acme.rep_a)
    )
    assert negative.status_code == 422
    theirs = (
        await client.post("/api/v1/accounts", json={"name": "T"}, headers=H(acme.rep_b))
    ).json()
    hidden = await client.post(
        "/api/v1/deals", json={"name": "X", "account_id": theirs["id"]}, headers=H(acme.rep_a)
    )
    assert hidden.status_code == 404
