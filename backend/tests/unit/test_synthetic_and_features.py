from decimal import Decimal
from types import SimpleNamespace

import numpy as np

from app.modules.leads.models import LeadSource
from app.modules.scoring.features import FEATURE_NAMES, extract, is_free_email, seniority
from app.modules.scoring.model_store import load_model
from app.shared.enums import Priority
from app.synthetic.leads import generate_leads


def test_generator_is_deterministic() -> None:
    a = generate_leads(50, seed=1)
    b = generate_leads(50, seed=1)
    assert [(x.email, x.converted) for x in a] == [(x.email, x.converted) for x in b]
    assert [x.email for x in generate_leads(50, seed=2)] != [x.email for x in a]


def test_generator_uses_reserved_domains_only() -> None:
    for lead in generate_leads(300, seed=5):
        if lead.email and "example.com" not in lead.email:
            assert lead.email.rsplit("@", 1)[1] in {
                "gmail.com",
                "yahoo.com",
                "outlook.com",
                "hotmail.com",
            }


def test_seniority_parsing() -> None:
    assert seniority(None) == 0
    assert seniority("Sales Associate") == 1
    assert seniority("IT Manager") == 2
    assert seniority("VP Sales") == 3
    assert seniority("Head of Growth") == 3
    assert seniority("Co-Founder & CEO") == 4


def test_free_email() -> None:
    assert is_free_email("someone@Gmail.com")
    assert not is_free_email("someone@acme.example.com")
    assert not is_free_email(None)


def test_extract_matches_feature_names() -> None:
    lead = SimpleNamespace(
        email="a@gmail.com",
        phone=None,
        company_name="Acme",
        job_title="CTO",
        source=LeadSource.REFERRAL,
        priority=Priority.HIGH,
        estimated_value=Decimal("9999"),
    )
    row = dict(zip(FEATURE_NAMES, extract(lead, activity_count=50), strict=True))
    assert row["source_referral"] == 1.0
    assert sum(v for k, v in row.items() if k.startswith("source_")) == 1.0
    assert row["seniority"] == 4.0
    assert row["free_email"] == 1.0
    assert row["activity_count"] == 10.0  # capped
    assert row["value_missing"] == 0.0


def test_shipped_model_learned_the_signal() -> None:
    """The committed demo model must beat chance clearly on fresh synthetic data."""
    from sklearn.metrics import roc_auc_score

    model = load_model()
    assert model is not None
    assert model.card["demo_model"] is True
    leads = generate_leads(3000, seed=999)  # a seed the model never trained on
    x = np.array([extract(lead, lead.activity_count) for lead in leads])
    y = [int(lead.converted) for lead in leads]
    assert roc_auc_score(y, model.predict(x)) > 0.70
