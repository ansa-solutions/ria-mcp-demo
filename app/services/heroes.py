"""Locked specs for the five hero households.

These narratives are referenced verbatim in DEMO_SCRIPT.md. Tier, total AUM,
plan probability, open-case count, and the seeded discrepancy hooks are all
fixed. The generator consumes these specs and fans them out into canonical
entities (Household → Clients → Accounts → Holdings → DailyBalances).
"""

from __future__ import annotations

from dataclasses import dataclass, field


@dataclass(frozen=True)
class HeroClientSpec:
    local_suffix: str
    firstName: str
    lastName: str
    dob: str
    email: str
    phone: str
    ssn_last4: str
    role: str
    maritalStatus: str
    employmentStatus: str
    occupation: str | None = None


@dataclass(frozen=True)
class HeroAccountSpec:
    suffix: str
    accountType: str
    custodian: str
    custodialAccountNumber: str
    target_balance: float
    allocation: str  # Aggressive / Balanced / Conservative
    primary_owner_local: str
    secondary_owners_local: tuple[str, ...] = ()
    beneficiaries_local: tuple[str, ...] = ()
    feeSchedulePct: float = 0.0095
    status: str = "Active"
    openDate: str = "2018-01-01"


@dataclass(frozen=True)
class HeroPlanGoalSpec:
    name: str
    type: str
    targetAmount: float
    targetDate: str
    fundedPct: float


@dataclass(frozen=True)
class HeroCaseCommentSpec:
    author: str
    days_offset: int
    body: str


@dataclass(frozen=True)
class HeroCaseSpec:
    subject: str
    description: str
    status: str
    priority: str
    origin: str
    type: str
    reason: str
    primary_client_local: str
    createdOffsetDays: int
    isEscalated: bool = False
    closedOffsetDays: int | None = None
    comments: tuple[HeroCaseCommentSpec, ...] = ()


@dataclass(frozen=True)
class HeroPlanSpec:
    planName: str
    probability: float
    confidence_age: int
    goals: tuple[HeroPlanGoalSpec, ...]


@dataclass(frozen=True)
class HeroHouseholdSpec:
    id: str
    name: str
    tier: str
    primaryAdvisorId: str
    address_street: str
    address_city: str
    address_state: str
    address_zip: str
    phone: str
    email: str
    narrative: str
    notes: str
    lastContactDate: str
    createdDate: str
    clients: tuple[HeroClientSpec, ...]
    accounts: tuple[HeroAccountSpec, ...]
    base_plan: HeroPlanSpec
    primary_plan_client: str  # local_suffix of the plan owner
    whatif_plan: HeroPlanSpec | None = None
    cases: tuple[HeroCaseSpec, ...] = ()


SMITH = HeroHouseholdSpec(
    id="hh-smith",
    name="The Smith Family",
    tier="Platinum",
    primaryAdvisorId="adv-chen",
    address_street="1147 N Pennsylvania St",
    address_city="Carmel",
    address_state="IN",
    address_zip="46032",
    phone="317-555-0101",
    email="john.smith@example.com",
    narrative="John (58) retiring in 3 years; Jane (56). Open service case about a delayed wire.",
    notes="Wire delay reported 2025-10-12; ops engaged. Annual review June.",
    lastContactDate="2026-04-30",
    createdDate="2018-03-15",
    clients=(
        HeroClientSpec(
            local_suffix="john",
            firstName="John", lastName="Smith",
            dob="1968-03-14",
            email="john.smith@example.com", phone="317-555-0101",
            ssn_last4="1234", role="Primary",
            maritalStatus="Married", employmentStatus="Employed",
            occupation="VP Engineering",
        ),
        HeroClientSpec(
            local_suffix="jane",
            firstName="Jane", lastName="Smith",
            dob="1970-07-22",
            email="jane.smith@example.com", phone="317-555-0102",
            ssn_last4="5678", role="Spouse",
            maritalStatus="Married", employmentStatus="Employed",
            occupation="Hospital Administrator",
        ),
    ),
    accounts=(
        HeroAccountSpec(
            suffix="ira", accountType="IRA", custodian="Schwab",
            custodialAccountNumber="850-123456",
            target_balance=950_000.0,
            allocation="Balanced",
            primary_owner_local="john",
            beneficiaries_local=("jane",),
            openDate="2018-04-01",
        ),
        HeroAccountSpec(
            suffix="joint", accountType="Joint", custodian="Schwab",
            custodialAccountNumber="850-234567",
            target_balance=1_100_000.0,
            allocation="Balanced",
            primary_owner_local="john",
            secondary_owners_local=("jane",),
            openDate="2018-04-01",
        ),
        HeroAccountSpec(
            suffix="roth", accountType="Roth IRA", custodian="Schwab",
            custodialAccountNumber="850-345678",
            target_balance=350_000.0,
            allocation="Aggressive",
            primary_owner_local="jane",
            beneficiaries_local=("john",),
            openDate="2018-04-01",
        ),
    ),
    primary_plan_client="john",
    base_plan=HeroPlanSpec(
        planName="Base Facts",
        probability=0.87,
        confidence_age=92,
        goals=(
            HeroPlanGoalSpec(
                name="Retirement Income — John & Jane",
                type="Retirement",
                targetAmount=100_000.0,
                targetDate="2029-06-01",
                fundedPct=0.92,
            ),
            HeroPlanGoalSpec(
                name="Lake House",
                type="MajorPurchase",
                targetAmount=450_000.0,
                targetDate="2027-06-01",
                fundedPct=0.62,
            ),
        ),
    ),
    whatif_plan=HeroPlanSpec(
        planName="What-If: Retire at 60",
        probability=0.79,
        confidence_age=89,
        goals=(
            HeroPlanGoalSpec(
                name="Retirement Income — John & Jane (Retire @60)",
                type="Retirement",
                targetAmount=100_000.0,
                targetDate="2028-06-01",
                fundedPct=0.85,
            ),
        ),
    ),
    cases=(
        HeroCaseSpec(
            subject="Wire transfer didn't arrive",
            description="Client expected $50,000 wire from joint brokerage to bank on 2025-10-12. Has not appeared.",
            status="In Process", priority="High", origin="Phone",
            type="Service Request", reason="Operational",
            primary_client_local="john", createdOffsetDays=-27,
            isEscalated=True,
            comments=(
                HeroCaseCommentSpec("Sarah Chen", -27, "Logged inbound call. Escalating to custodian ops."),
                HeroCaseCommentSpec("Ops Team", -26, "Custodian confirmed sending bank; investigating receiving-bank routing delay."),
                HeroCaseCommentSpec("Sarah Chen", -25, "Spoke with John; set expectation for Friday."),
            ),
        ),
    ),
)


CHEN = HeroHouseholdSpec(
    id="hh-chen",
    name="The Chen Trust",
    tier="Platinum",
    primaryAdvisorId="adv-wright",
    address_street="245 Park Avenue South",
    address_city="New York",
    address_state="NY",
    address_zip="10003",
    phone="212-555-0140",
    email="trustee@chenfamily.example.com",
    narrative="Family trust, $5.1M AUM, three grandchildren beneficiaries. Recently rebalanced.",
    notes="Quarterly trust accounting Q1 done; education funding ladder live.",
    lastContactDate="2026-04-25",
    createdDate="2017-09-10",
    clients=(
        HeroClientSpec(
            local_suffix="robert",
            firstName="Robert", lastName="Chen",
            dob="1955-11-08",
            email="robert.chen@example.com", phone="212-555-0140",
            ssn_last4="9012", role="Primary",
            maritalStatus="Married", employmentStatus="Retired",
            occupation="Trustee (retired surgeon)",
        ),
        HeroClientSpec(
            local_suffix="emily",
            firstName="Emily", lastName="Chen",
            dob="1958-04-19",
            email="emily.chen@example.com", phone="212-555-0141",
            ssn_last4="9013", role="Spouse",
            maritalStatus="Married", employmentStatus="Retired",
            occupation="Co-Trustee",
        ),
    ),
    accounts=(
        HeroAccountSpec(
            suffix="trust-main", accountType="Trust", custodian="Schwab",
            custodialAccountNumber="850-111222",
            target_balance=3_500_000.0,
            allocation="Balanced",
            primary_owner_local="robert",
            secondary_owners_local=("emily",),
            openDate="2017-10-01",
            feeSchedulePct=0.0080,
        ),
        HeroAccountSpec(
            suffix="trust-edu", accountType="Trust", custodian="Schwab",
            custodialAccountNumber="850-111333",
            target_balance=1_600_000.0,
            allocation="Conservative",
            primary_owner_local="robert",
            secondary_owners_local=("emily",),
            openDate="2019-08-01",
            feeSchedulePct=0.0080,
        ),
    ),
    primary_plan_client="robert",
    base_plan=HeroPlanSpec(
        planName="Base Facts",
        probability=0.94,
        confidence_age=95,
        goals=(
            HeroPlanGoalSpec(
                name="Education — Grandchild Olivia",
                type="Education",
                targetAmount=400_000.0,
                targetDate="2032-08-01",
                fundedPct=0.55,
            ),
            HeroPlanGoalSpec(
                name="Education — Grandchild Ethan",
                type="Education",
                targetAmount=400_000.0,
                targetDate="2034-08-01",
                fundedPct=0.48,
            ),
            # The seeded Chen discrepancy: this goal is in eMoney but missing from Salesforce.
            HeroPlanGoalSpec(
                name="Legacy Gift — Memorial Hospital",
                type="Legacy",
                targetAmount=1_000_000.0,
                targetDate="2040-12-31",
                fundedPct=0.30,
            ),
        ),
    ),
    cases=(),
)


RODRIGUEZ = HeroHouseholdSpec(
    id="hh-rodriguez",
    name="Maria Rodriguez",
    tier="Gold",
    primaryAdvisorId="adv-rodriguez",
    address_street="980 SW 8th St",
    address_city="Miami",
    address_state="FL",
    address_zip="33130",
    phone="305-555-0177",
    email="maria.rodriguez@example.com",
    narrative="Recent widow; complex estate. Two open cases (beneficiary update, account retitle).",
    notes="Spouse passed Q1 2026; retitling and beneficiary updates in flight.",
    lastContactDate="2026-05-02",
    createdDate="2014-05-22",
    clients=(
        HeroClientSpec(
            local_suffix="maria",
            firstName="Maria", lastName="Rodriguez",
            dob="1962-09-30",
            email="maria.rodriguez@example.com", phone="305-555-0177",
            ssn_last4="7811", role="Primary",
            maritalStatus="Widowed", employmentStatus="Retired",
            occupation="Retired Educator",
        ),
    ),
    accounts=(
        HeroAccountSpec(
            suffix="ira", accountType="IRA", custodian="Schwab",
            custodialAccountNumber="850-555111",
            target_balance=420_000.0,
            allocation="Conservative",
            primary_owner_local="maria",
            openDate="2014-06-01",
        ),
        # This is the account at the heart of the Rodriguez discrepancy:
        # canonical Active, Schwab reports Active, Orion reports Closed.
        HeroAccountSpec(
            suffix="joint-inherited", accountType="Joint", custodian="Schwab",
            custodialAccountNumber="850-555222",
            target_balance=320_000.0,
            allocation="Balanced",
            primary_owner_local="maria",
            openDate="2014-06-01",
        ),
        HeroAccountSpec(
            suffix="roth", accountType="Roth IRA", custodian="Schwab",
            custodialAccountNumber="850-555333",
            target_balance=150_000.0,
            allocation="Balanced",
            primary_owner_local="maria",
            openDate="2016-01-15",
        ),
    ),
    primary_plan_client="maria",
    base_plan=HeroPlanSpec(
        planName="Base Facts",
        probability=0.72,
        confidence_age=88,
        goals=(
            HeroPlanGoalSpec(
                name="Retirement Income — Maria",
                type="Retirement",
                targetAmount=60_000.0,
                targetDate="2026-09-30",
                fundedPct=0.71,
            ),
            HeroPlanGoalSpec(
                name="Legacy — Daughters",
                type="Legacy",
                targetAmount=500_000.0,
                targetDate="2045-12-31",
                fundedPct=0.40,
            ),
        ),
    ),
    whatif_plan=HeroPlanSpec(
        planName="What-If: Delay Social Security",
        probability=0.78,
        confidence_age=90,
        goals=(
            HeroPlanGoalSpec(
                name="Retirement Income — Maria (SS @70)",
                type="Retirement",
                targetAmount=65_000.0,
                targetDate="2032-09-30",
                fundedPct=0.79,
            ),
        ),
    ),
    cases=(
        HeroCaseSpec(
            subject="Update beneficiary on IRA",
            description="Spouse passed 2026-02-10; need to update IRA beneficiary to daughters (50/50).",
            status="In Process", priority="Medium", origin="Email",
            type="Change Request", reason="Life Event",
            primary_client_local="maria", createdOffsetDays=-45,
            comments=(
                HeroCaseCommentSpec("Carlos Rodriguez", -45, "Received form; missing signature page."),
                HeroCaseCommentSpec("Carlos Rodriguez", -38, "Returned signed; submitted to custodian."),
            ),
        ),
        HeroCaseSpec(
            # This case references account custodial-number 850-555222 — the
            # one Orion will mark Closed (seeded discrepancy disc-rodriguez-account).
            subject="Retitle joint account to sole owner",
            description="Surviving-spouse retitle on joint brokerage 850-555222.",
            status="On Hold", priority="Medium", origin="Phone",
            type="Change Request", reason="Life Event",
            primary_client_local="maria", createdOffsetDays=-52,
            comments=(
                HeroCaseCommentSpec("Carlos Rodriguez", -52, "Reviewing legal docs with client."),
                HeroCaseCommentSpec("Carlos Rodriguez", -40, "Waiting on death certificate (state delay)."),
            ),
        ),
    ),
)


JOHNSON = HeroHouseholdSpec(
    id="hh-johnson",
    name="The Johnson Family",
    tier="Gold",
    primaryAdvisorId="adv-chen",
    address_street="3210 Cedar Ridge Dr",
    address_city="Austin",
    address_state="TX",
    address_zip="78731",
    phone="512-555-0188",
    email="mark.johnson@example.com",
    narrative="Pre-retiree couple, both still working. Heavy equity allocation. Strong YTD performance.",
    notes="Mark eyeing partial retirement 2028; Sarah continuing.",
    lastContactDate="2026-04-15",
    createdDate="2019-02-01",
    clients=(
        HeroClientSpec(
            local_suffix="mark",
            firstName="Mark", lastName="Johnson",
            dob="1972-12-04",
            email="mark.johnson@example.com", phone="512-555-0188",
            ssn_last4="3344", role="Primary",
            maritalStatus="Married", employmentStatus="Employed",
            occupation="Tech Executive",
        ),
        HeroClientSpec(
            local_suffix="susan",
            firstName="Susan", lastName="Johnson",
            dob="1974-05-17",
            email="susan.johnson@example.com", phone="512-555-0189",
            ssn_last4="3345", role="Spouse",
            maritalStatus="Married", employmentStatus="Employed",
            occupation="Family Physician",
        ),
    ),
    accounts=(
        HeroAccountSpec(
            suffix="ira", accountType="IRA", custodian="Schwab",
            custodialAccountNumber="850-700101",
            target_balance=620_000.0,
            allocation="Aggressive",
            primary_owner_local="mark",
            beneficiaries_local=("susan",),
            openDate="2019-03-01",
        ),
        HeroAccountSpec(
            suffix="401k", accountType="401k", custodian="Schwab",
            custodialAccountNumber="850-700102",
            target_balance=580_000.0,
            allocation="Aggressive",
            primary_owner_local="susan",
            beneficiaries_local=("mark",),
            openDate="2019-03-15",
        ),
        HeroAccountSpec(
            suffix="joint", accountType="Joint", custodian="Schwab",
            custodialAccountNumber="850-700103",
            target_balance=500_000.0,
            allocation="Balanced",
            primary_owner_local="mark",
            secondary_owners_local=("susan",),
            openDate="2019-03-15",
        ),
    ),
    primary_plan_client="mark",
    base_plan=HeroPlanSpec(
        planName="Base Facts",
        probability=0.91,
        confidence_age=93,
        goals=(
            HeroPlanGoalSpec(
                name="Retirement Income — Mark & Susan",
                type="Retirement",
                targetAmount=140_000.0,
                targetDate="2033-12-01",
                fundedPct=0.71,
            ),
            HeroPlanGoalSpec(
                name="Vacation Home — Park City",
                type="MajorPurchase",
                targetAmount=750_000.0,
                targetDate="2030-06-01",
                fundedPct=0.42,
            ),
        ),
    ),
    cases=(),
)


PARK = HeroHouseholdSpec(
    id="hh-park",
    name="David Park",
    tier="Silver",
    primaryAdvisorId="adv-okafor",
    address_street="555 Spear St Apt 1812",
    address_city="San Francisco",
    address_state="CA",
    address_zip="94105",
    phone="415-555-0123",
    email="david.park@example.com",
    narrative="Young accumulator (34). Aggressive growth allocation. Roth IRA + taxable.",
    notes="Auto-deposit $2,500/mo to taxable; Roth maxed annually.",
    lastContactDate="2026-04-08",
    createdDate="2022-01-20",
    clients=(
        HeroClientSpec(
            local_suffix="david",
            firstName="David", lastName="Park",
            dob="1992-06-25",
            email="david.park@example.com", phone="415-555-0123",
            ssn_last4="0099", role="Primary",
            maritalStatus="Single", employmentStatus="Employed",
            occupation="Software Engineer",
        ),
    ),
    accounts=(
        HeroAccountSpec(
            suffix="roth", accountType="Roth IRA", custodian="Schwab",
            custodialAccountNumber="850-900401",
            target_balance=85_000.0,
            allocation="Aggressive",
            primary_owner_local="david",
            openDate="2022-02-01",
        ),
        HeroAccountSpec(
            suffix="taxable", accountType="Individual", custodian="Schwab",
            custodialAccountNumber="850-900402",
            target_balance=255_000.0,
            allocation="Aggressive",
            primary_owner_local="david",
            openDate="2022-02-01",
        ),
    ),
    primary_plan_client="david",
    base_plan=HeroPlanSpec(
        planName="Base Facts",
        probability=0.94,
        confidence_age=92,
        goals=(
            HeroPlanGoalSpec(
                name="Financial Independence",
                type="Retirement",
                targetAmount=90_000.0,
                targetDate="2042-06-01",
                fundedPct=0.28,
            ),
            HeroPlanGoalSpec(
                name="Home Purchase — San Francisco",
                type="MajorPurchase",
                targetAmount=350_000.0,
                targetDate="2028-12-01",
                fundedPct=0.22,
            ),
        ),
    ),
    cases=(),
)


HERO_SPECS: tuple[HeroHouseholdSpec, ...] = (SMITH, CHEN, RODRIGUEZ, JOHNSON, PARK)


# Discrepancy hooks read by both the generator (to record Discrepancy entries)
# and the vendor transformers in Phase 4 (to actually apply the deltas).
SMITH_DISCREPANCY_ACCOUNT_ID = "acct-smith-ira"
SMITH_DISCREPANCY_ORION_MINUS = 1247.50  # Orion shows this much LESS than canonical/Schwab

CHEN_DISCREPANCY_MISSING_GOAL_NAME = "Legacy Gift — Memorial Hospital"

RODRIGUEZ_DISCREPANCY_ACCOUNT_ID = "acct-rodriguez-joint-inherited"
# Schwab reports this account as Active (canonical truth), Orion reports it Closed.
