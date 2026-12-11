"""Synthetic leads with outcomes drawn from a hidden, documented rule.

Every lead gets a "true" conversion probability from the rule below plus noise, then an outcome
is sampled from it. The scoring model never sees this rule; it has to learn it from the data, and
its test metrics show how much of the signal it recovered. Nothing here is real customer data,
which is why the model trained on it is labelled "demo model" everywhere it appears.
"""

import math
import random
from dataclasses import dataclass, field
from datetime import UTC, datetime, timedelta
from decimal import Decimal

from app.modules.leads.models import LeadSource
from app.shared.enums import Priority

FIRST_NAMES = [
    "Aarav",
    "Aisha",
    "Alex",
    "Amelia",
    "Ana",
    "Ben",
    "Carlos",
    "Chen",
    "Chloe",
    "Daniel",
    "Diego",
    "Elena",
    "Emma",
    "Ethan",
    "Fatima",
    "Grace",
    "Hana",
    "Ibrahim",
    "Isla",
    "Jack",
    "James",
    "Jin",
    "Kavya",
    "Leo",
    "Liam",
    "Lucia",
    "Maya",
    "Mei",
    "Mohammed",
    "Noah",
    "Nora",
    "Olivia",
    "Omar",
    "Priya",
    "Rahul",
    "Riya",
    "Sara",
    "Sofia",
    "Tariq",
    "Tom",
    "Uma",
    "Victor",
    "Wei",
    "Yara",
    "Zoe",
]
LAST_NAMES = [
    "Ahmed",
    "Brown",
    "Chen",
    "Costa",
    "Das",
    "Evans",
    "Fischer",
    "Garcia",
    "Gupta",
    "Hughes",
    "Ito",
    "Jensen",
    "Khan",
    "Kim",
    "Kowalski",
    "Lee",
    "Lopez",
    "Martin",
    "Mehta",
    "Meyer",
    "Nguyen",
    "Novak",
    "Okafor",
    "Patel",
    "Perez",
    "Rossi",
    "Sato",
    "Schmidt",
    "Shah",
    "Silva",
    "Singh",
    "Smith",
    "Suzuki",
    "Tan",
    "Taylor",
    "Walker",
    "Wang",
    "Wilson",
    "Young",
    "Zhang",
]
COMPANY_WORDS = [
    "Apex",
    "Blue",
    "Bright",
    "Cedar",
    "Cloud",
    "Core",
    "Delta",
    "Echo",
    "Ember",
    "Fusion",
    "Granite",
    "Harbor",
    "Helix",
    "Iron",
    "Juniper",
    "Kite",
    "Lumen",
    "Maple",
    "Nexus",
    "Nimbus",
    "Northwind",
    "Orbit",
    "Pine",
    "Pioneer",
    "Prism",
    "Quantum",
    "River",
    "Summit",
    "Terra",
    "Vertex",
    "Willow",
    "Zenith",
]
COMPANY_SUFFIXES = (
    "Labs",
    "Systems",
    "Logistics",
    "Health",
    "Foods",
    "Analytics",
    "Robotics",
    "Energy",
    "Retail",
    "Studio",
    "Partners",
    "Software",
)
INDUSTRIES = (
    "Software",
    "Healthcare",
    "Logistics",
    "Retail",
    "Manufacturing",
    "Finance",
    "Energy",
    "Education",
    "Media",
)
CITIES = (
    ("Bengaluru", "India"),
    ("Mumbai", "India"),
    ("London", "United Kingdom"),
    ("Berlin", "Germany"),
    ("Austin", "United States"),
    ("Toronto", "Canada"),
    ("Singapore", "Singapore"),
    ("Sydney", "Australia"),
    ("Dubai", "UAE"),
)

# Job titles by seniority level (0 = unknown). The scoring features parse titles the same way.
TITLES = {
    1: ("Sales Associate", "Analyst", "Engineer", "Coordinator", "Specialist"),
    2: ("Operations Manager", "Team Lead", "Product Manager", "IT Manager"),
    3: ("Director of Operations", "VP Sales", "Head of IT", "Director of Engineering"),
    4: ("CEO", "CTO", "Founder", "COO", "Chief Revenue Officer"),
}
FREE_DOMAINS = ("gmail.com", "yahoo.com", "outlook.com", "hotmail.com")

# --- The hidden rule ---------------------------------------------------------------------------
BASE_LOGIT = -2.6
SOURCE_EFFECT = {
    LeadSource.REFERRAL: 1.3,
    LeadSource.PARTNER: 0.9,
    LeadSource.EVENT: 0.5,
    LeadSource.WEBSITE: 0.2,
    LeadSource.EMAIL_CAMPAIGN: -0.3,
    LeadSource.SOCIAL: -0.4,
    LeadSource.OTHER: -0.5,
    LeadSource.COLD_CALL: -0.9,
}
SOURCE_WEIGHTS = {
    LeadSource.WEBSITE: 30,
    LeadSource.EMAIL_CAMPAIGN: 15,
    LeadSource.REFERRAL: 12,
    LeadSource.EVENT: 10,
    LeadSource.SOCIAL: 10,
    LeadSource.COLD_CALL: 10,
    LeadSource.PARTNER: 6,
    LeadSource.OTHER: 7,
}
PRIORITY_EFFECT = {Priority.LOW: -0.3, Priority.MEDIUM: 0.0, Priority.HIGH: 0.35}
SENIORITY_EFFECT = 0.35  # per level above "unknown"
PHONE_EFFECT = 0.5
COMPANY_EFFECT = 0.4
FREE_EMAIL_EFFECT = -0.7
ACTIVITY_EFFECT = 0.22  # per logged activity, saturating at 8
VALUE_EFFECT = 0.25  # per order of magnitude of estimated value above $1k
NOISE_SD = 0.8


@dataclass
class SyntheticLead:
    first_name: str
    last_name: str
    email: str | None
    phone: str | None
    company_name: str | None
    job_title: str | None
    source: LeadSource
    priority: Priority
    estimated_value: Decimal | None
    activity_count: int
    created_at: datetime
    true_probability: float
    converted: bool
    industry: str = field(default="Software")
    city: tuple[str, str] = field(default=("Bengaluru", "India"))


def _sigmoid(x: float) -> float:
    return 1.0 / (1.0 + math.exp(-x))


def company_name(rng: random.Random) -> str:
    return f"{rng.choice(COMPANY_WORDS)} {rng.choice(COMPANY_SUFFIXES)}"


def make_lead(rng: random.Random, now: datetime | None = None) -> SyntheticLead:
    now = now or datetime.now(UTC)
    first, last = rng.choice(FIRST_NAMES), rng.choice(LAST_NAMES)
    has_company = rng.random() < 0.8
    company = company_name(rng) if has_company else None
    seniority = rng.choices((0, 1, 2, 3, 4), weights=(15, 35, 25, 15, 10))[0]
    title = rng.choice(TITLES[seniority]) if seniority else None
    free_email = (not has_company) or rng.random() < 0.2
    has_email = rng.random() < 0.92
    if has_email and free_email:
        email: str | None = f"{first}.{last}{rng.randint(1, 999)}@{rng.choice(FREE_DOMAINS)}"
    elif has_email and company:
        email = f"{first}.{last}@{company.split()[0]}{company.split()[1][:3]}.example.com"
    else:
        email = None
    email = email.lower() if email else None
    phone = (
        f"+1-555-{rng.randint(100, 999)}-{rng.randint(1000, 9999)}" if rng.random() < 0.6 else None
    )
    source = rng.choices(list(SOURCE_WEIGHTS), weights=list(SOURCE_WEIGHTS.values()))[0]
    priority = rng.choices(list(PRIORITY_EFFECT), weights=(25, 55, 20))[0]
    value = (
        Decimal(round(10 ** rng.uniform(3, 5.7), -2)).quantize(Decimal("0.01"))
        if rng.random() < 0.75
        else None
    )
    activities = min(int(rng.expovariate(1 / 2.5)), 25)

    logit = (
        BASE_LOGIT
        + SOURCE_EFFECT[source]
        + PRIORITY_EFFECT[priority]
        + SENIORITY_EFFECT * seniority
        + (PHONE_EFFECT if phone else 0.0)
        + (COMPANY_EFFECT if company else 0.0)
        + (FREE_EMAIL_EFFECT if email and free_email else 0.0)
        + ACTIVITY_EFFECT * min(activities, 8)
        + (VALUE_EFFECT * (math.log10(float(value)) - 3) if value else 0.0)
        + rng.gauss(0, NOISE_SD)
    )
    p = _sigmoid(logit)
    return SyntheticLead(
        first_name=first,
        last_name=last,
        email=email,
        phone=phone,
        company_name=company,
        job_title=title,
        source=source,
        priority=priority,
        estimated_value=value,
        activity_count=activities,
        created_at=now - timedelta(days=rng.uniform(0, 365)),
        true_probability=p,
        converted=rng.random() < p,
        industry=rng.choice(INDUSTRIES),
        city=rng.choice(CITIES),
    )


def generate_leads(n: int, seed: int = 42) -> list[SyntheticLead]:
    """n leads, identical for the same seed (training and the seed command both rely on it)."""
    rng = random.Random(seed)
    now = datetime(2026, 1, 1, tzinfo=UTC)
    return [make_lead(rng, now) for _ in range(n)]
