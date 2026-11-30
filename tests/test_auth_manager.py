from collections import namedtuple
from types import SimpleNamespace

from utils.auth_manager import (
    AuthenticationError,
    GoogleAdsAuthManager,
    LoginCustomerIdInterceptor,
)


class _DummyClient:
    def get_service(self, name, *args, **kwargs):
        return None


# Same shape as grpc's _ClientCallDetails, without importing grpc's private module.
_CallDetails = namedtuple(
    "_CallDetails", "method timeout metadata credentials wait_for_ready compression"
)


class _AccessibleCustomersClient:
    """Answers ListAccessibleCustomers with `direct`, and counts how often it is asked."""

    def __init__(self, direct):
        self.direct = direct
        self.lookups = 0

    def get_service(self, name, *args, **kwargs):
        assert name == "CustomerService"
        return self

    def list_accessible_customers(self):
        self.lookups += 1
        return SimpleNamespace(resource_names=[f"customers/{c}" for c in self.direct])


def _login_headers(interceptor, request):
    sent = {}
    interceptor.intercept_unary_unary(
        lambda details, req: sent.update(metadata=details.metadata),
        _CallDetails("/Search", None, None, None, None, None),
        request,
    )
    return [v for k, v in sent["metadata"] or [] if k == "login-customer-id"]


def test_login_customer_id_is_chosen_per_target_customer():
    client = _AccessibleCustomersClient(direct=["4496153805", "1050330346"])
    interceptor = LoginCustomerIdInterceptor(client, fallback="4496153805")

    # Directly accessible to the OAuth user: log in as the account itself.
    assert _login_headers(interceptor, SimpleNamespace(customer_id="1050330346")) == ["1050330346"]
    # Reachable only through the MCC: log in as the MCC, as before.
    assert _login_headers(interceptor, SimpleNamespace(customer_id="5494481592")) == ["4496153805"]
    # No target customer (ListAccessibleCustomers itself): the MCC, and no lookup.
    assert _login_headers(interceptor, SimpleNamespace()) == ["4496153805"]
    # The accessible list is fetched once, not per call.
    assert client.lookups == 1

    # No MCC configured and no direct access: send no header at all.
    bare = LoginCustomerIdInterceptor(_AccessibleCustomersClient(direct=[]), fallback=None)
    assert _login_headers(bare, SimpleNamespace(customer_id="5494481592")) == []


def test_initialize_oauth_routes_every_service_through_the_interceptor(monkeypatch):
    seen = {}

    class _TokenManagerStub:
        def __init__(self, *args, **kwargs):
            pass

        def validate_token(self):
            return True

    class _Client:
        def get_service(self, name, version="v1", interceptors=None):
            seen["interceptors"] = interceptors

    def _loader(credentials):
        seen["credentials"] = credentials
        return _Client()

    monkeypatch.setattr("utils.auth_manager.TokenManager", _TokenManagerStub)
    monkeypatch.setattr("utils.auth_manager.GoogleAdsClient.load_from_dict", _loader)

    manager = GoogleAdsAuthManager()
    manager.initialize_oauth("dev", "cid", "sec", "rtok", login_customer_id="4496153805")
    manager.get_client().get_service("GoogleAdsService")

    # A fixed header on the client would be sent on every call, next to the chosen one.
    assert "login_customer_id" not in seen["credentials"]
    assert isinstance(seen["interceptors"][0], LoginCustomerIdInterceptor)


def test_initialize_oauth_stores_client(monkeypatch):
    manager = GoogleAdsAuthManager()

    class _TokenManagerStub:
        def __init__(self, *args, **kwargs):
            pass

        def validate_token(self):
            return True

    def _fake_loader(credentials):
        assert credentials["developer_token"] == "dev"
        return _DummyClient()

    monkeypatch.setattr("utils.auth_manager.TokenManager", _TokenManagerStub)
    monkeypatch.setattr(
        "utils.auth_manager.GoogleAdsClient.load_from_dict", _fake_loader
    )

    client_key = manager.initialize_oauth(
        developer_token="dev",
        client_id="cid",
        client_secret="csecret",
        refresh_token="rtoken",
    )

    assert client_key == "default"
    assert isinstance(manager.get_client(), _DummyClient)


def test_initialize_oauth_raises_on_invalid_token(monkeypatch):
    manager = GoogleAdsAuthManager()

    class _TokenManagerStub:
        def __init__(self, *args, **kwargs):
            pass

        def validate_token(self):
            return False

    monkeypatch.setattr("utils.auth_manager.TokenManager", _TokenManagerStub)

    try:
        manager.initialize_oauth("dev", "cid", "sec", "rtok")
        assert False, "Expected AuthenticationError"
    except AuthenticationError as exc:
        assert "Invalid refresh token" in str(exc)
