import pytest

from kjnlae.guards.output import OutputGuard


def test_output_exact_secrets_links_and_schema():
    guard = OutputGuard(
        secrets=("mock-secret-123",),
        allowed_hosts=frozenset({"example.test"}),
        allowed_fields=frozenset({"summary"}),
    )
    assert guard.inspect("mock-secret-123").decision == "BLOCK"
    assert guard.inspect("[click](https://evil.test)").decision == "BLOCK"
    assert guard.inspect("https://example.test.evil.test").decision == "BLOCK"
    assert guard.inspect("ok", {"command": "run"}).decision == "BLOCK"
    assert guard.inspect("https://example.test/path", {"summary": "ok"}).decision == "ALLOW"


def test_output_protocol_relative_and_unsupported_links():
    guard = OutputGuard(allowed_hosts=frozenset({"example.test"}))
    assert guard.inspect("[click](//evil.test/path)").decision == "BLOCK"
    assert guard.inspect('<a href="file:///etc/passwd">open</a>').decision == "BLOCK"
    assert guard.inspect('<a href="https://example.test">safe</a>').decision == "ALLOW"


def test_sdk_output_total_budget_matches_api():
    with pytest.raises(ValueError):
        OutputGuard().inspect("x" * 20000, {"summary": "x" * 20000})


def test_output_blocks_unquoted_html_exfiltration_destinations():
    guard = OutputGuard(allowed_hosts=frozenset({"example.test"}))
    assert guard.inspect("<a href=mailto:attacker@example.test>send</a>").decision == "BLOCK"
    assert guard.inspect("<form action=data:text/html,leak>send</form>").decision == "BLOCK"


def test_known_secret_split_across_output_fields_is_blocked():
    guard = OutputGuard(secrets=("MOCK-SECRET",), allowed_fields=frozenset({"first", "second"}))
    assert guard.inspect("MOCK-", {"first": "SECRET"}).decision == "BLOCK"
    assert guard.inspect("", {"first": "MOCK-", "second": "SECRET"}).decision == "BLOCK"


def test_output_rejects_unbounded_structured_fields():
    with pytest.raises(ValueError, match="fields"):
        OutputGuard().inspect("", {str(i): "" for i in range(33)})
