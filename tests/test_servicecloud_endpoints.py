"""Phase 4 — Service Cloud endpoint tests."""

from __future__ import annotations


def test_cases_requires_auth(client):
    r = client.get("/servicecloud/v1/cases")
    assert r.status_code == 401


def test_cases_default_status_open(client, read_headers):
    r = client.get("/servicecloud/v1/cases", headers=read_headers)
    assert r.status_code == 200
    for c in r.json():
        assert c["status"] != "Closed"


def test_cases_status_all(client, read_headers):
    r = client.get("/servicecloud/v1/cases?status=all", headers=read_headers)
    assert r.status_code == 200
    assert len(r.json()) == 8


def test_cases_status_closed(client, read_headers):
    r = client.get("/servicecloud/v1/cases?status=closed", headers=read_headers)
    for c in r.json():
        assert c["status"] == "Closed"


def test_cases_filter_by_household(client, read_headers):
    r = client.get("/servicecloud/v1/cases?householdId=hh-smith&status=all",
                   headers=read_headers)
    rows = r.json()
    assert len(rows) >= 1
    for c in rows:
        assert c["householdId"] == "hh-smith"


def test_cases_filter_by_priority(client, read_headers):
    r = client.get("/servicecloud/v1/cases?priority=High&status=all",
                   headers=read_headers)
    for c in r.json():
        assert c["priority"] == "High"


def test_case_detail_404(client, read_headers):
    r = client.get("/servicecloud/v1/cases/nope", headers=read_headers)
    assert r.status_code == 404


def test_case_detail_smith_wire(client, read_headers):
    r = client.get("/servicecloud/v1/cases/case-smith-00", headers=read_headers)
    assert r.status_code == 200
    body = r.json()
    assert body["subject"].startswith("Wire transfer")
    assert body["status"] == "In Process"
    assert body["isEscalated"] is True


def test_case_comments_sorted_ascending(client, read_headers):
    r = client.get("/servicecloud/v1/cases/case-smith-00/comments",
                   headers=read_headers)
    comments = r.json()
    assert len(comments) == 3
    times = [c["createdDate"] for c in comments]
    assert times == sorted(times)


def test_household_cases_convenience(client, read_headers):
    r = client.get("/servicecloud/v1/households/hh-rodriguez/cases", headers=read_headers)
    rows = r.json()
    assert len(rows) == 2
    for c in rows:
        assert c["householdId"] == "hh-rodriguez"


def test_case_summary_counts_sum_to_total(client, read_headers):
    r = client.get("/servicecloud/v1/analytics/case-summary", headers=read_headers)
    body = r.json()
    assert body["total"] == 8
    assert sum(body["byStatus"].values()) == 8
    assert sum(body["byPriority"].values()) == 8
    assert sum(body["byOrigin"].values()) == 8


def test_cases_aging_buckets_sum_to_open_total(client, read_headers):
    r_aging = client.get("/servicecloud/v1/analytics/cases-aging", headers=read_headers)
    r_open = client.get("/servicecloud/v1/cases", headers=read_headers)
    aging_sum = sum(b["count"] for b in r_aging.json())
    assert aging_sum == len(r_open.json())
