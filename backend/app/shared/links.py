"""Validation for records that hang off leads, contacts, accounts and deals."""

import uuid
from dataclasses import dataclass

from sqlalchemy.ext.asyncio import AsyncSession

from app.modules.accounts.models import Account
from app.modules.contacts.models import Contact
from app.modules.deals.models import Deal
from app.modules.leads.models import Lead
from app.modules.users.models import User
from app.shared.crud import get_optional_scoped


@dataclass(frozen=True)
class Links:
    lead_id: uuid.UUID | None = None
    contact_id: uuid.UUID | None = None
    account_id: uuid.UUID | None = None
    deal_id: uuid.UUID | None = None

    def any(self) -> bool:
        return any((self.lead_id, self.contact_id, self.account_id, self.deal_id))


async def validate_links(session: AsyncSession, actor: User, links: Links) -> None:
    """Each linked record must exist, be live, and be visible to the actor (else 404)."""
    await get_optional_scoped(session, Lead, actor, links.lead_id)
    await get_optional_scoped(session, Contact, actor, links.contact_id)
    await get_optional_scoped(session, Account, actor, links.account_id)
    await get_optional_scoped(session, Deal, actor, links.deal_id)
