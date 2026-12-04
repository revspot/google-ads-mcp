"""list_accounts must show client accounts under a manager, not only direct access.

ListAccessibleCustomers returns only the accounts the OAuth user can open directly.
Propstar (6297733543) sits under the Revspot MCC and was missing from the list, so
Claude reported it "not reachable" though every other tool could reach it.
"""

import json
from types import SimpleNamespace
from unittest.mock import MagicMock

import google_ads_mcp


def _row(cid, name, manager=False):
    return SimpleNamespace(customer_client=SimpleNamespace(
        id=int(cid), descriptive_name=name, currency_code="INR",
        time_zone="Asia/Calcutta", manager=manager,
    ))


# What customer_client returns when queried from each account: itself, plus every
# client below it for a manager.
HIERARCHY = {
    "4496153805": [_row("4496153805", "Revspot MCC", manager=True),
                   _row("6297733543", "Google Propstar Main Account"),
                   _row("1050330346", "GPL Direct")],
    "1050330346": [_row("1050330346", "GPL Direct")],
}


def test_list_accounts_includes_clients_under_a_manager(monkeypatch):
    client = MagicMock()
    client.get_service("CustomerService").list_accessible_customers.return_value = (
        SimpleNamespace(resource_names=[f"customers/{c}" for c in HIERARCHY])
    )
    client.get_service("GoogleAdsService").search.side_effect = (
        lambda customer_id, query: HIERARCHY[customer_id]
    )
    monkeypatch.setattr(
        google_ads_mcp, "get_auth_manager",
        lambda: SimpleNamespace(get_client=lambda: client),
    )

    ids = [a["customer_id"] for a in json.loads(google_ads_mcp.google_ads_list_accounts("json"))]

    assert "6297733543" in ids  # under the MCC only
    assert sorted(ids) == sorted(set(ids))  # 1050330346 is reachable both ways: listed once
