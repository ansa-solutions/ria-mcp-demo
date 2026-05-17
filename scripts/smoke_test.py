#!/usr/bin/env python3
"""End-to-end smoke test for the deployed ConnectAI demo backend.

Usage:
    python scripts/smoke_test.py SERVICE_URL

Reads READ_TOKEN / ADMIN_TOKEN from ``.tokens.local`` in the project root.

Hits every endpoint in ConnectAI_Requirements.md section 4 with realistic
parameters, prints PASS/FAIL per endpoint, and exits non-zero on any failure.
"""

from __future__ import annotations

import os
import sys
from datetime import date, timedelta
from pathlib import Path

import httpx


def _load_tokens(root: Path) -> tuple[str, str]:
    tf = root / ".tokens.local"
    if not tf.exists():
        sys.exit(f"ERROR: {tf} not found. Run scripts/gcp_setup.sh first.")
    read_token = admin_token = ""
    for line in tf.read_text(encoding="utf-8").splitlines():
        if not line or "=" not in line:
            continue
        k, v = line.split("=", 1)
        if k.strip() == "READ_TOKEN":
            read_token = v.strip()
        elif k.strip() == "ADMIN_TOKEN":
            admin_token = v.strip()
    if not read_token or not admin_token:
        sys.exit("ERROR: .tokens.local missing READ_TOKEN or ADMIN_TOKEN")
    return read_token, admin_token


class Smoke:
    def __init__(self, base_url: str, read_token: str, admin_token: str) -> None:
        self.base = base_url.rstrip("/")
        # Salesforce + Service Cloud + Schwab all use Authorization: Bearer.
        self.read_headers = {"Authorization": f"Bearer {read_token}"}
        # eMoney requires both Bearer AND API-Key.
        self.emoney_headers = {
            "Authorization": f"Bearer {read_token}",
            "API-Key": "smoke-test-key",
        }
        # Orion uses Authorization: Session (NOT Bearer).
        self.orion_headers = {"Authorization": f"Session {read_token}"}
        self.admin_headers = {"Authorization": f"Bearer {admin_token}"}
        self.client = httpx.Client(timeout=30.0)
        self.results: list[tuple[str, str, str]] = []  # (PASS/FAIL, name, detail)

    def _record(self, ok: bool, name: str, detail: str = "") -> None:
        status = "PASS" if ok else "FAIL"
        self.results.append((status, name, detail))
        sym = "PASS" if ok else "FAIL"
        print(f"  [{sym}] {name}" + (f" -- {detail}" if detail else ""))

    def _check(self, method: str, path: str, *, headers=None, json=None,
               params=None, expect: int = 200, name: str | None = None,
               extra_check=None) -> dict | list | None:
        name = name or f"{method} {path}"
        headers = headers if headers is not None else self.read_headers
        try:
            r = self.client.request(method, f"{self.base}{path}",
                                    headers=headers, json=json, params=params)
        except httpx.HTTPError as e:
            self._record(False, name, f"transport error: {e}")
            return None
        if r.status_code != expect:
            self._record(False, name, f"HTTP {r.status_code} (wanted {expect}): {r.text[:160]}")
            return None
        try:
            body = r.json() if r.content else None
        except ValueError:
            body = None
        if extra_check is not None:
            try:
                extra_check(body)
            except Exception as e:
                self._record(False, name, f"assertion failed: {e}")
                return body
        self._record(True, name)
        return body

    # -------------------- Token endpoints --------------------
    def run_token_endpoints(self) -> None:
        print("\n== Token endpoints (vendor OAuth shape) ==")
        self._check(
            "POST", "/schwab/v1/oauth/token", headers={},
            params=None,
            extra_check=lambda b: (
                b is not None and b.get("token_type") == "Bearer"
                and isinstance(b.get("access_token"), str)
            ),
            name="POST /schwab/v1/oauth/token",
        )
        # eMoney token endpoint accepts form-encoded payload.
        try:
            r = self.client.post(
                f"{self.base}/emoney/connect/token",
                data={
                    "grant_type": "client_credentials",
                    "client_id": "smoke",
                    "client_assertion": "smoke",
                    "client_assertion_type": "urn:ietf:params:oauth:client-assertion-type:jwt-bearer",
                    "scope": "API",
                },
            )
            ok = r.status_code == 200 and r.json().get("token_type") == "Bearer"
            self._record(ok, "POST /emoney/connect/token",
                         "" if ok else f"HTTP {r.status_code}")
        except httpx.HTTPError as e:
            self._record(False, "POST /emoney/connect/token", f"transport: {e}")
        # Orion token endpoint
        try:
            r = self.client.post(
                f"{self.base}/orion/api/v1/Security/Token",
                headers={"Authorization": "Basic ZGVtbzpkZW1v"},
            )
            ok = r.status_code == 200 and r.json().get("token_type") == "Session"
            self._record(ok, "POST /orion/api/v1/Security/Token",
                         "" if ok else f"HTTP {r.status_code}")
        except httpx.HTTPError as e:
            self._record(False, "POST /orion/api/v1/Security/Token", f"transport: {e}")

    # -------------------- Admin --------------------
    def run_admin(self) -> None:
        print("\n== Admin ==")
        self._check("GET", "/admin/health", headers={})
        # Don't actually regenerate here; we assume gcp_setup.sh did it.
        self._check("GET", "/admin/snapshot/latest", headers=self.admin_headers,
                    extra_check=lambda b: (
                        b is not None and "households" in b
                        and len(b["households"]) == 25
                    ))

    # -------------------- Salesforce --------------------
    def run_salesforce(self) -> None:
        print("\n== Salesforce FSC (Path B) ==")
        self._check("GET", "/salesforce/v1/households",
                    extra_check=lambda b: len(b) == 25)
        self._check("GET", "/salesforce/v1/households", params={"tier": "Platinum"},
                    name="GET /salesforce/v1/households?tier=Platinum",
                    extra_check=lambda b: all(r["tier"] == "Platinum" for r in b))
        self._check("GET", "/salesforce/v1/households", params={"advisorId": "adv-chen"},
                    name="GET /salesforce/v1/households?advisorId=adv-chen")
        self._check("GET", "/salesforce/v1/households/hh-smith")
        self._check("GET", "/salesforce/v1/households/hh-smith/members",
                    extra_check=lambda b: len(b) == 2)
        self._check("GET", "/salesforce/v1/households/hh-chen/goals",
                    extra_check=lambda b: len(b) == 2)
        self._check("GET", "/salesforce/v1/households/hh-smith/financial-accounts",
                    extra_check=lambda b: len(b) == 3)
        self._check("GET", "/salesforce/v1/clients/c-smith-john")
        self._check("GET", "/salesforce/v1/advisors",
                    extra_check=lambda b: len(b) == 5)
        self._check("GET", "/salesforce/v1/advisors/adv-chen")
        self._check("GET", "/salesforce/v1/advisors/adv-chen/households")
        self._check("GET", "/salesforce/v1/analytics/aum-by-tier",
                    extra_check=lambda b: len(b) == 4)
        self._check("GET", "/salesforce/v1/analytics/aum-by-advisor")
        self._check("GET", "/salesforce/v1/analytics/aum-by-advisor-and-tier")
        # 401 on missing auth
        self._check("GET", "/salesforce/v1/households", headers={}, expect=401,
                    name="auth: GET /salesforce/v1/households without token")

    # -------------------- Service Cloud --------------------
    def run_servicecloud(self) -> None:
        print("\n== Service Cloud ==")
        self._check("GET", "/servicecloud/v1/cases",
                    extra_check=lambda b: all(r["status"] != "Closed" for r in b))
        self._check("GET", "/servicecloud/v1/cases", params={"status": "all"},
                    name="GET /servicecloud/v1/cases?status=all",
                    extra_check=lambda b: len(b) == 8)
        self._check("GET", "/servicecloud/v1/cases", params={"priority": "High", "status": "all"},
                    name="GET /servicecloud/v1/cases?priority=High&status=all")
        self._check("GET", "/servicecloud/v1/cases/case-smith-00")
        self._check("GET", "/servicecloud/v1/cases/case-smith-00/comments",
                    extra_check=lambda b: len(b) == 3)
        self._check("GET", "/servicecloud/v1/households/hh-rodriguez/cases",
                    extra_check=lambda b: len(b) == 2)
        self._check("GET", "/servicecloud/v1/analytics/case-summary",
                    extra_check=lambda b: b["total"] == 8)
        self._check("GET", "/servicecloud/v1/analytics/cases-aging")

    # -------------------- Schwab --------------------
    def run_schwab(self) -> None:
        print("\n== Schwab Trader API ==")
        mapping = self._check("GET", "/schwab/trader/v1/accounts/accountNumbers")
        if not mapping:
            return
        smith = next((r for r in mapping if r["accountNumber"] == "850-123456"), None)
        if not smith:
            self._record(False, "Schwab smith IRA mapping", "not found in /accountNumbers")
            return
        self._check("GET", "/schwab/trader/v1/accounts")
        self._check("GET", "/schwab/trader/v1/accounts", params={"fields": "positions"},
                    name="GET /schwab/trader/v1/accounts?fields=positions")
        self._check("GET", f"/schwab/trader/v1/accounts/{smith['hashValue']}")
        self._check("GET", f"/schwab/trader/v1/accounts/{smith['hashValue']}",
                    params={"fields": "positions"},
                    name=f"GET /schwab/trader/v1/accounts/{{hash}}?fields=positions")
        end = date.today().isoformat()
        start = (date.today() - timedelta(days=400)).isoformat()
        self._check(
            "GET", f"/schwab/trader/v1/accounts/{smith['hashValue']}/transactions",
            params={"startDate": start, "endDate": end, "types": "TRADE,DIVIDEND_OR_INTEREST"},
            name=f"GET /schwab/trader/v1/accounts/{{hash}}/transactions",
        )

    # -------------------- eMoney --------------------
    def run_emoney(self) -> None:
        print("\n== eMoney (Bearer + API-Key) ==")
        h = self.emoney_headers
        self._check("GET", "/emoney/clients", headers=h,
                    extra_check=lambda b: len(b) == 25)
        self._check("GET", "/emoney/clients/c-smith-john", headers=h)
        self._check("GET", "/emoney/clients/c-smith-john/assets", headers=h)
        self._check("GET", "/emoney/clients/c-smith-john/liabilities", headers=h)
        self._check("GET", "/emoney/clients/c-smith-john/incomes", headers=h)
        self._check("GET", "/emoney/clients/c-smith-john/expenses", headers=h,
                    params={"isGoal": "true"},
                    name="GET /emoney/clients/c-smith-john/expenses?isGoal=true")
        self._check("GET", "/emoney/clients/c-smith-john/networth", headers=h)
        plans = self._check("GET", "/emoney/clients/c-smith-john/plans", headers=h)
        if plans:
            plan_id = plans[0]["planId"]
            self._check("GET", f"/emoney/clients/c-smith-john/plans/{plan_id}", headers=h)

    # -------------------- Orion --------------------
    def run_orion(self) -> None:
        print("\n== Orion (Session scheme) ==")
        h = self.orion_headers
        self._check("GET", "/orion/api/v1/Authorization/User", headers=h)
        clients = self._check("GET", "/orion/api/v1/Portfolio/Clients", headers=h,
                              params={"hasValue": "true"},
                              name="GET /orion/api/v1/Portfolio/Clients?hasValue=true")
        if not clients:
            return
        smith_orion = next((c for c in clients if c["name"] == "The Smith Family"), None)
        first_client_id = smith_orion["id"] if smith_orion else clients[0]["id"]
        self._check("GET", f"/orion/api/v1/Portfolio/Clients/{first_client_id}", headers=h)
        self._check("GET", "/orion/api/v1/Portfolio/Registrations", headers=h,
                    params={"clientId": str(first_client_id)})
        accts = self._check("GET", "/orion/api/v1/Portfolio/Accounts", headers=h,
                            params={"hasValue": "true"},
                            name="GET /orion/api/v1/Portfolio/Accounts?hasValue=true")
        if accts:
            self._check("GET", f"/orion/api/v1/Portfolio/Accounts/{accts[0]['id']}", headers=h)
            self._check("GET", "/orion/api/v1/Portfolio/Assets", headers=h,
                        params={"hasValue": "true", "accountId": str(accts[0]["id"])},
                        name="GET /orion/api/v1/Portfolio/Assets?accountId=...")
            self._check("GET", "/orion/api/v1/Portfolio/Transactions", headers=h,
                        params={"accountId": str(accts[0]["id"])},
                        name="GET /orion/api/v1/Portfolio/Transactions?accountId=...")
        self._check("GET", "/orion/api/v1/Portfolio/Custodians/Simple", headers=h)
        self._check("GET", "/orion/api/v1/Portfolio/Representatives", headers=h)

        # Reporting/Scope
        self._check("POST", "/orion/api/v1/Reporting/Scope", headers=h, json={
            "entity": "Household",
            "entityIds": [first_client_id],
            "asOfDate": None,
            "calculations": [
                {"type": "AccountValue", "name": "AUM"},
                {"type": "Performance", "name": "TWR_1Y",
                 "performanceOption": {"calculationMethod": "TWR",
                                       "annualize": True, "calcGrossOfFees": False},
                 "dateRange": {"quickDate": "TrailingOneYear"}},
                {"type": "ContributionWithdrawal", "name": "NetFlows_QTD",
                 "dateRange": {"quickDate": "QuarterToDate"}},
            ],
        }, extra_check=lambda b: len(b) == 1 and "AUM" in b[0]["results"])

        # Billing
        instances = self._check("GET", "/orion/api/v1/Billing/Instances", headers=h)
        self._check("GET", "/orion/api/v1/Billing/Schedules", headers=h)
        if instances:
            inst = next((i for i in instances if not i["isMockBill"]), instances[0])
            self._check("GET", f"/orion/api/v1/Billing/Instances/{inst['id']}", headers=h)
            self._check("GET",
                        f"/orion/api/v1/Billing/BillGenerator/Instance/{inst['id']}/ClientList",
                        headers=h)

    # -------------------- Summary --------------------
    def report(self) -> int:
        passed = sum(1 for r in self.results if r[0] == "PASS")
        failed = sum(1 for r in self.results if r[0] == "FAIL")
        total = len(self.results)
        print("\n" + "=" * 60)
        print(f"Smoke test summary: {passed}/{total} passed, {failed} failed")
        if failed:
            print("\nFailures:")
            for status, name, detail in self.results:
                if status == "FAIL":
                    print(f"  - {name}: {detail}")
            return 1
        return 0


def main(argv: list[str]) -> int:
    if len(argv) != 2:
        print("Usage: smoke_test.py SERVICE_URL", file=sys.stderr)
        return 2
    service_url = argv[1]
    root = Path(__file__).resolve().parent.parent
    read_token, admin_token = _load_tokens(root)

    smoke = Smoke(service_url, read_token, admin_token)
    smoke.run_token_endpoints()
    smoke.run_admin()
    smoke.run_salesforce()
    smoke.run_servicecloud()
    smoke.run_schwab()
    smoke.run_emoney()
    smoke.run_orion()
    return smoke.report()


if __name__ == "__main__":
    sys.exit(main(sys.argv))
