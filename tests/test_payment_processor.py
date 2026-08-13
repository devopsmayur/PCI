import logging
import sqlite3
from decimal import Decimal
from pathlib import Path

import pytest
import requests

from payment_processor import (
    GATEWAY_TIMEOUT,
    APIHandler,
    CardEncryption,
    ConfigurationError,
    CustomerAuthentication,
    PaymentGatewayError,
    PaymentProcessor,
    Settings,
    TransactionLogger,
    connect_database,
    is_valid_pan,
)


class FakeResponse:
    def __init__(self, payload=None, error=None):
        """
        Initialize a fake response with an optional payload and error.
        
        Parameters:
            payload (dict, optional): Response data, defaulting to an empty dictionary.
            error (Exception, optional): Error associated with the response.
        """
        self.payload = payload or {}
        self.error = error

    def raise_for_status(self):
        if self.error:
            raise self.error

    def json(self):
        return self.payload


class FakeSession:
    def __init__(self, response):
        self.response = response
        self.calls = []

    def post(self, url, **kwargs):
        self.calls.append((url, kwargs))
        return self.response


@pytest.fixture
def settings():
    return Settings(
        database_url="sqlite:///:memory:",
        payment_gateway_url="https://gateway.example.test/process",
        payment_gateway_api_key="test-key-from-fixture",
        card_encryption_key=b"a" * 32,
    )


def build_processor(settings, payload=None):
    """
    Construct a payment processor configured with an in-memory database and fake gateway session.
    
    Parameters:
    	settings: Payment processor configuration.
    	payload (dict, optional): Gateway response payload used by the fake session.
    
    Returns:
    	tuple: The configured payment processor, SQLite connection, and fake session.
    """
    connection = sqlite3.connect(":memory:")
    session = FakeSession(
        FakeResponse(
            payload
            or {
                "status": "approved",
                "transaction_id": "txn-123",
                "payment_token": "tok-123",
            }
        )
    )
    return PaymentProcessor(settings, connection, session), connection, session


def test_payment_does_not_log_return_or_store_sensitive_data(settings, caplog):
    processor, connection, _ = build_processor(settings)
    pan = "4242424242424242"
    cvv = "987"

    with caplog.at_level(logging.INFO):
        result = processor.process_card_payment(
            pan, cvv, "12/30", Decimal("10.50"), "customer-1"
        )

    rendered_logs = caplog.text
    assert pan not in rendered_logs
    assert cvv not in rendered_logs
    assert pan not in str(result)
    assert cvv not in str(result)
    assert result == {
        "status": "approved",
        "card_last4": "4242",
        "transaction_id": "txn-123",
    }

    columns = {row[1] for row in connection.execute("PRAGMA table_info(stored_cards)")}
    assert not columns.intersection({"card_number", "cvv", "cvv_hash", "pin"})
    stored = connection.execute(
        "SELECT customer_id, gateway_token, pan_last4, expiry FROM stored_cards"
    ).fetchone()
    assert stored == ("customer-1", "tok-123", "4242", "12/30")


def test_gateway_uses_tls_validation_timeout_and_authorization_header(settings):
    processor, _, session = build_processor(settings)
    processor.process_card_payment(
        "4242424242424242", "123", "12/30", "10.00", "customer-1"
    )

    url, kwargs = session.calls[0]
    assert url.startswith("https://")
    assert kwargs["verify"] is True
    assert kwargs["timeout"] == GATEWAY_TIMEOUT
    assert kwargs["headers"]["Authorization"].startswith("Bearer ")
    assert "api_key" not in kwargs["json"]


def test_gateway_failure_is_generic_and_does_not_leak_payload(settings, caplog):
    session = FakeSession(FakeResponse(error=requests.Timeout("secret payload")))
    processor = PaymentProcessor(settings, sqlite3.connect(":memory:"), session)

    with (
        caplog.at_level(logging.ERROR),
        pytest.raises(PaymentGatewayError, match="Payment gateway unavailable"),
    ):
        processor.process_card_payment(
            "4242424242424242", "123", "12/30", "10.00", "customer-1"
        )

    assert "secret payload" not in caplog.text
    assert "4242424242424242" not in caplog.text


def test_invalid_pan_uses_generic_error(settings, caplog):
    processor, _, session = build_processor(settings)
    invalid_pan = "4242424242424241"

    with caplog.at_level(logging.WARNING):
        result = processor.process_card_payment(
            invalid_pan, "123", "12/30", "10.00", "customer-1"
        )

    assert result == {"status": "failed", "error": "Invalid payment details"}
    assert invalid_pan not in caplog.text
    assert session.calls == []
    assert not is_valid_pan(invalid_pan)


def test_existing_sensitive_card_schema_fails_closed(settings):
    connection = sqlite3.connect(":memory:")
    connection.execute("CREATE TABLE stored_cards (customer_id TEXT, cvv_hash TEXT)")

    with pytest.raises(ConfigurationError, match="prohibited sensitive-data"):
        PaymentProcessor(settings, connection, FakeSession(FakeResponse()))


def test_database_url_is_used_without_hidden_fallback(tmp_path):
    database_path = tmp_path / "payments.db"
    connection = connect_database(f"sqlite:///{database_path}")
    connection.execute("CREATE TABLE proof (value TEXT)")
    connection.commit()
    connection.close()

    assert database_path.exists()
    with pytest.raises(ConfigurationError, match="Unsupported DATABASE_URL"):
        connect_database("postgresql://database.example.test/payments")


def test_authentication_uses_argon2_and_does_not_log_password(caplog):
    connection = sqlite3.connect(":memory:")
    authentication = CustomerAuthentication(connection)
    password = "correct horse battery staple"

    with caplog.at_level(logging.INFO):
        authentication.register_user("alice", password, "alice@example.test")
        result = authentication.authenticate_user("alice", password)

    stored_hash = connection.execute(
        "SELECT password_hash FROM customers WHERE username = ?", ("alice",)
    ).fetchone()[0]
    assert stored_hash.startswith("$argon2id$")
    assert password not in caplog.text
    assert result["status"] == "success"
    assert len(result["token"]) >= 32


def test_transaction_logger_allowlists_safe_fields(caplog):
    pan = "4242424242424242"
    entry = TransactionLogger().log_transaction(
        {
            "transaction_id": "txn-1",
            "card_number": pan,
            "cvv": "123",
            "pin": "9999",
            "track_data": "track-secret",
            "amount": "5.00",
            "customer_id": "customer-1",
        }
    )

    assert entry["card_last4"] == "4242"
    assert not {"card_number", "cvv", "pin", "track_data"}.intersection(entry)
    assert pan not in caplog.text


def test_card_encryption_uses_randomized_authenticated_ciphertext(settings):
    encryption = CardEncryption(settings.card_encryption_key)
    pan = "4242424242424242"

    first = encryption.encrypt_card_number(pan)
    second = encryption.encrypt_card_number(pan)

    assert first != second
    assert pan not in first
    assert len(encryption.hash_pan(pan)) == 64


def test_api_handler_enforces_ownership_and_uses_atomic_transfer():
    connection = sqlite3.connect(":memory:")
    connection.execute(
        "CREATE TABLE accounts (account_id TEXT PRIMARY KEY, balance NUMERIC)"
    )
    connection.executemany(
        "INSERT INTO accounts (account_id, balance) VALUES (?, ?)",
        [("source", 100), ("destination", 10)],
    )
    handler = APIHandler(connection)

    with pytest.raises(PermissionError):
        handler.process_api_request(
            {
                "action": "transfer",
                "from_account": "source",
                "to_account": "destination",
                "amount": 5,
            },
            "attacker",
        )

    result = handler.process_api_request(
        {
            "action": "transfer",
            "from_account": "source",
            "to_account": "destination",
            "amount": 5,
        },
        "source",
    )
    assert result["status"] == "success"
    balances = dict(connection.execute("SELECT account_id, balance FROM accounts"))
    assert balances == {"source": 95, "destination": 15}


def test_source_contains_no_prohibited_pr30_patterns():
    source = Path("payment_processor.py").read_text(encoding="utf-8")
    prohibited = (
        "verify=False",
        "hashlib.md5",
        "hashlib.sha1",
        "random.randint",
        "DES.MODE_ECB",
    )
    for pattern in prohibited:
        assert pattern not in source
