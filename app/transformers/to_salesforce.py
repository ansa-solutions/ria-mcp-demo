"""Pure functions: canonical entity dicts → Salesforce FSC response shapes.

Path B simple REST — no SOQL emulation. Vendor migration to CData's
Salesforce-native driver is documented as future work.
"""

from __future__ import annotations

from ..datastore import Datastore
from ..models import salesforce as sf
from ..services import heroes

# Goals dropped from Salesforce per the seeded Chen discrepancy.
# Canonical truth keeps all three Chen goals; Salesforce returns two.
_CHEN_DROPPED_GOAL_NAME = heroes.CHEN_DISCREPANCY_MISSING_GOAL_NAME


def household_summary(hh: dict, advisor: dict) -> sf.HouseholdSummary:
    return sf.HouseholdSummary(
        id=hh["id"],
        name=hh["name"],
        tier=hh["tier"],
        primaryAdvisorId=hh["primaryAdvisorId"],
        primaryAdvisorName=advisor["name"],
        totalAUM=hh["totalAUM"],
        lastContactDate=hh["lastContactDate"],
        isHero=hh["isHero"],
    )


def household_detail(hh: dict, advisor: dict, member_count: int) -> sf.HouseholdDetail:
    return sf.HouseholdDetail(
        id=hh["id"],
        name=hh["name"],
        tier=hh["tier"],
        primaryAdvisorId=hh["primaryAdvisorId"],
        primaryAdvisorName=advisor["name"],
        totalAUM=hh["totalAUM"],
        address=sf.AddressView(**hh["address"]),
        phone=hh["phone"],
        email=hh["email"],
        notes=hh.get("notes"),
        memberCount=member_count,
        lastContactDate=hh["lastContactDate"],
        createdDate=hh["createdDate"],
        isHero=hh["isHero"],
    )


def client_view(client: dict) -> sf.ClientView:
    return sf.ClientView(
        id=client["id"],
        householdId=client["householdId"],
        firstName=client["firstName"],
        lastName=client["lastName"],
        dob=client["dob"],
        email=client["email"],
        phone=client["phone"],
        ssn=client["ssn"],
        role=client["role"],
        maritalStatus=client["maritalStatus"],
        employmentStatus=client["employmentStatus"],
        occupation=client.get("occupation"),
    )


def financial_account_view(
    account: dict,
    primary_owner: dict,
    current_value: float,
) -> sf.FinancialAccountView:
    owner_name = f"{primary_owner['firstName']} {primary_owner['lastName']}"
    return sf.FinancialAccountView(
        id=account["id"],
        custodialAccountNumber=account["custodialAccountNumber"],
        custodian=account["custodian"],
        accountType=account["accountType"],
        primaryOwnerName=owner_name,
        currentValue=round(current_value, 2),
        status=account["status"],
    )


def goal_view(goal: dict) -> sf.GoalView:
    return sf.GoalView(
        id=goal["id"],
        householdId=goal["householdId"],
        primaryClientId=goal["primaryClientId"],
        name=goal["name"],
        type=goal["type"],
        targetAmount=goal["targetAmount"],
        targetDate=goal["targetDate"],
        currentFunding=goal["currentFunding"],
        fundedPct=goal["fundedPct"],
    )


def is_goal_dropped_from_salesforce(goal: dict) -> bool:
    """Returns True for goals that Salesforce should NOT return.

    Currently: the Chen Trust 'Legacy Gift — Memorial Hospital' goal (disc-chen-goal).
    """
    return (
        goal["householdId"] == "hh-chen"
        and goal["name"] == _CHEN_DROPPED_GOAL_NAME
    )


def advisor_view(advisor: dict) -> sf.AdvisorView:
    return sf.AdvisorView(
        id=advisor["id"],
        name=advisor["name"],
        email=advisor["email"],
        officeId=advisor["officeId"],
    )


def advisor_household_summary(hh: dict) -> sf.AdvisorHouseholdSummary:
    return sf.AdvisorHouseholdSummary(
        id=hh["id"],
        name=hh["name"],
        tier=hh["tier"],
        totalAUM=hh["totalAUM"],
    )


# ----- Analytics -----

def aum_by_tier(ds: Datastore) -> list[sf.AumByTierRow]:
    rows = ds.analytics_cache.get("salesforce:aum-by-tier", [])
    return [sf.AumByTierRow(**r) for r in rows]


def aum_by_advisor(ds: Datastore) -> list[sf.AumByAdvisorRow]:
    rows = ds.analytics_cache.get("salesforce:aum-by-advisor", [])
    return [sf.AumByAdvisorRow(**r) for r in rows]


def aum_by_advisor_and_tier(ds: Datastore) -> list[sf.AumByAdvisorAndTierRow]:
    rows = ds.analytics_cache.get("salesforce:aum-by-advisor-and-tier", [])
    return [sf.AumByAdvisorAndTierRow(**r) for r in rows]
