from httpx import AsyncClient
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.modules.audit.models import AuditLog
from app.modules.leads.models import Lead
from tests.conftest import Org, auth_headers

H = auth_headers
URL = "/api/v1/imports/leads"


def csv_file(text: str) -> dict[str, tuple[str, bytes, str]]:
    return {"file": ("leads.csv", text.encode(), "text/csv")}


async def _leads(session: AsyncSession) -> int:
    return await session.scalar(select(func.count()).select_from(Lead)) or 0


async def test_dry_run_then_import(client: AsyncClient, acme: Org, session: AsyncSession) -> None:
    await client.post(
        "/api/v1/leads",
        json={"first_name": "Old", "last_name": "Lead", "email": "dupe@x.example.com"},
        headers=H(acme.manager),
    )
    body = (
        "first_name,last_name,email,owner_email,source\n"
        f"Ana,Costa,ana@x.example.com,{acme.rep_a.email},referral\n"
        "Ben,Lee,DUPE@x.example.com,,\n"  # already a lead
        "Cy,Ng,cy@x.example.com,,\n"
        "Cy,Again,cy@x.example.com,,\n"  # repeated in the file
        f"Dee,Ray,dee@x.example.com,{acme.outsider.email},\n"  # outside the manager's team
        "Eve,Bad,eve@x.example.com,nobody@x.example.com,\n"
        ",NoFirst,,,\n"
    )
    before = await _leads(session)
    preview = await client.post(URL, files=csv_file(body), headers=H(acme.manager))
    assert preview.status_code == 200, preview.text
    report = preview.json()
    assert report["dry_run"] is True and report["created"] == 0
    assert (report["total_rows"], report["valid_rows"], report["skipped"]) == (7, 2, 5)
    assert [(e["row"], e["field"]) for e in report["errors"]] == [
        (3, "email"),
        (5, "email"),
        (6, "owner_email"),
        (7, "owner_email"),
        (8, "first_name"),
    ]
    assert [p["first_name"] for p in report["preview"]] == ["Ana", "Cy"]
    assert await _leads(session) == before

    done = (
        await client.post(
            URL, params={"dry_run": "false"}, files=csv_file(body), headers=H(acme.manager)
        )
    ).json()
    assert done["created"] == 2 and len(done["lead_ids"]) == 2
    assert await _leads(session) == before + 2
    ana = await session.get(Lead, done["lead_ids"][0])
    assert ana is not None and ana.owner_id == acme.rep_a.id and ana.score is not None
    logged = await session.scalar(select(AuditLog).where(AuditLog.action == "leads.imported"))
    assert logged is not None and logged.after == {"file": "leads.csv", "created": 2, "skipped": 5}


async def test_reps_cannot_import(client: AsyncClient, acme: Org) -> None:
    r = await client.post(URL, files=csv_file("first_name,last_name\nA,B\n"), headers=H(acme.rep_a))
    assert r.status_code == 403


async def test_bad_files(client: AsyncClient, acme: Org) -> None:
    empty = await client.post(URL, files=csv_file(""), headers=H(acme.admin))
    assert empty.status_code == 400
    missing = await client.post(URL, files=csv_file("email\na@b.co\n"), headers=H(acme.admin))
    assert missing.status_code == 400 and "first_name" in missing.json()["detail"]
    huge = await client.post(
        URL, files=csv_file("x" * (2 * 1024 * 1024 + 10)), headers=H(acme.admin)
    )
    assert huge.status_code == 413


async def test_template(client: AsyncClient, acme: Org) -> None:
    r = await client.get(f"{URL}/template", headers=H(acme.rep_a))
    assert r.status_code == 200 and r.headers["content-type"].startswith("text/csv")
    assert r.text.startswith("first_name,last_name,email")
