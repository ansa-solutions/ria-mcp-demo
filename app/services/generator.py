"""Synthetic-world generator.

Entry point: :func:`regenerate_world` (called from ``POST /admin/regenerate``).

Builds a fresh ``Datastore`` from a seed, computes rollups + analytics caches,
persists the snapshot (GCS or local), and atomically swaps the singleton.
"""

from __future__ import annotations

import hashlib
import logging
import random
import time
from dataclasses import dataclass
from datetime import date, datetime, time as dtime, timedelta, timezone
from typing import Any

import numpy as np
from pydantic import BaseModel

from .. import datastore as datastore_module
from .. import snapshot_io
from ..datastore import Datastore
from ..models import core as M
from . import analytics_cache, heroes, pricing, reporting_cache

logger = logging.getLogger(__name__)

DEFAULT_SEED = 42
HISTORY_YEARS = 3
TRADING_DAYS = HISTORY_YEARS * pricing.TRADING_DAYS_PER_YEAR  # ~756


# ----------------------------- Return type ---------------------------------

class RegenSummary(BaseModel):
    regeneratedAt: datetime
    seed: int
    durationSeconds: float
    counts: dict[str, int]
    snapshotPointer: str | None = None
    archivePointer: str | None = None
    discrepancyIds: list[str] = []


# ----------------------------- Top-level -----------------------------------

@dataclass
class _AccountBuildInfo:
    """Mutable per-account info needed by later passes (history, holdings, transactions)."""
    target_balance: float
    allocation_name: str
    open_date: date


def regenerate_world(seed: int | None = None, *, persist: bool = True) -> RegenSummary:
    """Build a fresh canonical world, persist, and atomically swap the singleton."""
    start_mono = time.monotonic()
    actual_seed = seed if seed is not None else DEFAULT_SEED
    rng = random.Random(actual_seed)
    np_rng = np.random.default_rng(actual_seed)
    today = date.today()

    ds = Datastore()
    ds.seed = actual_seed
    ds.version = 3

    _build_advisors(ds)
    account_info: dict[str, _AccountBuildInfo] = {}
    _build_hero_households(ds, account_info)
    _build_background_households(ds, account_info, today, rng)
    _build_account_histories(ds, account_info, today, np_rng)
    _build_plans(ds, today)
    _build_goals(ds)
    _build_cases(ds, today, rng)

    ds.rebuild_indices()
    _compute_aum_rollups(ds)
    _record_discrepancies(ds)

    reporting_cache.build(ds, today)
    analytics_cache.build(ds, today)

    ds.last_regenerated_at = datetime.now(timezone.utc)

    latest_ptr: str | None = None
    archive_ptr: str | None = None
    if persist:
        latest_ptr, archive_ptr = snapshot_io.write_snapshot(ds)

    datastore_module.swap(ds)

    duration = time.monotonic() - start_mono

    return RegenSummary(
        regeneratedAt=ds.last_regenerated_at,
        seed=actual_seed,
        durationSeconds=duration,
        counts={
            "households": len(ds.households),
            "clients": len(ds.clients),
            "advisors": len(ds.advisors),
            "accounts": len(ds.accounts),
            "holdings": len(ds.holdings),
            "transactions": len(ds.transactions),
            "plans": len(ds.plans),
            "goals": len(ds.goals),
            "cases": len(ds.cases),
            "caseComments": sum(len(v) for v in ds.case_comments.values()),
            "discrepancies": len(ds.discrepancies),
            "dailyBalanceDays": sum(len(v) for v in ds.daily_balances.values()),
        },
        snapshotPointer=latest_ptr,
        archivePointer=archive_ptr,
        discrepancyIds=[d["id"] for d in ds.discrepancies],
    )


# ----------------------------- Helpers -------------------------------------

def _account_hash(custodial_number: str) -> str:
    return hashlib.sha256(custodial_number.encode("ascii")).hexdigest()[:24].upper()


def _dump(model: BaseModel) -> dict:
    return model.model_dump(mode="json")


# ----------------------------- Step 1: advisors ----------------------------

_ADVISORS: list[M.Advisor] = [
    M.Advisor(id="adv-chen", name="Sarah Chen",
              email="sarah.chen@example-ria.com", officeId="office-indy"),
    M.Advisor(id="adv-rodriguez", name="Carlos Rodriguez",
              email="carlos.rodriguez@example-ria.com", officeId="office-miami"),
    M.Advisor(id="adv-wright", name="Diana Wright",
              email="diana.wright@example-ria.com", officeId="office-indy"),
    M.Advisor(id="adv-okafor", name="Tunde Okafor",
              email="tunde.okafor@example-ria.com", officeId="office-miami"),
    M.Advisor(id="adv-bauer", name="Lena Bauer",
              email="lena.bauer@example-ria.com", officeId="office-indy"),
]


def _build_advisors(ds: Datastore) -> None:
    for a in _ADVISORS:
        ds.advisors[a.id] = _dump(a)


# ----------------------------- Step 2: heroes ------------------------------

def _build_hero_households(
    ds: Datastore,
    account_info: dict[str, _AccountBuildInfo],
) -> None:
    for spec in heroes.HERO_SPECS:
        hh_suffix = spec.id.removeprefix("hh-")

        hh = M.Household(
            id=spec.id,
            name=spec.name,
            tier=spec.tier,  # type: ignore[arg-type]
            primaryAdvisorId=spec.primaryAdvisorId,
            address=M.Address(
                street=spec.address_street,
                city=spec.address_city,
                state=spec.address_state,
                zip=spec.address_zip,
            ),
            phone=spec.phone,
            email=spec.email,
            isHero=True,
            narrative=spec.narrative,
            notes=spec.notes,
            lastContactDate=spec.lastContactDate,
            createdDate=spec.createdDate,
            totalAUM=0.0,  # filled later by _compute_aum_rollups
        )
        ds.households[hh.id] = _dump(hh)

        for c in spec.clients:
            client_id = f"c-{hh_suffix}-{c.local_suffix}"
            client = M.Client(
                id=client_id,
                householdId=spec.id,
                firstName=c.firstName,
                lastName=c.lastName,
                dob=c.dob,
                email=c.email,
                phone=c.phone,
                ssn=f"***-**-{c.ssn_last4}",
                role=c.role,  # type: ignore[arg-type]
                maritalStatus=c.maritalStatus,
                employmentStatus=c.employmentStatus,  # type: ignore[arg-type]
                occupation=c.occupation,
            )
            ds.clients[client_id] = _dump(client)

        for a in spec.accounts:
            account_id = f"acct-{hh_suffix}-{a.suffix}"
            primary_id = f"c-{hh_suffix}-{a.primary_owner_local}"
            secondary_ids = [f"c-{hh_suffix}-{s}" for s in a.secondary_owners_local]
            benef_ids = [f"c-{hh_suffix}-{b}" for b in a.beneficiaries_local]
            acct = M.Account(
                id=account_id,
                householdId=spec.id,
                primaryOwnerId=primary_id,
                secondaryOwnerIds=secondary_ids,
                beneficiaryIds=benef_ids,
                custodian=a.custodian,  # type: ignore[arg-type]
                custodialAccountNumber=a.custodialAccountNumber,
                schwabAccountHash=_account_hash(a.custodialAccountNumber),
                accountType=a.accountType,  # type: ignore[arg-type]
                feeSchedulePct=a.feeSchedulePct,
                openDate=a.openDate,
                status=a.status,  # type: ignore[arg-type]
            )
            ds.accounts[account_id] = _dump(acct)
            account_info[account_id] = _AccountBuildInfo(
                target_balance=a.target_balance,
                allocation_name=a.allocation,
                open_date=date.fromisoformat(a.openDate),
            )


# ----------------------------- Step 3: backgrounds -------------------------

_BG_LAST_NAMES = [
    "Anderson", "Brooks", "Carter", "Davis", "Edwards", "Foster", "Garcia",
    "Hayes", "Ito", "Jensen", "Kumar", "Lewis", "Morgan", "Nguyen", "Olsen",
    "Patel", "Quinn", "Romano", "Singh", "Thompson", "Underwood", "Vega",
    "Wallace", "Young", "Zhang",
]
_BG_FIRST_M = [
    "Alex", "Benjamin", "Carlos", "Daniel", "Eli", "Frank", "Henry", "Ivan",
    "Jacob", "Liam", "Marcus", "Nathan", "Oliver", "Peter", "Quinn",
]
_BG_FIRST_F = [
    "Anna", "Beth", "Claire", "Diana", "Eve", "Fiona", "Grace", "Hannah",
    "Iris", "Julia", "Karen", "Lily", "Maya", "Nina", "Olivia",
]
_BG_LOCATIONS = [
    ("Indianapolis", "IN", "46220"), ("Chicago", "IL", "60601"),
    ("Atlanta", "GA", "30303"), ("Denver", "CO", "80202"),
    ("Phoenix", "AZ", "85001"), ("Seattle", "WA", "98101"),
    ("Boston", "MA", "02108"), ("Nashville", "TN", "37201"),
    ("Charlotte", "NC", "28202"), ("Portland", "OR", "97201"),
]
_BG_TIER_SEQUENCE: list[str] = (
    ["Platinum"] * 2 + ["Gold"] * 6 + ["Silver"] * 8 + ["Bronze"] * 4
)
assert len(_BG_TIER_SEQUENCE) == 20

_TIER_AUM_RANGE: dict[str, tuple[float, float]] = {
    "Platinum": (1_500_000.0, 3_000_000.0),
    "Gold": (500_000.0, 1_500_000.0),
    "Silver": (150_000.0, 500_000.0),
    "Bronze": (50_000.0, 150_000.0),
}
_TIER_ALLOCATION: dict[str, str] = {
    "Platinum": "Balanced",
    "Gold": "Balanced",
    "Silver": "Aggressive",
    "Bronze": "Aggressive",
}
_TIER_FEE: dict[str, float] = {
    "Platinum": 0.0080,
    "Gold": 0.0090,
    "Silver": 0.0100,
    "Bronze": 0.0110,
}
_TIER_ACCT_COUNT: dict[str, int] = {
    "Platinum": 2,
    "Gold": 2,
    "Silver": 1,
    "Bronze": 1,
}


def _build_background_households(
    ds: Datastore,
    account_info: dict[str, _AccountBuildInfo],
    today: date,
    rng: random.Random,
) -> None:
    advisor_ids = [a.id for a in _ADVISORS]

    for i, tier in enumerate(_BG_TIER_SEQUENCE):
        hh_suffix = f"bg{i + 1:03d}"
        hh_id = f"hh-{hh_suffix}"
        last_name = _BG_LAST_NAMES[i % len(_BG_LAST_NAMES)]
        is_couple = (i % 3) != 0  # roughly 2/3 couples
        city, state, zipc = _BG_LOCATIONS[i % len(_BG_LOCATIONS)]
        advisor_id = advisor_ids[i % len(advisor_ids)]
        created_year = 2014 + (i % 10)
        created_date = date(created_year, 1 + (i % 12), 1 + (i % 27))
        last_contact = today - timedelta(days=(i * 7) % 90 + 1)

        # Clients
        clients_local = []
        first_m = _BG_FIRST_M[i % len(_BG_FIRST_M)]
        primary_local = first_m.lower()
        primary_client_id = f"c-{hh_suffix}-{primary_local}"
        primary_age = 35 + (i * 3) % 40
        primary_dob = date(today.year - primary_age, 1 + (i % 12), 1 + (i % 27))
        primary = M.Client(
            id=primary_client_id,
            householdId=hh_id,
            firstName=first_m,
            lastName=last_name,
            dob=primary_dob.isoformat(),
            email=f"{first_m.lower()}.{last_name.lower()}@example.com",
            phone=f"555-01{i:02d}-0001",
            ssn=f"***-**-{1000 + i:04d}",
            role="Primary",
            maritalStatus="Married" if is_couple else "Single",
            employmentStatus="Retired" if primary_age >= 65 else "Employed",
            occupation=None,
        )
        ds.clients[primary.id] = _dump(primary)
        clients_local.append(primary_local)

        if is_couple:
            first_f = _BG_FIRST_F[i % len(_BG_FIRST_F)]
            spouse_local = first_f.lower()
            spouse_id = f"c-{hh_suffix}-{spouse_local}"
            spouse_age = primary_age - (i % 5)
            spouse_dob = date(today.year - spouse_age, 1 + ((i + 3) % 12), 1 + ((i + 5) % 27))
            spouse = M.Client(
                id=spouse_id,
                householdId=hh_id,
                firstName=first_f,
                lastName=last_name,
                dob=spouse_dob.isoformat(),
                email=f"{first_f.lower()}.{last_name.lower()}@example.com",
                phone=f"555-01{i:02d}-0002",
                ssn=f"***-**-{2000 + i:04d}",
                role="Spouse",
                maritalStatus="Married",
                employmentStatus="Retired" if spouse_age >= 65 else "Employed",
                occupation=None,
            )
            ds.clients[spouse.id] = _dump(spouse)
            clients_local.append(spouse_local)

        # Household
        hh = M.Household(
            id=hh_id,
            name=f"{first_m} {last_name}" + (f" & {clients_local[1].capitalize()}" if is_couple else "") + " Household",
            tier=tier,  # type: ignore[arg-type]
            primaryAdvisorId=advisor_id,
            address=M.Address(
                street=f"{100 + i * 13} Main St",
                city=city,
                state=state,
                zip=zipc,
            ),
            phone=f"555-01{i:02d}-0000",
            email=primary.email,
            isHero=False,
            narrative=None,
            notes=None,
            lastContactDate=last_contact.isoformat(),
            createdDate=created_date.isoformat(),
            totalAUM=0.0,
        )
        ds.households[hh_id] = _dump(hh)

        # Accounts — deterministic split of the tier AUM range across N accounts
        aum_lo, aum_hi = _TIER_AUM_RANGE[tier]
        total_target = aum_lo + (aum_hi - aum_lo) * ((i * 37) % 100) / 100.0
        n_accts = _TIER_ACCT_COUNT[tier]
        allocation = _TIER_ALLOCATION[tier]
        fee = _TIER_FEE[tier]
        # Even-ish split with deterministic perturbation
        weights = [1.0 + 0.2 * ((i + k) % 5 - 2) for k in range(n_accts)]
        wsum = sum(weights)
        for k in range(n_accts):
            acct_target = total_target * weights[k] / wsum
            acct_type = "IRA" if k == 0 else "Joint"
            suffix = "ira" if acct_type == "IRA" else "joint"
            account_id = f"acct-{hh_suffix}-{suffix}"
            custodial_num = f"850-{900000 + i * 10 + k:06d}"
            acct = M.Account(
                id=account_id,
                householdId=hh_id,
                primaryOwnerId=primary.id,
                secondaryOwnerIds=[],
                beneficiaryIds=[],
                custodian="Schwab",
                custodialAccountNumber=custodial_num,
                schwabAccountHash=_account_hash(custodial_num),
                accountType=acct_type,  # type: ignore[arg-type]
                feeSchedulePct=fee,
                openDate=created_date.isoformat(),
                status="Active",
            )
            ds.accounts[account_id] = _dump(acct)
            account_info[account_id] = _AccountBuildInfo(
                target_balance=round(acct_target, 2),
                allocation_name=allocation,
                open_date=created_date,
            )


# ----------------------------- Step 4: histories ---------------------------

def _trading_dates(end_date: date, days: int) -> list[date]:
    """Last ``days`` business days ending on ``end_date`` (skipping weekends)."""
    out: list[date] = []
    d = end_date
    while len(out) < days:
        if d.weekday() < 5:  # Mon-Fri
            out.append(d)
        d -= timedelta(days=1)
    out.reverse()
    return out


def _build_account_histories(
    ds: Datastore,
    account_info: dict[str, _AccountBuildInfo],
    today: date,
    np_rng: np.random.Generator,
) -> None:
    trading_dates = _trading_dates(today, TRADING_DAYS)

    for account_id, info in account_info.items():
        alloc = pricing.ALLOCATION_MODELS[info.allocation_name]  # type: ignore[index]
        values = pricing.gbm_walk_backwards(
            end_value=info.target_balance,
            days=TRADING_DAYS,
            mu_annual=alloc.expected_return_annual,
            sigma_annual=alloc.volatility_annual,
            rng=np_rng,
        )
        daily: dict[str, dict] = {}
        for d, mv in zip(trading_dates, values, strict=True):
            cash = float(mv) * alloc.cash_pct
            bal = M.DailyBalance(
                accountId=account_id,
                date=d.isoformat(),
                marketValue=round(float(mv), 2),
                cashBalance=round(cash, 2),
                netFlows=0.0,
            )
            daily[d.isoformat()] = _dump(bal)
        ds.daily_balances[account_id] = daily

        # Holdings as of today
        _build_holdings_for_account(ds, account_id, info, today, np_rng)
        # Transactions: initial purchases + quarterly dividends
        _build_transactions_for_account(ds, account_id, info, today, np_rng)


def _build_holdings_for_account(
    ds: Datastore,
    account_id: str,
    info: _AccountBuildInfo,
    today: date,
    np_rng: np.random.Generator,
) -> None:
    alloc = pricing.ALLOCATION_MODELS[info.allocation_name]  # type: ignore[index]
    target = info.target_balance

    equity_syms = pricing.symbols_by_asset_class("Equity")
    fi_syms = pricing.symbols_by_asset_class("FixedIncome")
    cash_syms = pricing.symbols_by_asset_class("Cash")

    plan: list[tuple[float, list[pricing.Symbol]]] = [
        (alloc.equity_pct * target, equity_syms[:6]),
        (alloc.fixed_income_pct * target, fi_syms[:4]),
        (alloc.cash_pct * target, cash_syms[:1]),
    ]
    holding_index = 0
    for class_amount, syms in plan:
        if class_amount <= 0 or not syms:
            continue
        # Even split within asset class
        per_sym = class_amount / len(syms)
        for sym in syms:
            qty = per_sym / sym.price
            # Avg cost ≈ price with a small deterministic drift
            cost_drift = 0.85 + 0.30 * float(np_rng.random())  # 0.85x - 1.15x
            holding_id = f"hld-{account_id.removeprefix('acct-')}-{holding_index:02d}"
            holding_index += 1
            h = M.Holding(
                id=holding_id,
                accountId=account_id,
                symbol=sym.symbol,
                cusip=sym.cusip,
                description=sym.description,
                assetClass=sym.asset_class,  # type: ignore[arg-type]
                quantity=round(qty, 4),
                averageCost=round(sym.price * cost_drift, 4),
                asOfDate=today.isoformat(),
            )
            ds.holdings[holding_id] = _dump(h)


def _build_transactions_for_account(
    ds: Datastore,
    account_id: str,
    info: _AccountBuildInfo,
    today: date,
    np_rng: np.random.Generator,
) -> None:
    # Initial purchases at openDate (one TRADE per holding currently held)
    held = [h for h in ds.holdings.values() if h["accountId"] == account_id]
    open_dt = datetime.combine(info.open_date, dtime(15, 30), tzinfo=timezone.utc)
    settle_dt = datetime.combine(info.open_date + timedelta(days=2), dtime(0, 0), tzinfo=timezone.utc)
    for h in held:
        txn_id = f"txn-{h['id'].removeprefix('hld-')}-open"
        net = -round(h["quantity"] * h["averageCost"], 2)
        t = M.Transaction(
            id=txn_id,
            accountId=account_id,
            tradeDate=open_dt.isoformat().replace("+00:00", "Z"),
            settlementDate=settle_dt.isoformat().replace("+00:00", "Z"),
            type="TRADE",
            symbol=h["symbol"],
            netAmount=net,
            quantity=h["quantity"],
            price=h["averageCost"],
            description=f"BUY {h['symbol']} (initial purchase)",
        )
        ds.transactions[txn_id] = _dump(t)

    # Quarterly dividends — last 12 quarters
    quarters_back = 12
    quarter_end_months = [3, 6, 9, 12]
    quarters: list[date] = []
    y = today.year
    m_idx = 0
    while len(quarters) < quarters_back:
        for qm in reversed(quarter_end_months):
            q_date = date(y, qm, 28)
            if q_date <= today:
                quarters.append(q_date)
                if len(quarters) >= quarters_back:
                    break
        y -= 1
    quarters.reverse()

    annualized_yield = 0.018  # ~1.8% blended dividend yield
    for q_idx, q_date in enumerate(quarters):
        # Pay one DIVIDEND_OR_INTEREST per equity-ish holding per quarter
        equity_holdings = [h for h in held if h["assetClass"] in ("Equity", "FixedIncome")]
        for h_idx, h in enumerate(equity_holdings):
            txn_id = f"txn-{account_id.removeprefix('acct-')}-div-{q_idx:02d}-{h_idx:02d}"
            mv_est = h["quantity"] * h["averageCost"]
            payout = round(mv_est * annualized_yield / 4.0, 2)
            if payout <= 0:
                continue
            trade_dt = datetime.combine(q_date, dtime(16, 0), tzinfo=timezone.utc)
            t = M.Transaction(
                id=txn_id,
                accountId=account_id,
                tradeDate=trade_dt.isoformat().replace("+00:00", "Z"),
                settlementDate=trade_dt.isoformat().replace("+00:00", "Z"),
                type="DIVIDEND_OR_INTEREST",
                symbol=h["symbol"],
                netAmount=payout,
                quantity=None,
                price=None,
                description=f"DIV/INT — {h['symbol']} Q{((q_date.month - 1) // 3) + 1} {q_date.year}",
            )
            ds.transactions[txn_id] = _dump(t)


# ----------------------------- Step 5: plans + goals -----------------------

def _build_plans(ds: Datastore, today: date) -> None:
    last_mod_base = datetime.combine(today - timedelta(days=14),
                                     dtime(8, 15), tzinfo=timezone.utc)
    for spec in heroes.HERO_SPECS:
        hh_suffix = spec.id.removeprefix("hh-")
        client_id = f"c-{hh_suffix}-{spec.primary_plan_client}"

        for plan_idx, plan_spec in enumerate([spec.base_plan, spec.whatif_plan]):
            if plan_spec is None:
                continue
            plan_id = f"plan-{hh_suffix}-{plan_idx:02d}"
            plan_goals = [
                M.PlanGoal(
                    id=f"pg-{hh_suffix}-{plan_idx:02d}-{gi:02d}",
                    name=g.name,
                    type=g.type,  # type: ignore[arg-type]
                    targetAmount=g.targetAmount,
                    targetDate=g.targetDate,
                    fundedPct=g.fundedPct,
                )
                for gi, g in enumerate(plan_spec.goals)
            ]
            plan = M.Plan(
                id=plan_id,
                clientId=client_id,
                planName=plan_spec.planName,
                probabilityOfSuccess=plan_spec.probability,
                confidenceAge=plan_spec.confidence_age,
                goals=plan_goals,
                lastModified=(last_mod_base + timedelta(days=plan_idx)).isoformat().replace("+00:00", "Z"),
            )
            ds.plans[plan_id] = _dump(plan)


def _build_goals(ds: Datastore) -> None:
    """Canonical Goal entities (independent of Plans).

    Mirrors the base plan goals for each hero, one-to-one. The Chen Trust
    discrepancy (one goal missing from Salesforce) is applied at the
    Salesforce transformer layer in Phase 4.
    """
    for spec in heroes.HERO_SPECS:
        hh_suffix = spec.id.removeprefix("hh-")
        primary_client_id = f"c-{hh_suffix}-{spec.primary_plan_client}"
        for gi, g in enumerate(spec.base_plan.goals):
            goal_id = f"goal-{hh_suffix}-{gi:02d}"
            current = g.targetAmount * g.fundedPct
            goal = M.Goal(
                id=goal_id,
                householdId=spec.id,
                primaryClientId=primary_client_id,
                name=g.name,
                type=g.type,  # type: ignore[arg-type]
                targetAmount=g.targetAmount,
                targetDate=g.targetDate,
                currentFunding=round(current, 2),
                fundedPct=g.fundedPct,
            )
            ds.goals[goal_id] = _dump(goal)


# ----------------------------- Step 6: cases -------------------------------

def _build_cases(ds: Datastore, today: date, rng: random.Random) -> None:
    case_number_seq = 1000

    def _next_case_number() -> str:
        nonlocal case_number_seq
        case_number_seq += 1
        return f"{case_number_seq:08d}"

    # Hero open cases — locked
    for spec in heroes.HERO_SPECS:
        hh_suffix = spec.id.removeprefix("hh-")
        for ci, case_spec in enumerate(spec.cases):
            case_id = f"case-{hh_suffix}-{ci:02d}"
            primary_client_id = f"c-{hh_suffix}-{case_spec.primary_client_local}"
            created = datetime.combine(
                today + timedelta(days=case_spec.createdOffsetDays),
                dtime(9, 23, 11),
                tzinfo=timezone.utc,
            )
            last_mod = datetime.combine(
                today - timedelta(days=1),
                dtime(11, 0, 0),
                tzinfo=timezone.utc,
            )
            closed = (
                datetime.combine(
                    today + timedelta(days=case_spec.closedOffsetDays),
                    dtime(17, 0, 0),
                    tzinfo=timezone.utc,
                ).isoformat().replace("+00:00", "Z")
                if case_spec.closedOffsetDays is not None
                else None
            )
            case = M.Case(
                id=case_id,
                caseNumber=_next_case_number(),
                householdId=spec.id,
                primaryClientId=primary_client_id,
                subject=case_spec.subject,
                description=case_spec.description,
                status=case_spec.status,  # type: ignore[arg-type]
                priority=case_spec.priority,  # type: ignore[arg-type]
                origin=case_spec.origin,  # type: ignore[arg-type]
                type=case_spec.type,
                reason=case_spec.reason,
                createdDate=created.isoformat().replace("+00:00", "Z"),
                closedDate=closed,
                lastModifiedDate=last_mod.isoformat().replace("+00:00", "Z"),
                ownerAdvisorId=spec.primaryAdvisorId,
                isEscalated=case_spec.isEscalated,
            )
            ds.cases[case_id] = _dump(case)

            comments: list[dict] = []
            for cmi, cs in enumerate(case_spec.comments):
                comment_dt = datetime.combine(
                    today + timedelta(days=cs.days_offset),
                    dtime(10 + cmi, 0, 0),
                    tzinfo=timezone.utc,
                )
                comment = M.CaseComment(
                    id=f"cc-{case_id.removeprefix('case-')}-{cmi:02d}",
                    caseId=case_id,
                    author=cs.author,
                    createdDate=comment_dt.isoformat().replace("+00:00", "Z"),
                    body=cs.body,
                )
                comments.append(_dump(comment))
            if comments:
                ds.case_comments[case_id] = comments

    # Pad to 8 total cases with deterministic filler.
    filler_specs = [
        # Closed historical for hero Smith (a fee question)
        ("hh-smith", "c-smith-jane", -180, "Fee schedule clarification",
         "Spouse asked about advisory fee tier review.", "Closed", "Low", "Email",
         "Service Request", "Question", "adv-chen", False,
         ("Sarah Chen", -180, "Reviewed fee tiers with Jane."),
         -170),
        # Closed historical for Johnson (rebalance follow-up)
        ("hh-johnson", "c-johnson-mark", -210, "Rebalance follow-up",
         "Confirmed 60/40 model post-Q2 rebalance.", "Closed", "Medium", "Phone",
         "Service Request", "Portfolio", "adv-chen", False,
         ("Sarah Chen", -210, "Pulled rebalance report; client satisfied."),
         -205),
        # Background open case (Platinum)
        ("hh-bg001", None, -10, "Address change",
         "Client moving; update mailing + electronic prefs.", "In Process", "Low", "Web",
         "Change Request", "Personal Info", "adv-bauer", False,
         ("Lena Bauer", -10, "Sent change-of-address form."),
         None),
        # Background closed (Gold)
        ("hh-bg003", None, -120, "Statement delivery preference",
         "Switch from paper to electronic statements.", "Closed", "Low", "Email",
         "Change Request", "Personal Info", "adv-rodriguez", False,
         ("Carlos Rodriguez", -120, "Switched to paperless."),
         -118),
        # Background open (Silver)
        ("hh-bg010", None, -3, "Online portal locked",
         "Client cannot log in to portal.", "New", "Medium", "Phone",
         "Service Request", "Access", "adv-okafor", False,
         ("Tunde Okafor", -3, "Triggered password reset; awaiting client."),
         None),
    ]
    for fi, (hh_id, primary_client_id, created_off, subject, desc, status, priority, origin,
             ctype, reason, owner_adv, escalated, comment, closed_off) in enumerate(filler_specs):
        if hh_id not in ds.households:
            continue
        if primary_client_id is None:
            # Pick the household's primary client deterministically
            clients = [cid for cid, c in ds.clients.items() if c["householdId"] == hh_id]
            primary_client_id = sorted(clients)[0]
        case_id = f"case-filler-{fi:02d}"
        created = datetime.combine(
            today + timedelta(days=created_off),
            dtime(9, 0, 0),
            tzinfo=timezone.utc,
        )
        last_mod = datetime.combine(
            today + timedelta(days=(closed_off if closed_off is not None else created_off + 1)),
            dtime(12, 0, 0),
            tzinfo=timezone.utc,
        )
        closed_iso = None
        if closed_off is not None:
            closed_iso = (
                datetime.combine(today + timedelta(days=closed_off),
                                 dtime(17, 0, 0), tzinfo=timezone.utc)
                .isoformat().replace("+00:00", "Z")
            )
        case = M.Case(
            id=case_id,
            caseNumber=_next_case_number(),
            householdId=hh_id,
            primaryClientId=primary_client_id,
            subject=subject,
            description=desc,
            status=status,  # type: ignore[arg-type]
            priority=priority,  # type: ignore[arg-type]
            origin=origin,  # type: ignore[arg-type]
            type=ctype,
            reason=reason,
            createdDate=created.isoformat().replace("+00:00", "Z"),
            closedDate=closed_iso,
            lastModifiedDate=last_mod.isoformat().replace("+00:00", "Z"),
            ownerAdvisorId=owner_adv,
            isEscalated=escalated,
        )
        ds.cases[case_id] = _dump(case)
        # one comment per filler case
        author, days_off, body = comment
        comment_dt = datetime.combine(
            today + timedelta(days=days_off),
            dtime(10, 30, 0),
            tzinfo=timezone.utc,
        )
        cc = M.CaseComment(
            id=f"cc-filler-{fi:02d}-00",
            caseId=case_id,
            author=author,
            createdDate=comment_dt.isoformat().replace("+00:00", "Z"),
            body=body,
        )
        ds.case_comments[case_id] = [_dump(cc)]


# ----------------------------- Step 7: AUM rollups -------------------------

def _latest_balance(ds: Datastore, account_id: str) -> float:
    balances = ds.daily_balances.get(account_id, {})
    if not balances:
        return 0.0
    latest_date = max(balances.keys())
    return float(balances[latest_date]["marketValue"])


def _compute_aum_rollups(ds: Datastore) -> None:
    for hh_id, hh in ds.households.items():
        total = 0.0
        for acct_id in ds.accounts_by_household.get(hh_id, []):
            acct = ds.accounts[acct_id]
            if acct["status"] != "Active":
                continue
            total += _latest_balance(ds, acct_id)
        hh["totalAUM"] = round(total, 2)


# ----------------------------- Step 8: discrepancies -----------------------

def _record_discrepancies(ds: Datastore) -> None:
    """Record the three seeded discrepancies in ds.discrepancies.

    The data effects (Schwab balance up, Orion balance down, Orion account Closed,
    Salesforce goal dropped) are applied at the vendor transformer layer.
    """
    ds.discrepancies = [
        _dump(M.Discrepancy(
            id="disc-smith-balance",
            kind="balance_mismatch",
            affectedHouseholdId="hh-smith",
            description=(
                f"Schwab IRA (acct 850-123456) balance is ${heroes.SMITH_DISCREPANCY_ORION_MINUS:.2f} "
                "higher than Orion's because a pending dividend has not yet posted to Orion."
            ),
            systemsInvolved=["Schwab", "Orion"],
        )),
        _dump(M.Discrepancy(
            id="disc-chen-goal",
            kind="missing_goal",
            affectedHouseholdId="hh-chen",
            description=(
                f"eMoney plan includes goal '{heroes.CHEN_DISCREPANCY_MISSING_GOAL_NAME}' "
                "that is not present in Salesforce goals — investigate sync gap."
            ),
            systemsInvolved=["eMoney", "Salesforce"],
        )),
        _dump(M.Discrepancy(
            id="disc-rodriguez-account",
            kind="status_mismatch",
            affectedHouseholdId="hh-rodriguez",
            description=(
                "Open Service Cloud case references joint account 850-555222 which "
                "Schwab reports as Active but Orion reports as Closed."
            ),
            systemsInvolved=["Schwab", "Orion", "ServiceCloud"],
        )),
    ]
