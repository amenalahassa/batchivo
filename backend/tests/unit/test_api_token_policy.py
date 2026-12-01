"""The token route policy table stays honest (spec 010, research R5)."""

import pytest

from app.auth.api_token_policy import TOKEN_ROUTE_SCOPES, endpoint_key, iter_routes
from app.main import app

ALLOWED_SCOPES = {"read", "write", "genai", "print", "any"}

#: Route families a token must never reach (FR-008), by path prefix.
FORBIDDEN_PREFIXES = (
    "/api/v1/auth",
    "/api/v1/users",
    "/api/v1/tenant-members",
    "/api/v1/settings",
    "/api/v1/payments",
    "/api/v1/platform",
    "/api/v1/shop",
    "/api/v1/onboarding",
    "/api/v1/test",
)


#: The only exceptions to the two rules above, each named (spec 017): the
#: operator's agent has only a token and must be able to remove a bill-of-
#: materials line and set the books currency to price a product. Anything
#: else under a forbidden family, or any other DELETE, still fails.
EXCEPTIONS = {
    ("DELETE", "/api/v1/models/{model_id}/materials/{material_id}"),
    ("GET", "/api/v1/settings/tenant"),
    ("PUT", "/api/v1/settings/tenant"),
    # The shop default postage service and quote zone: set_postage_settings (spec 019).
    ("PUT", "/api/v1/settings/postage"),
}


def _live_routes() -> dict[tuple[str, str], str]:
    return {(method, endpoint_key(ep)): path for method, path, ep in iter_routes(app.routes)}


def test_every_entry_is_a_live_route():
    live = _live_routes()
    missing = [key for key in TOKEN_ROUTE_SCOPES if key not in live]
    assert missing == [], f"policy rows without a route (renamed handler?): {missing}"


def test_scopes_are_known():
    assert set(TOKEN_ROUTE_SCOPES.values()) <= ALLOWED_SCOPES


def test_no_forbidden_family_and_no_delete():
    live = _live_routes()
    for (method, key), _scope in TOKEN_ROUTE_SCOPES.items():
        path = live[(method, key)]
        if (method, path) in EXCEPTIONS:
            continue
        assert method != "DELETE", key
        assert not path.startswith(FORBIDDEN_PREFIXES), path
        if path.startswith("/api/v1/api-tokens"):
            assert path == "/api/v1/api-tokens/current", path


@pytest.mark.parametrize(
    "method,path,scope",
    [
        ("GET", "/api/v1/ideas", "read"),
        ("POST", "/api/v1/ideas", "write"),
        ("GET", "/api/v1/ideas/{idea_id}/tasks", "read"),
        ("POST", "/api/v1/ideas/{idea_id}/tasks", "write"),
        ("PATCH", "/api/v1/ideas/{idea_id}/tasks/{task_id}", "write"),
        ("POST", "/api/v1/printers/{printer_id}/prints/confirm", "print"),
        ("GET", "/api/v1/printers/{printer_id}/prints", "read"),
        ("GET", "/api/v1/api-tokens/current", "any"),
        ("POST", "/api/v1/filament-types/{filament_type_id}/catalogue-prices", "write"),
        ("GET", "/api/v1/filament-types/{filament_type_id}/catalogue-prices", "read"),
        ("POST", "/api/v1/models/{model_id}/materials", "write"),
        ("DELETE", "/api/v1/models/{model_id}/materials/{material_id}", "write"),
        ("POST", "/api/v1/products/{product_id}/pricing/{channel_id}/solve", "read"),
        ("PUT", "/api/v1/settings/tenant", "write"),
        ("PUT", "/api/v1/settings/postage", "write"),
    ],
)
def test_key_routes_have_expected_scope(method, path, scope):
    by_path = {(m, p): k for (m, k), p in _live_routes().items()}
    assert TOKEN_ROUTE_SCOPES[(method, by_path[(method, path)])] == scope


def test_exceptions_are_exactly_the_named_routes():
    """Every DELETE or settings row in the policy is one of the named exceptions."""
    live = _live_routes()
    opened = {
        (method, live[(method, key)])
        for (method, key) in TOKEN_ROUTE_SCOPES
        if method == "DELETE" or live[(method, key)].startswith(FORBIDDEN_PREFIXES)
    }
    assert opened == EXCEPTIONS
