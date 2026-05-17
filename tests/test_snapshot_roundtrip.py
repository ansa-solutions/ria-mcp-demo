"""Phase 2: canonical Pydantic models validate, and snapshot roundtrip is lossless.

The on-disk snapshot is a JSON dict keyed by collection name. The Datastore
holds raw dicts (already-validated, not Pydantic instances) so that endpoint
reads are zero-allocation. Hydrating a dict into the Datastore and then
serializing back must produce a byte-for-byte equivalent payload.
"""

from __future__ import annotations

from app import datastore as datastore_module
from app.datastore import Datastore
from app.models.core import (
    Account,
    Address,
    Advisor,
    Case,
    CaseComment,
    Client,
    DailyBalance,
    Discrepancy,
    Goal,
    Holding,
    Household,
    Plan,
    PlanGoal,
    Transaction,
)
from app.snapshot_io import hydrate, serialize


def _household_dict() -> dict:
    return Household(
        id="hh-smith",
        name="The Smith Family",
        tier="Platinum",
        primaryAdvisorId="adv-chen",
        address=Address(street="123 Main St", city="Carmel", state="IN", zip="46032"),
        phone="555-0123",
        email="john.smith@example.com",
        isHero=True,
        narrative="58yo retiring in 3 years with $2.4M.",
        notes="Wire incident Q4 2024 — see open case.",
        lastContactDate="2026-04-30",
        createdDate="2020-01-15",
        totalAUM=2400000.0,
    ).model_dump(mode="json")


def _client_dict() -> dict:
    return Client(
        id="c-smith-john",
        householdId="hh-smith",
        firstName="John",
        lastName="Smith",
        dob="1968-03-14",
        email="john.smith@example.com",
        phone="555-0123",
        ssn="***-**-1234",
        role="Primary",
        maritalStatus="Married",
        employmentStatus="Employed",
        occupation="Software Engineer",
    ).model_dump(mode="json")


def _advisor_dict() -> dict:
    return Advisor(
        id="adv-chen",
        name="Sarah Chen",
        email="sarah.chen@example-ria.com",
        officeId="office-indy",
    ).model_dump(mode="json")


def _account_dict() -> dict:
    return Account(
        id="acct-smith-ira",
        householdId="hh-smith",
        primaryOwnerId="c-smith-john",
        secondaryOwnerIds=[],
        beneficiaryIds=["c-smith-jane"],
        custodian="Schwab",
        custodialAccountNumber="123456789",
        schwabAccountHash="hash-abc123",
        accountType="IRA",
        feeSchedulePct=0.0095,
        openDate="2015-06-01",
        status="Active",
    ).model_dump(mode="json")


def _holding_dict() -> dict:
    return Holding(
        id="hld-smith-ira-aapl",
        accountId="acct-smith-ira",
        symbol="AAPL",
        cusip="037833100",
        description="APPLE INC",
        assetClass="Equity",
        quantity=100.0,
        averageCost=178.23,
        asOfDate="2026-05-11",
    ).model_dump(mode="json")


def _daily_balance_dict() -> dict:
    return DailyBalance(
        accountId="acct-smith-ira",
        date="2026-05-11",
        marketValue=487521.33,
        cashBalance=12450.00,
        netFlows=0.0,
    ).model_dump(mode="json")


def _transaction_dict() -> dict:
    return Transaction(
        id="txn-smith-ira-001",
        accountId="acct-smith-ira",
        tradeDate="2025-10-22T14:31:09Z",
        settlementDate="2025-10-24T00:00:00Z",
        type="TRADE",
        symbol="AAPL",
        netAmount=-17823.00,
        quantity=100.0,
        price=178.23,
        description="BUY TRADE",
    ).model_dump(mode="json")


def _plan_dict() -> dict:
    return Plan(
        id="plan-smith-base",
        clientId="c-smith-john",
        planName="Base Facts",
        probabilityOfSuccess=0.87,
        confidenceAge=92,
        goals=[
            PlanGoal(
                id="pg-smith-ret",
                name="Retirement",
                type="Retirement",
                targetAmount=2_500_000.0,
                targetDate="2029-03-14",
                fundedPct=0.78,
            ),
        ],
        lastModified="2025-10-30T08:15:00Z",
    ).model_dump(mode="json")


def _case_dict() -> dict:
    return Case(
        id="case-smith-wire",
        caseNumber="00001002",
        householdId="hh-smith",
        primaryClientId="c-smith-john",
        subject="Wire transfer didn't arrive",
        description="Client expected wire on 2025-10-12, not yet received.",
        status="In Process",
        priority="High",
        origin="Phone",
        type="Service Request",
        reason="Operational",
        createdDate="2025-10-14T09:23:11Z",
        closedDate=None,
        lastModifiedDate="2025-10-30T11:00:00Z",
        ownerAdvisorId="adv-chen",
        isEscalated=False,
    ).model_dump(mode="json")


def _case_comment_dict() -> dict:
    return CaseComment(
        id="cc-001",
        caseId="case-smith-wire",
        author="Sarah Chen",
        createdDate="2025-10-15T10:00:00Z",
        body="Followed up with custodian ops. ETA Friday.",
    ).model_dump(mode="json")


def _goal_dict() -> dict:
    return Goal(
        id="goal-smith-ret",
        householdId="hh-smith",
        primaryClientId="c-smith-john",
        name="Retirement",
        type="Retirement",
        targetAmount=2_500_000.0,
        targetDate="2029-03-14",
        currentFunding=2_400_000.0,
        fundedPct=0.96,
    ).model_dump(mode="json")


def _discrepancy_dict() -> dict:
    return Discrepancy(
        id="disc-001",
        kind="balance_mismatch",
        affectedHouseholdId="hh-smith",
        description="Schwab IRA balance $1,247.50 higher than Orion (pending dividend).",
        systemsInvolved=["Schwab", "Orion"],
    ).model_dump(mode="json")


def _full_snapshot() -> dict:
    """A full snapshot dict with every collection populated by at least one entry."""
    return {
        "version": 3,
        "seed": 42,
        "regeneratedAt": "2026-05-11T14:32:01Z",
        "households": {"hh-smith": _household_dict()},
        "clients": {"c-smith-john": _client_dict()},
        "advisors": {"adv-chen": _advisor_dict()},
        "accounts": {"acct-smith-ira": _account_dict()},
        "holdings": {"hld-smith-ira-aapl": _holding_dict()},
        "dailyBalances": {"acct-smith-ira": {"2026-05-11": _daily_balance_dict()}},
        "transactions": {"txn-smith-ira-001": _transaction_dict()},
        "plans": {"plan-smith-base": _plan_dict()},
        "cases": {"case-smith-wire": _case_dict()},
        "caseComments": {"case-smith-wire": [_case_comment_dict()]},
        "goals": {"goal-smith-ret": _goal_dict()},
        "discrepancies": [_discrepancy_dict()],
        "reportingCache": {"household:hh-smith:AUM:asof:2026-05-11": {"value": 2400000.0}},
        "analyticsCache": {"aum-by-tier": [{"tier": "Platinum", "totalAUM": 2400000.0}]},
    }


def test_every_model_validates_with_canonical_example():
    """Each canonical model accepts its example dict round-trip without loss."""
    pairs = [
        (Household, _household_dict()),
        (Client, _client_dict()),
        (Advisor, _advisor_dict()),
        (Account, _account_dict()),
        (Holding, _holding_dict()),
        (DailyBalance, _daily_balance_dict()),
        (Transaction, _transaction_dict()),
        (Plan, _plan_dict()),
        (Case, _case_dict()),
        (CaseComment, _case_comment_dict()),
        (Goal, _goal_dict()),
        (Discrepancy, _discrepancy_dict()),
    ]
    for cls, data in pairs:
        instance = cls.model_validate(data)
        # Round-tripping back to dict (json mode) must equal the original.
        assert instance.model_dump(mode="json") == data, f"{cls.__name__} round-trip mismatch"


def test_extra_fields_rejected():
    import pytest
    from pydantic import ValidationError

    bad = _household_dict() | {"unexpected": "field"}
    with pytest.raises(ValidationError):
        Household.model_validate(bad)


def test_hydrate_then_serialize_is_lossless():
    payload = _full_snapshot()
    ds = Datastore()
    hydrate(payload, ds)
    serialized = serialize(ds)
    assert serialized == payload


def test_hydrate_empty_payload_leaves_datastore_empty():
    ds = Datastore()
    hydrate({}, ds)
    assert ds.households == {}
    assert ds.clients == {}
    assert ds.accounts == {}
    assert ds.last_regenerated_at is None
    assert ds.seed is None
    # serialize on an empty ds yields all empty collections and null timestamp
    out = serialize(ds)
    assert out["regeneratedAt"] is None
    assert out["households"] == {}


def test_hydrate_rebuilds_indices():
    payload = _full_snapshot()
    ds = Datastore()
    hydrate(payload, ds)
    assert ds.accounts_by_household["hh-smith"] == ["acct-smith-ira"]
    assert ds.holdings_by_account["acct-smith-ira"] == ["hld-smith-ira-aapl"]
    assert ds.cases_by_household["hh-smith"] == ["case-smith-wire"]
    assert ds.households_by_advisor["adv-chen"] == ["hh-smith"]
    assert ds.households_by_tier["Platinum"] == ["hh-smith"]
    assert ds.plans_by_client["c-smith-john"] == ["plan-smith-base"]
    assert ds.goals_by_household["hh-smith"] == ["goal-smith-ret"]
    assert ds.transactions_by_account["acct-smith-ira"] == ["txn-smith-ira-001"]
    assert ds.clients_by_household["hh-smith"] == ["c-smith-john"]


def test_swap_replaces_singleton_atomically():
    ds_a = Datastore()
    ds_a.households["hh-a"] = {"id": "hh-a"}
    datastore_module.swap(ds_a)
    assert datastore_module.get() is ds_a

    ds_b = Datastore()
    ds_b.households["hh-b"] = {"id": "hh-b"}
    datastore_module.swap(ds_b)
    assert datastore_module.get() is ds_b
    assert "hh-a" not in datastore_module.get().households

    # Restore a well-populated datastore so later session-scoped tests don't see
    # the stub state left behind by the swap demo.
    from app.services import generator
    generator.regenerate_world(seed=42, persist=False)
