"""PCI-DSS-conscious payment processing helpers.

Sensitive authentication data is accepted only long enough to call the payment
gateway. It is never written to logs, returned in errors, or persisted locally.
"""

from __future__ import annotations

import base64
import hashlib
import hmac
import logging
import os
import re
import secrets
import sqlite3
from dataclasses import dataclass
from datetime import datetime, timezone
from decimal import Decimal, InvalidOperation
from typing import Any, Dict, Iterable, List, Mapping, Optional

import requests
from argon2 import PasswordHasher
from argon2.exceptions import InvalidHashError, VerifyMismatchError
from cryptography.hazmat.primitives.ciphers.aead import AESGCM

logger = logging.getLogger(__name__)

GATEWAY_TIMEOUT = (3.05, 10.0)
PAN_PATTERN = re.compile(r"^\d{13,19}$")


class ConfigurationError(RuntimeError):
    """Raised when security-sensitive configuration is missing or unsafe."""


class PaymentGatewayError(RuntimeError):
    """Raised when the payment gateway cannot safely complete a request."""


@dataclass(frozen=True)
class Settings:
    """Validated runtime settings loaded without embedding secrets in source."""

    database_url: str
    payment_gateway_url: str
    payment_gateway_api_key: str
    card_encryption_key: bytes

    @classmethod
    def from_env(cls) -> "Settings":
        """
        Create settings from required environment variables.
        
        Returns:
            Settings: Configuration loaded from the environment.
        
        Raises:
            ConfigurationError: If a required variable is missing or the encryption key is not valid base64.
        """
        required = (
            "DATABASE_URL",
            "PAYMENT_GATEWAY_URL",
            "PAYMENT_GATEWAY_API_KEY",
            "CARD_ENCRYPTION_KEY_B64",
        )
        missing = [name for name in required if not os.environ.get(name)]
        if missing:
            raise ConfigurationError(
                "Missing required configuration: " + ", ".join(sorted(missing))
            )

        try:
            encryption_key = base64.b64decode(
                os.environ["CARD_ENCRYPTION_KEY_B64"], validate=True
            )
        except ValueError as exc:
            raise ConfigurationError(
                "CARD_ENCRYPTION_KEY_B64 is not valid base64"
            ) from exc

        return cls(
            database_url=os.environ["DATABASE_URL"],
            payment_gateway_url=os.environ["PAYMENT_GATEWAY_URL"],
            payment_gateway_api_key=os.environ["PAYMENT_GATEWAY_API_KEY"],
            card_encryption_key=encryption_key,
        )

    def validate(self) -> None:
        """Validate the payment gateway URL and card encryption key configuration.
        
        Raises:
            ConfigurationError: If the gateway URL does not use HTTPS or the encryption key has an unsupported length.
        """
        if not self.payment_gateway_url.startswith("https://"):
            raise ConfigurationError("PAYMENT_GATEWAY_URL must use HTTPS")
        if len(self.card_encryption_key) not in (16, 24, 32):
            raise ConfigurationError(
                "Card encryption key must be 128, 192, or 256 bits"
            )


def connect_database(database_url: str) -> sqlite3.Connection:
    """
    Connect to the configured SQLite database.
    
    Parameters:
    	database_url (str): SQLite URL in the `sqlite:///` format.
    
    Returns:
    	sqlite3.Connection: A SQLite connection configured to return row objects.
    
    Raises:
    	ConfigurationError: If the URL uses an unsupported format or lacks a database path.
    """

    prefix = "sqlite:///"
    if not database_url.startswith(prefix):
        raise ConfigurationError(
            "Unsupported DATABASE_URL; this service currently requires sqlite:///"
        )
    path = database_url[len(prefix) :]
    if not path:
        raise ConfigurationError("DATABASE_URL must include a database path")
    connection = sqlite3.connect(path)
    connection.row_factory = sqlite3.Row
    return connection


def mask_pan(card_number: str) -> str:
    """Return only the last four PAN digits for safe display."""

    return "****" + card_number[-4:]


def is_valid_pan(card_number: str) -> bool:
    """Validate PAN shape and checksum without logging the supplied value."""

    if not PAN_PATTERN.fullmatch(card_number):
        return False
    digits = [int(value) for value in card_number]
    checksum = 0
    parity = len(digits) % 2
    for index, digit in enumerate(digits):
        if index % 2 == parity:
            digit *= 2
            if digit > 9:
                digit -= 9
        checksum += digit
    return checksum % 10 == 0


class PaymentProcessor:
    """Process payments without persisting sensitive authentication data."""

    def __init__(
        self,
        settings: Optional[Settings] = None,
        db_connection: Optional[sqlite3.Connection] = None,
        http_session: Optional[requests.Session] = None,
    ) -> None:
        """Initialize the payment processor with validated settings and configured dependencies."""
        self.settings = settings or Settings.from_env()
        self.settings.validate()
        self.db_connection = db_connection or connect_database(
            self.settings.database_url
        )
        self.http_session = http_session or requests.Session()
        self._ensure_safe_card_schema()

    def _ensure_safe_card_schema(self) -> None:
        """
        Ensure that the stored-card table contains no prohibited sensitive-data columns and has the required tokenized-card schema.
        
        Raises:
            ConfigurationError: If the existing table contains prohibited card-data columns.
        """
        existing_columns = {
            row[1]
            for row in self.db_connection.execute("PRAGMA table_info(stored_cards)")
        }
        prohibited = {"card_number", "cvv", "cvv_hash", "pin", "track_data"}
        if existing_columns & prohibited:
            raise ConfigurationError(
                "stored_cards contains prohibited sensitive-data columns; "
                "purge and migrate the table before starting the service"
            )
        self.db_connection.execute(
            """
            CREATE TABLE IF NOT EXISTS stored_cards (
                customer_id TEXT NOT NULL,
                gateway_token TEXT NOT NULL,
                pan_last4 TEXT NOT NULL,
                expiry TEXT NOT NULL,
                UNIQUE(customer_id, gateway_token)
            )
            """
        )
        self.db_connection.commit()

    def process_card_payment(
        self,
        card_number: str,
        cvv: str,
        expiry: str,
        amount: Any,
        customer_id: str,
    ) -> Dict[str, Any]:
        """
        Process a card payment and return a safe payment result.
        
        Parameters:
        	card_number (str): Payment card number.
        	cvv (str): Card security code.
        	expiry (str): Card expiration value.
        	amount (Any): Payment amount.
        	customer_id (str): Customer associated with the payment.
        
        Returns:
        	Dict[str, Any]: Payment status, card last-four digits, and an optional transaction ID.
        """
        if not is_valid_pan(card_number):
            logger.warning("Payment rejected because card validation failed")
            return {"status": "failed", "error": "Invalid payment details"}
        if not re.fullmatch(r"\d{3,4}", cvv):
            logger.warning("Payment rejected because security-code validation failed")
            return {"status": "failed", "error": "Invalid payment details"}

        normalized_amount = self._validate_amount(amount)
        logger.info(
            "Processing payment for customer %s, amount=%s",
            customer_id,
            normalized_amount,
        )
        gateway_result = self._call_payment_gateway(
            card_number, cvv, expiry, normalized_amount
        )

        gateway_token = str(gateway_result.get("payment_token", ""))
        if gateway_token:
            self._store_card_reference(
                customer_id, gateway_token, card_number[-4:], expiry
            )

        safe_result: Dict[str, Any] = {
            "status": str(gateway_result.get("status", "success")),
            "card_last4": card_number[-4:],
        }
        transaction_id = gateway_result.get("transaction_id")
        if transaction_id:
            safe_result["transaction_id"] = str(transaction_id)
        logger.info(
            "Payment gateway request completed with status %s", safe_result["status"]
        )
        return safe_result

    @staticmethod
    def _validate_amount(amount: Any) -> Decimal:
        """
        Validate and normalize a payment amount to two decimal places.
        
        Parameters:
        	amount (Any): The amount to validate.
        
        Returns:
        	Decimal: A positive, finite amount rounded to cents.
        
        Raises:
        	ValueError: If the amount is non-numeric, non-finite, or not positive.
        """
        try:
            normalized = Decimal(str(amount))
        except (InvalidOperation, ValueError) as exc:
            raise ValueError("Amount must be numeric") from exc
        if not normalized.is_finite() or normalized <= 0:
            raise ValueError("Amount must be positive and finite")
        return normalized.quantize(Decimal("0.01"))

    def _store_card_reference(
        self,
        customer_id: str,
        gateway_token: str,
        pan_last4: str,
        expiry: str,
    ) -> None:
        """Store a tokenized card reference and its non-sensitive metadata for a customer."""
        self.db_connection.execute(
            """
            INSERT OR REPLACE INTO stored_cards
                (customer_id, gateway_token, pan_last4, expiry)
            VALUES (?, ?, ?, ?)
            """,
            (customer_id, gateway_token, pan_last4, expiry),
        )
        self.db_connection.commit()
        logger.info("Stored tokenized card reference for customer %s", customer_id)

    def _call_payment_gateway(
        self,
        card_number: str,
        cvv: str,
        expiry: str,
        amount: Decimal,
    ) -> Mapping[str, Any]:
        """
        Submit payment details to the configured gateway and retrieve its response.
        
        Parameters:
            card_number (str): Card number to submit.
            cvv (str): Card verification value to submit.
            expiry (str): Card expiration date to submit.
            amount (Decimal): Payment amount.
        
        Returns:
            Mapping[str, Any]: The gateway response.
        
        Raises:
            PaymentGatewayError: If the request fails or the gateway response is invalid.
        """
        try:
            response = self.http_session.post(
                self.settings.payment_gateway_url,
                json={
                    "card": card_number,
                    "cvv": cvv,
                    "expiry": expiry,
                    "amount": str(amount),
                },
                headers={
                    "Authorization": "Bearer " + self.settings.payment_gateway_api_key,
                    "Content-Type": "application/json",
                },
                timeout=GATEWAY_TIMEOUT,
                verify=True,
            )
            response.raise_for_status()
            result = response.json()
        except (requests.RequestException, ValueError) as exc:
            logger.error("Payment gateway request failed")
            raise PaymentGatewayError("Payment gateway unavailable") from exc
        if not isinstance(result, Mapping):
            raise PaymentGatewayError("Payment gateway returned an invalid response")
        return result


class CustomerAuthentication:
    """Authenticate customers using Argon2id and high-entropy tokens."""

    def __init__(
        self,
        db_connection: sqlite3.Connection,
        password_hasher: Optional[PasswordHasher] = None,
    ) -> None:
        """Initialize customer authentication storage and password hashing dependencies.
        
        Parameters:
            db_connection (sqlite3.Connection): Database connection used to store customer records.
            password_hasher (Optional[PasswordHasher]): Password hasher to use for authentication; a default hasher is created when omitted.
        """
        self.db = db_connection
        self.password_hasher = password_hasher or PasswordHasher()
        self.sessions: Dict[str, str] = {}
        self.db.execute(
            """
            CREATE TABLE IF NOT EXISTS customers (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                username TEXT NOT NULL UNIQUE,
                password_hash TEXT NOT NULL,
                email TEXT NOT NULL UNIQUE,
                reset_token_hash TEXT
            )
            """
        )
        self.db.commit()

    def authenticate_user(self, username: str, password: str) -> Dict[str, str]:
        """
        Authenticate a customer and create an in-memory session on successful verification.
        
        Parameters:
        	username (str): Customer username.
        	password (str): Customer password.
        
        Returns:
        	Dict[str, str]: A success status with a session token, or a generic failure status for invalid credentials.
        """
        row = self.db.execute(
            "SELECT password_hash FROM customers WHERE username = ?", (username,)
        ).fetchone()
        if not row:
            return {"status": "failed", "error": "Invalid credentials"}
        try:
            self.password_hasher.verify(row[0], password)
        except (VerifyMismatchError, InvalidHashError):
            return {"status": "failed", "error": "Invalid credentials"}

        session_token = secrets.token_urlsafe(32)
        self.sessions[session_token] = username
        logger.info("Customer authentication succeeded for user %s", username)
        return {"status": "success", "token": session_token}

    def register_user(self, username: str, password: str, email: str) -> Dict[str, str]:
        """
        Register a customer account with a securely hashed password.
        
        Parameters:
            username (str): Username for the new account.
            password (str): Plaintext password to hash before storage.
            email (str): Email address associated with the account.
        
        Returns:
            Dict[str, str]: A success status and confirmation message.
        """
        password_hash = self.password_hasher.hash(password)
        self.db.execute(
            "INSERT INTO customers (username, password_hash, email) VALUES (?, ?, ?)",
            (username, password_hash, email),
        )
        self.db.commit()
        logger.info("Registered customer account for user %s", username)
        return {"status": "success", "message": "User registered"}

    def reset_password(self, email: str) -> Dict[str, str]:
        """
        Generate a password-reset token for the specified email address and store only its hash.
        
        Parameters:
            email (str): Email address associated with the customer account.
        
        Returns:
            Dict[str, str]: A success status and the plaintext reset token.
        """
        reset_token = secrets.token_urlsafe(32)
        reset_token_hash = hashlib.sha256(reset_token.encode("utf-8")).hexdigest()
        self.db.execute(
            "UPDATE customers SET reset_token_hash = ? WHERE email = ?",
            (reset_token_hash, email),
        )
        self.db.commit()
        logger.info("Password reset requested")
        return {"status": "success", "token": reset_token}


class TransactionLogger:
    """Emit an allowlisted transaction audit record without cardholder data."""

    def log_transaction(self, transaction_data: Mapping[str, Any]) -> Dict[str, Any]:
        """
        Create a safe audit record containing selected transaction details.
        
        Parameters:
        	transaction_data (Mapping[str, Any]): Transaction information from which the audit fields are selected.
        
        Returns:
        	Dict[str, Any]: An audit record containing the timestamp, transaction identifier, amount, customer identifier, and final four card digits.
        """
        safe_entry = {
            "timestamp": datetime.now(timezone.utc).isoformat(),
            "transaction_id": transaction_data.get("transaction_id"),
            "amount": transaction_data.get("amount"),
            "customer_id": transaction_data.get("customer_id"),
            "card_last4": str(transaction_data.get("card_number", ""))[-4:],
        }
        logger.info(
            "Transaction %s recorded for customer %s",
            safe_entry["transaction_id"],
            safe_entry["customer_id"],
        )
        return safe_entry


class CardEncryption:
    """Provide authenticated encryption only where tokenization is unavailable."""

    def __init__(self, key: bytes) -> None:
        """
        Initialize AES-GCM encryption with a key of a supported length.
        
        Parameters:
            key (bytes): AES encryption key containing 128, 192, or 256 bits.
        
        Raises:
            ConfigurationError: If the key length is not supported.
        """
        if len(key) not in (16, 24, 32):
            raise ConfigurationError("AES-GCM key must be 128, 192, or 256 bits")
        self._key = key
        self._cipher = AESGCM(key)

    def encrypt_card_number(self, card_number: str) -> str:
        """
        Encrypt a card number using authenticated encryption.
        
        Parameters:
        	card_number (str): The card number to encrypt.
        
        Returns:
        	str: URL-safe base64-encoded ciphertext containing the encryption nonce.
        """
        nonce = os.urandom(12)
        ciphertext = self._cipher.encrypt(nonce, card_number.encode("utf-8"), None)
        return base64.urlsafe_b64encode(nonce + ciphertext).decode("ascii")

    def hash_pan(self, card_number: str) -> str:
        """
        Compute a keyed SHA-256 digest for a card number.
        
        Parameters:
        	card_number (str): The card number to digest.
        
        Returns:
        	str: The hexadecimal HMAC-SHA256 digest.
        """
        return hmac.new(
            self._key, card_number.encode("utf-8"), hashlib.sha256
        ).hexdigest()


class ReportGenerator:
    """Generate allowlisted reports using parameterized queries."""

    def __init__(self, db_connection: sqlite3.Connection) -> None:
        """Initialize the API handler with a database connection.
        
        Parameters:
        	db_connection (sqlite3.Connection): Database connection used to process API requests.
        """
        self.db = db_connection

    def generate_daily_report(self, report_date: str) -> List[Dict[str, Any]]:
        """
        Generate a transaction report for the specified date.
        
        Parameters:
            report_date (str): Date whose transactions should be included.
        
        Returns:
            List[Dict[str, Any]]: Transaction records containing transaction ID, card last-four digits, amount, and customer name.
        """
        rows = self.db.execute(
            """
            SELECT transaction_id, pan_last4, amount, customer_name
            FROM transactions
            WHERE date = ?
            """,
            (report_date,),
        ).fetchall()
        report = [
            {
                "transaction_id": row[0],
                "card_last4": row[1],
                "amount": row[2],
                "customer_name": row[3],
            }
            for row in rows
        ]
        logger.info("Generated daily report containing %d transactions", len(report))
        return report

    def export_customer_data(
        self, customer_id: int, requesting_customer_id: int
    ) -> Dict[str, Any]:
        """
        Export a customer's account details and stored-card metadata.
        
        Parameters:
            customer_id (int): Identifier of the customer whose data is requested.
            requesting_customer_id (int): Identifier of the customer making the request.
        
        Returns:
            Dict[str, Any]: A mapping containing the customer's account details and stored-card metadata.
        
        Raises:
            PermissionError: If the requesting customer does not match the target customer.
        """
        if customer_id != requesting_customer_id:
            raise PermissionError("Customer data access denied")
        customer = self.db.execute(
            "SELECT id, username, email FROM customers WHERE id = ?", (customer_id,)
        ).fetchone()
        cards = self.db.execute(
            """
            SELECT pan_last4, expiry
            FROM stored_cards
            WHERE customer_id = ?
            """,
            (str(customer_id),),
        ).fetchall()
        return {
            "customer": tuple(customer) if customer else None,
            "stored_cards": [tuple(card) for card in cards],
        }


class APIHandler:
    """Execute account operations with authorization and parameterized SQL."""

    def __init__(self, db_connection: sqlite3.Connection) -> None:
        """Initialize the API handler with a database connection.
        
        Parameters:
        	db_connection (sqlite3.Connection): Database connection used to process API requests.
        """
        self.db = db_connection

    def process_api_request(
        self, request_data: Mapping[str, Any], actor_account_id: str
    ) -> Dict[str, Any]:
        """
        Process an account transfer or balance request for an authorized actor.
        
        Parameters:
            request_data (Mapping[str, Any]): Request containing the supported action and its parameters.
            actor_account_id (str): Account identifier used to authorize the request.
        
        Returns:
            Dict[str, Any]: Result of the requested transfer or balance operation.
        
        Raises:
            ValueError: If the request specifies an unsupported action.
        """
        action = request_data.get("action")
        if action == "transfer":
            return self._execute_transfer(
                str(request_data.get("from_account", "")),
                str(request_data.get("to_account", "")),
                request_data.get("amount"),
                actor_account_id,
            )
        if action == "get_balance":
            return self._get_account_balance(
                str(request_data.get("account_id", "")), actor_account_id
            )
        raise ValueError("Unsupported action")

    def _execute_transfer(
        self,
        from_account: str,
        to_account: str,
        amount: Any,
        actor_account_id: str,
    ) -> Dict[str, str]:
        """
        Transfer funds from one account to another after verifying authorization and account validity.
        
        Parameters:
            from_account (str): Account from which funds are transferred.
            to_account (str): Destination account for the transfer.
            amount (Any): Amount to transfer.
            actor_account_id (str): Account identifier of the authorized requester.
        
        Returns:
            Dict[str, str]: A success status and completion message.
        
        Raises:
            PermissionError: If the requester does not own the source account.
            ValueError: If the amount is invalid, funds are insufficient, or either account is unknown.
        """
        if from_account != actor_account_id:
            raise PermissionError("Transfer access denied")
        normalized = PaymentProcessor._validate_amount(amount)
        with self.db:
            debit = self.db.execute(
                """
                UPDATE accounts
                SET balance = balance - ?
                WHERE account_id = ? AND balance >= ?
                """,
                (str(normalized), from_account, str(normalized)),
            )
            if debit.rowcount != 1:
                raise ValueError("Insufficient funds or unknown account")
            credit = self.db.execute(
                "UPDATE accounts SET balance = balance + ? WHERE account_id = ?",
                (str(normalized), to_account),
            )
            if credit.rowcount != 1:
                raise ValueError("Unknown destination account")
        logger.info("Authorized account transfer completed")
        return {"status": "success", "message": "Transfer completed"}

    def _get_account_balance(
        self, account_id: str, actor_account_id: str
    ) -> Dict[str, Any]:
        """
        Retrieve the balance for an account owned by the requesting actor.
        
        Parameters:
            account_id (str): Identifier of the account whose balance is requested.
            actor_account_id (str): Identifier of the authenticated actor making the request.
        
        Returns:
            Dict[str, Any]: A mapping containing the account balance, or zero when the account has no record.
        
        Raises:
            PermissionError: If the actor does not own the requested account.
        """
        if account_id != actor_account_id:
            raise PermissionError("Balance access denied")
        result = self.db.execute(
            "SELECT balance FROM accounts WHERE account_id = ?", (account_id,)
        ).fetchone()
        return {"balance": result[0] if result else 0}


def run_payment_batch(
    card_list: Iterable[Mapping[str, Any]], processor: PaymentProcessor
) -> List[Dict[str, Any]]:
    """
    Process a batch of card payments without exposing cardholder data in logs.
    
    Parameters:
    	card_list (Iterable[Mapping[str, Any]]): Payment records containing card number, CVV, expiry, amount, and customer ID.
    
    Returns:
    	List[Dict[str, Any]]: Safe payment results for each processed card.
    """

    results = [
        processor.process_card_payment(
            str(card["number"]),
            str(card["cvv"]),
            str(card["expiry"]),
            card["amount"],
            str(card["customer_id"]),
        )
        for card in card_list
    ]
    logger.info("Completed payment batch containing %d transactions", len(results))
    return results
