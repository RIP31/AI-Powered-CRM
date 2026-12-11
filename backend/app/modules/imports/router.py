import uuid
from decimal import Decimal

from fastapi import APIRouter, UploadFile
from fastapi.responses import Response
from pydantic import BaseModel

from app.core.deps import CurrentUser, SessionDep
from app.core.exceptions import AppError, PayloadTooLargeError
from app.modules.imports import csv_leads
from app.modules.imports.service import import_leads
from app.modules.leads.models import LeadSource

router = APIRouter(prefix="/imports", tags=["imports"])

MAX_BYTES = 2 * 1024 * 1024


class ImportRowError(BaseModel):
    row: int
    field: str | None
    message: str


class ImportPreviewRow(BaseModel):
    first_name: str
    last_name: str
    email: str | None
    company_name: str | None
    source: LeadSource
    estimated_value: Decimal | None


class ImportReportOut(BaseModel):
    dry_run: bool
    total_rows: int
    valid_rows: int
    created: int
    skipped: int
    errors: list[ImportRowError]
    ignored_columns: list[str]
    preview: list[ImportPreviewRow]
    lead_ids: list[uuid.UUID]


@router.post("/leads", response_model=ImportReportOut)
async def import_leads_csv(
    file: UploadFile, actor: CurrentUser, session: SessionDep, dry_run: bool = True
) -> ImportReportOut:
    """Import leads from a CSV file (max 2 MB, 5,000 rows).

    Defaults to a dry run that validates and reports without saving; send dry_run=false to
    import. Valid rows are created, invalid and duplicate rows are skipped and listed.
    """
    raw = await file.read(MAX_BYTES + 1)
    if len(raw) > MAX_BYTES:
        raise PayloadTooLargeError("The file is larger than 2 MB")
    if not raw.strip():
        raise AppError("The file is empty")
    parsed = csv_leads.parse(csv_leads.decode(raw))
    report = await import_leads(
        session, actor, parsed, dry_run=dry_run, filename=(file.filename or "upload.csv")[:200]
    )
    return ImportReportOut.model_validate(report, from_attributes=True)


@router.get("/leads/template", response_class=Response)
async def leads_template(_: CurrentUser) -> Response:
    """A CSV with the expected columns and one example row."""
    return Response(
        csv_leads.template(),
        media_type="text/csv",
        headers={"Content-Disposition": 'attachment; filename="leads-template.csv"'},
    )
