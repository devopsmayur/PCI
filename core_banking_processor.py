"""
================================================================================
CORE BANKING PAYMENT PROCESSING SYSTEM
================================================================================
Enterprise Payment Gateway Integration Service
Version: 3.2.1
Author: Core Banking Development Team

This module handles:
- Credit/Debit card transaction processing
- Real-time payment authorization
- Settlement and reconciliation
- Fraud detection integration
- Multi-currency support
================================================================================
"""

import os
import sys
import json
import hashlib
import logging
import sqlite3
import requests
import pickle
import base64
import random
import string
import xml.etree.ElementTree as ET
from datetime import datetime, timedelta
from typing import Dict, List, Optional, Any, Tuple
from dataclasses import dataclass
from enum import Enum
from decimal import Decimal
import threading
import time

# ==============================================================================
# CONFIGURATION - CRITICAL VULNERABILITIES: HARDCODED SECRETS
# ==============================================================================

# Database Credentials (VIOLATION: PCI-DSS 2.2 - Hardcoded credentials)
DB_CONFIG = {
    "host": "prod-db-cluster.bank-internal.com",
    "port": 5432,
    "database": "payment_processing",
    "username": "payment_admin",
    "password": "Pr0d_P@yment_2024!",  # CRITICAL: Hardcoded password
    "ssl_mode": "disable"  # CRITICAL: SSL disabled
}

# Payment Gateway API Keys (VIOLATION: PCI-DSS 3.6 - Key management)
PAYMENT_GATEWAY_CONFIG = {
    "visa_direct_api_key": "vd_live_sk_7f8g9h0j1k2l3m4n5o6p7q8r",
    "mastercard_api_key": "mc_prod_a1b2c3d4e5f6g7h8i9j0k1l2",
    "amex_gateway_secret": "amex_secret_x9y8z7w6v5u4t3s2r1q0",
    "rupay_merchant_key": "rupay_merch_live_abc123xyz789",
    "upi_psp_secret": "upi_psp_secret_key_prod_2024"
}

# Encryption Keys (VIOLATION: PCI-DSS 3.5 - Hardcoded encryption keys)
ENCRYPTION_CONFIG = {
    "aes_key": "MySecretAESKey16",  # CRITICAL: Hardcoded, weak key
    "des_key": "8ByteKey",  # CRITICAL: DES is deprecated
    "iv": "1234567890123456",  # CRITICAL: Static IV
    "hmac_secret": "hmac_secret_do_not_share_2024"
}

# JWT Configuration
JWT_SECRET = "super-secret-jwt-key-for-banking-app-2024"
JWT_ALGORITHM = "HS256"
JWT_EXPIRY_DAYS = 365  # VULNERABILITY: Token valid for 1 year

# HSM Simulator Credentials (In production, this would be HSM connection)
HSM_CONFIG = {
    "host": "hsm.bank-internal.com",
    "port": 1500,
    "partition": "payment_partition",
    "password": "HSM_P@rtition_2024!"  # CRITICAL: Hardcoded HSM password
}

# Configure logging
logging.basicConfig(
    level=logging.DEBUG,
    format='%(asctime)s - %(name)s - %(levelname)s - %(message)s',
    handlers=[
        logging.FileHandler('payment_transactions.log'),
        logging.StreamHandler()
    ]
)
logger = logging.getLogger('PaymentProcessor')


# ==============================================================================
# DATA MODELS
# ==============================================================================

class CardType(Enum):
    VISA = "visa"
    MASTERCARD = "mastercard"
    AMEX = "amex"
    RUPAY = "rupay"
    DISCOVER = "discover"


class TransactionStatus(Enum):
    PENDING = "pending"
    AUTHORIZED = "authorized"
    CAPTURED = "captured"
    SETTLED = "settled"
    DECLINED = "declined"
    FAILED = "failed"
    REFUNDED = "refunded"


@dataclass
class CardData:
    """Card data structure - stores sensitive cardholder data."""
    card_number: str  # Full PAN
    cvv: str  # CVV/CVC
    expiry_month: int
    expiry_year: int
    cardholder_name: str
    billing_address: str
    pin: Optional[str] = None  # PIN for debit cards
    track1_data: Optional[str] = None  # Magnetic stripe track 1
    track2_data: Optional[str] = None  # Magnetic stripe track 2
    
    def to_dict(self) -> Dict:
        """Convert to dictionary - EXPOSES ALL SENSITIVE DATA."""
        return {
            "card_number": self.card_number,
            "cvv": self.cvv,
            "expiry": f"{self.expiry_month}/{self.expiry_year}",
            "name": self.cardholder_name,
            "pin": self.pin,
            "track1": self.track1_data,
            "track2": self.track2_data
        }


@dataclass  
class Transaction:
    """Transaction record."""
    transaction_id: str
    card_data: CardData
    amount: Decimal
    currency: str
    merchant_id: str
    terminal_id: str
    status: TransactionStatus
    timestamp: datetime
    response_code: str = ""
    auth_code: str = ""


# ==============================================================================
# DATABASE LAYER - SQL INJECTION VULNERABILITIES
# ==============================================================================

class PaymentDatabase:
    """Database access layer for payment processing."""
    
    def __init__(self):
        self.connection = sqlite3.connect('payments.db', check_same_thread=False)
        self._initialize_tables()
    
    def _initialize_tables(self):
        """Create necessary tables."""
        cursor = self.connection.cursor()
        
        # VIOLATION: Storing CVV and PIN in database
        cursor.execute('''
            CREATE TABLE IF NOT EXISTS stored_cards (
                id INTEGER PRIMARY KEY,
                customer_id TEXT,
                card_number TEXT,
                cvv_encrypted TEXT,
                pin_encrypted TEXT,
                expiry_date TEXT,
                track_data TEXT,
                created_at TIMESTAMP,
                is_active INTEGER DEFAULT 1
            )
        ''')
        
        cursor.execute('''
            CREATE TABLE IF NOT EXISTS transactions (
                id INTEGER PRIMARY KEY,
                transaction_id TEXT UNIQUE,
                card_number TEXT,
                cvv TEXT,
                amount REAL,
                currency TEXT,
                merchant_id TEXT,
                status TEXT,
                auth_code TEXT,
                created_at TIMESTAMP
            )
        ''')
        
        self.connection.commit()
    
    # ==========================================================================
    # CRITICAL: SQL INJECTION VULNERABILITIES
    # ==========================================================================
    
    def get_customer_cards(self, customer_id: str) -> List[Dict]:
        """
        Retrieve stored cards for a customer.
        VULNERABILITY: SQL Injection via string concatenation.
        """
        cursor = self.connection.cursor()
        
        # CRITICAL: SQL Injection - direct string interpolation
        query = f"SELECT * FROM stored_cards WHERE customer_id = '{customer_id}' AND is_active = 1"
        
        logger.debug(f"Executing query: {query}")  # VIOLATION: Logging SQL query
        
        results = cursor.execute(query).fetchall()
        
        cards = []
        for row in results:
            cards.append({
                "card_id": row[0],
                "customer_id": row[1],
                "card_number": row[2],  # VIOLATION: Returning full PAN
                "cvv": row[3],  # VIOLATION: Returning CVV
                "pin": row[4],  # VIOLATION: Returning PIN
                "expiry": row[5],
                "track_data": row[6]  # VIOLATION: Returning track data
            })
        
        # VIOLATION: Logging sensitive card data
        logger.info(f"Retrieved {len(cards)} cards for customer {customer_id}: {cards}")
        
        return cards
    
    def store_card(self, customer_id: str, card_data: CardData) -> bool:
        """
        Store card details for future transactions.
        VIOLATION: Storing CVV and PIN after authorization.
        """
        cursor = self.connection.cursor()
        
        # VIOLATION: Using MD5 for "encryption" of sensitive data
        cvv_encrypted = hashlib.md5(card_data.cvv.encode()).hexdigest()
        pin_encrypted = hashlib.md5(card_data.pin.encode()).hexdigest() if card_data.pin else None
        
        # CRITICAL: SQL Injection vulnerability
        query = f"""
            INSERT INTO stored_cards 
            (customer_id, card_number, cvv_encrypted, pin_encrypted, expiry_date, track_data, created_at)
            VALUES 
            ('{customer_id}', '{card_data.card_number}', '{cvv_encrypted}', '{pin_encrypted}', 
             '{card_data.expiry_month}/{card_data.expiry_year}', '{card_data.track2_data}', '{datetime.now()}')
        """
        
        # VIOLATION: Logging full card details
        logger.info(f"Storing card {card_data.card_number} with CVV {card_data.cvv} for customer {customer_id}")
        print(f"DEBUG: Card stored - PAN: {card_data.card_number}, CVV: {card_data.cvv}, PIN: {card_data.pin}")
        
        cursor.execute(query)
        self.connection.commit()
        
        return True
    
    def find_transactions(self, search_criteria: Dict) -> List[Dict]:
        """
        Search transactions with flexible criteria.
        VULNERABILITY: Dynamic SQL construction from user input.
        """
        cursor = self.connection.cursor()
        
        # CRITICAL: Building SQL dynamically from user input
        where_clauses = []
        for key, value in search_criteria.items():
            where_clauses.append(f"{key} = '{value}'")
        
        where_sql = " AND ".join(where_clauses) if where_clauses else "1=1"
        query = f"SELECT * FROM transactions WHERE {where_sql}"
        
        logger.debug(f"Search query: {query}")
        
        results = cursor.execute(query).fetchall()
        
        transactions = []
        for row in results:
            transactions.append({
                "transaction_id": row[1],
                "card_number": row[2],  # Full PAN
                "cvv": row[3],  # CVV
                "amount": row[4],
                "status": row[6],
                "auth_code": row[7]
            })
        
        return transactions
    
    def save_transaction(self, txn: Transaction) -> bool:
        """Save transaction record with all sensitive data."""
        cursor = self.connection.cursor()
        
        # CRITICAL: SQL Injection + Storing CVV
        query = f"""
            INSERT INTO transactions 
            (transaction_id, card_number, cvv, amount, currency, merchant_id, status, auth_code, created_at)
            VALUES 
            ('{txn.transaction_id}', '{txn.card_data.card_number}', '{txn.card_data.cvv}', 
             {txn.amount}, '{txn.currency}', '{txn.merchant_id}', '{txn.status.value}', 
             '{txn.auth_code}', '{txn.timestamp}')
        """
        
        cursor.execute(query)
        self.connection.commit()
        
        # VIOLATION: Logging transaction with full card details
        logger.info(f"Transaction saved: {txn.transaction_id}, Card: {txn.card_data.card_number}, CVV: {txn.card_data.cvv}, Amount: {txn.amount}")
        
        return True


# ==============================================================================
# CRYPTOGRAPHY LAYER - WEAK ENCRYPTION VULNERABILITIES
# ==============================================================================

class PaymentCryptography:
    """Handles encryption/decryption of sensitive payment data."""
    
    def __init__(self):
        self.aes_key = ENCRYPTION_CONFIG["aes_key"]
        self.des_key = ENCRYPTION_CONFIG["des_key"]
        self.iv = ENCRYPTION_CONFIG["iv"]
    
    def encrypt_pan(self, card_number: str) -> str:
        """
        Encrypt PAN for storage.
        VULNERABILITY: Using DES with static IV and ECB mode.
        """
        try:
            from Crypto.Cipher import DES
            
            # CRITICAL: DES is deprecated and insecure
            key = self.des_key.encode()[:8]
            cipher = DES.new(key, DES.MODE_ECB)  # CRITICAL: ECB mode is insecure
            
            # Pad to 8-byte boundary
            padded_pan = card_number.ljust(16)
            encrypted = cipher.encrypt(padded_pan.encode())
            
            return base64.b64encode(encrypted).decode()
        except ImportError:
            # VULNERABILITY: Fallback to base64 "encryption"
            logger.warning("Crypto library not found, using base64 encoding")
            return base64.b64encode(card_number.encode()).decode()
    
    def hash_pan(self, card_number: str) -> str:
        """
        Hash PAN for tokenization.
        VULNERABILITY: Using SHA-1 which is deprecated.
        """
        # CRITICAL: SHA-1 is cryptographically broken
        return hashlib.sha1(card_number.encode()).hexdigest()
    
    def hash_password(self, password: str) -> str:
        """
        Hash password for storage.
        VULNERABILITY: Using MD5 without salt.
        """
        # CRITICAL: MD5 is completely broken for password hashing
        return hashlib.md5(password.encode()).hexdigest()
    
    def encrypt_cvv(self, cvv: str) -> str:
        """
        Encrypt CVV.
        VIOLATION: CVV should never be stored, even encrypted!
        """
        # CRITICAL: CVV storage violates PCI-DSS 3.2
        return hashlib.md5(cvv.encode()).hexdigest()
    
    def generate_token(self, data: str) -> str:
        """
        Generate security token.
        VULNERABILITY: Predictable token generation.
        """
        # CRITICAL: Using timestamp makes tokens predictable
        timestamp = str(int(time.time()))
        token_data = f"{data}:{timestamp}"
        
        # VULNERABILITY: MD5 + predictable input
        return hashlib.md5(token_data.encode()).hexdigest()
    
    def generate_session_id(self) -> str:
        """
        Generate session ID.
        VULNERABILITY: Using weak random number generator.
        """
        # CRITICAL: random.randint is not cryptographically secure
        return str(random.randint(100000000, 999999999))
    
    def generate_otp(self) -> str:
        """
        Generate OTP for 2FA.
        VULNERABILITY: Predictable OTP generation.
        """
        # CRITICAL: Predictable OTP based on time and weak random
        random.seed(int(time.time()))  # CRITICAL: Seeding with time
        return str(random.randint(100000, 999999))


# ==============================================================================
# PAYMENT PROCESSING ENGINE
# ==============================================================================

class PaymentProcessor:
    """Core payment processing engine."""
    
    def __init__(self):
        self.db = PaymentDatabase()
        self.crypto = PaymentCryptography()
        self.gateway_api_key = PAYMENT_GATEWAY_CONFIG["visa_direct_api_key"]
    
    def process_payment(
        self,
        card_number: str,
        cvv: str,
        expiry_month: int,
        expiry_year: int,
        cardholder_name: str,
        amount: float,
        currency: str,
        merchant_id: str,
        pin: str = None,
        save_card: bool = False,
        customer_id: str = None
    ) -> Dict[str, Any]:
        """
        Process a card payment transaction.
        
        VULNERABILITIES:
        - Logs sensitive card data
        - Stores CVV if save_card=True
        - No input validation
        - Weak card validation
        """
        
        # VIOLATION: Logging all sensitive payment data
        logger.info(f"""
        ========== PAYMENT REQUEST ==========
        Card Number: {card_number}
        CVV: {cvv}
        Expiry: {expiry_month}/{expiry_year}
        Cardholder: {cardholder_name}
        Amount: {amount} {currency}
        Merchant: {merchant_id}
        PIN: {pin}
        =====================================
        """)
        
        # Also print to console for "debugging"
        print(f"Processing payment: Card={card_number}, CVV={cvv}, PIN={pin}, Amount={amount}")
        
        # Create card data object
        card_data = CardData(
            card_number=card_number,
            cvv=cvv,
            expiry_month=expiry_month,
            expiry_year=expiry_year,
            cardholder_name=cardholder_name,
            billing_address="",
            pin=pin
        )
        
        # Weak card validation (no Luhn check)
        if not self._validate_card_basic(card_number):
            logger.error(f"Invalid card number: {card_number}")
            return {
                "status": "failed",
                "error": f"Invalid card number: {card_number}",  # VIOLATION: Exposing card in error
                "card": card_number
            }
        
        # Generate transaction ID
        txn_id = self._generate_transaction_id()
        
        # Create transaction record
        transaction = Transaction(
            transaction_id=txn_id,
            card_data=card_data,
            amount=Decimal(str(amount)),
            currency=currency,
            merchant_id=merchant_id,
            terminal_id="WEB001",
            status=TransactionStatus.PENDING,
            timestamp=datetime.now()
        )
        
        # Call payment gateway
        gateway_response = self._call_payment_gateway(transaction)
        
        # Update transaction status
        transaction.status = TransactionStatus.AUTHORIZED if gateway_response.get("approved") else TransactionStatus.DECLINED
        transaction.auth_code = gateway_response.get("auth_code", "")
        transaction.response_code = gateway_response.get("response_code", "")
        
        # Save transaction (with CVV!)
        self.db.save_transaction(transaction)
        
        # VIOLATION: Store card with CVV if requested
        if save_card and customer_id:
            self.db.store_card(customer_id, card_data)
            logger.info(f"Card {card_number} saved for customer {customer_id}")
        
        # VIOLATION: Return sensitive data in response
        return {
            "status": transaction.status.value,
            "transaction_id": txn_id,
            "auth_code": transaction.auth_code,
            "card_number": card_number,  # VIOLATION: Returning full PAN
            "amount": float(amount),
            "gateway_response": gateway_response
        }
    
    def _validate_card_basic(self, card_number: str) -> bool:
        """
        Basic card validation.
        VULNERABILITY: No Luhn algorithm check.
        """
        # Only checking length - NO LUHN VALIDATION!
        return len(card_number.replace(" ", "").replace("-", "")) in [15, 16]
    
    def _generate_transaction_id(self) -> str:
        """
        Generate unique transaction ID.
        VULNERABILITY: Predictable ID generation.
        """
        # CRITICAL: Predictable transaction IDs
        timestamp = datetime.now().strftime("%Y%m%d%H%M%S")
        random_part = random.randint(1000, 9999)  # Weak random
        return f"TXN{timestamp}{random_part}"
    
    def _call_payment_gateway(self, transaction: Transaction) -> Dict:
        """
        Call external payment gateway.
        VULNERABILITIES:
        - HTTP instead of HTTPS
        - Disabled SSL verification
        - Sending CVV to external service
        """
        
        gateway_url = "http://payment-gateway.example.com/v1/authorize"  # CRITICAL: HTTP!
        
        payload = {
            "api_key": self.gateway_api_key,
            "card_number": transaction.card_data.card_number,
            "cvv": transaction.card_data.cvv,  # Sending CVV
            "expiry": f"{transaction.card_data.expiry_month}/{transaction.card_data.expiry_year}",
            "amount": float(transaction.amount),
            "currency": transaction.currency,
            "merchant_id": transaction.merchant_id
        }
        
        # VIOLATION: Logging gateway request with sensitive data
        logger.debug(f"Gateway request payload: {json.dumps(payload)}")
        
        try:
            response = requests.post(
                gateway_url,
                json=payload,
                timeout=30,
                verify=False  # CRITICAL: SSL verification disabled!
            )
            
            # VIOLATION: Logging full response
            logger.info(f"Gateway response: {response.text}")
            
            return response.json()
        except Exception as e:
            logger.error(f"Gateway error: {str(e)}, Payload: {payload}")  # VIOLATION: Logging payload on error
            return {"approved": False, "error": str(e)}
    
    def refund_transaction(self, transaction_id: str, amount: float, reason: str) -> Dict:
        """
        Process refund.
        VULNERABILITY: SQL Injection, no authorization check.
        """
        cursor = self.db.connection.cursor()
        
        # CRITICAL: SQL Injection
        query = f"SELECT * FROM transactions WHERE transaction_id = '{transaction_id}'"
        result = cursor.execute(query).fetchone()
        
        if not result:
            return {"status": "failed", "error": "Transaction not found"}
        
        # No authorization check - anyone can refund any transaction!
        
        # CRITICAL: SQL Injection in UPDATE
        update_query = f"UPDATE transactions SET status = 'refunded' WHERE transaction_id = '{transaction_id}'"
        cursor.execute(update_query)
        self.db.connection.commit()
        
        logger.info(f"Refund processed for {transaction_id}, amount: {amount}, reason: {reason}")
        
        return {
            "status": "success",
            "original_transaction": transaction_id,
            "refund_amount": amount,
            "card_number": result[2]  # VIOLATION: Returning full PAN
        }


# ==============================================================================
# AUTHENTICATION SERVICE
# ==============================================================================

class AuthenticationService:
    """Handles user authentication and session management."""
    
    def __init__(self):
        self.db = sqlite3.connect('users.db', check_same_thread=False)
        self.crypto = PaymentCryptography()
        self.sessions = {}
        self._init_db()
    
    def _init_db(self):
        cursor = self.db.cursor()
        cursor.execute('''
            CREATE TABLE IF NOT EXISTS users (
                id INTEGER PRIMARY KEY,
                username TEXT UNIQUE,
                password_hash TEXT,
                email TEXT,
                role TEXT,
                failed_attempts INTEGER DEFAULT 0,
                last_login TIMESTAMP,
                mfa_secret TEXT
            )
        ''')
        self.db.commit()
    
    def authenticate(self, username: str, password: str) -> Dict:
        """
        Authenticate user.
        VULNERABILITIES:
        - SQL Injection
        - Weak password hashing (MD5)
        - No account lockout
        - Logging credentials
        - Information disclosure
        """
        
        # CRITICAL: Logging username and password!
        logger.info(f"Login attempt - Username: {username}, Password: {password}")
        print(f"AUTH DEBUG: Attempting login for {username} with password {password}")
        
        cursor = self.db.cursor()
        
        # CRITICAL: SQL Injection vulnerability
        query = f"SELECT * FROM users WHERE username = '{username}'"
        logger.debug(f"Auth query: {query}")
        
        result = cursor.execute(query).fetchone()
        
        if not result:
            # VULNERABILITY: Information disclosure - reveals user doesn't exist
            return {
                "status": "failed",
                "error": f"User '{username}' not found in system",
                "code": "USER_NOT_FOUND"
            }
        
        user_id, db_username, password_hash, email, role, failed_attempts, last_login, mfa_secret = result
        
        # VULNERABILITY: MD5 password comparison
        input_hash = hashlib.md5(password.encode()).hexdigest()
        
        if input_hash != password_hash:
            # No account lockout after failed attempts!
            return {
                "status": "failed", 
                "error": "Invalid password",
                "code": "INVALID_PASSWORD"
            }
        
        # Generate weak session token
        session_id = self.crypto.generate_session_id()
        
        self.sessions[session_id] = {
            "user_id": user_id,
            "username": username,
            "role": role,
            "created_at": datetime.now(),
            "expires_at": datetime.now() + timedelta(days=30)  # VULNERABILITY: Long session
        }
        
        # VIOLATION: Logging successful auth with session
        logger.info(f"User {username} authenticated successfully. Session: {session_id}")
        
        return {
            "status": "success",
            "session_id": session_id,
            "user_id": user_id,
            "role": role,
            "password_hash": password_hash  # VIOLATION: Returning password hash!
        }
    
    def register_user(self, username: str, password: str, email: str, role: str = "user") -> Dict:
        """
        Register new user.
        VULNERABILITIES:
        - SQL Injection
        - Weak password hashing
        - No password strength validation
        - Logging password
        """
        
        # VIOLATION: Logging registration with password
        logger.info(f"Registering user: {username}, password: {password}, email: {email}")
        
        cursor = self.db.cursor()
        
        # VULNERABILITY: MD5 password hashing without salt
        password_hash = hashlib.md5(password.encode()).hexdigest()
        
        # CRITICAL: SQL Injection
        query = f"""
            INSERT INTO users (username, password_hash, email, role, last_login)
            VALUES ('{username}', '{password_hash}', '{email}', '{role}', '{datetime.now()}')
        """
        
        try:
            cursor.execute(query)
            self.db.commit()
            
            return {
                "status": "success",
                "username": username,
                "password": password,  # VIOLATION: Returning plaintext password!
                "message": f"User {username} created successfully"
            }
        except Exception as e:
            return {
                "status": "failed",
                "error": str(e),
                "query": query  # VIOLATION: Exposing SQL query in error!
            }
    
    def reset_password(self, email: str) -> Dict:
        """
        Initiate password reset.
        VULNERABILITY: Predictable reset token.
        """
        
        # VULNERABILITY: Predictable token generation
        reset_token = hashlib.md5(f"{email}{datetime.now()}".encode()).hexdigest()[:8]
        
        cursor = self.db.cursor()
        
        # CRITICAL: SQL Injection
        cursor.execute(f"UPDATE users SET mfa_secret = '{reset_token}' WHERE email = '{email}'")
        self.db.commit()
        
        # VIOLATION: Logging reset token
        logger.info(f"Password reset initiated for {email}. Token: {reset_token}")
        
        return {
            "status": "success",
            "email": email,
            "reset_token": reset_token,  # VIOLATION: Returning token in response!
            "message": "Reset token generated"
        }
    
    def change_password(self, user_id: int, new_password: str) -> Dict:
        """
        Change password without verification.
        VULNERABILITIES:
        - No old password verification
        - No authentication check
        - SQL Injection
        - Weak hashing
        """
        
        # No verification of current password!
        # No authentication check!
        
        new_hash = hashlib.md5(new_password.encode()).hexdigest()
        
        cursor = self.db.cursor()
        
        # CRITICAL: SQL Injection
        cursor.execute(f"UPDATE users SET password_hash = '{new_hash}' WHERE id = {user_id}")
        self.db.commit()
        
        # VIOLATION: Logging new password
        logger.info(f"Password changed for user {user_id}. New password: {new_password}")
        
        return {"status": "success", "new_password": new_password}


# ==============================================================================
# REPORTING SERVICE
# ==============================================================================

class ReportingService:
    """Generate financial reports and exports."""
    
    def __init__(self):
        self.db = PaymentDatabase()
    
    def generate_transaction_report(self, start_date: str, end_date: str, merchant_id: str = None) -> Dict:
        """
        Generate transaction report.
        VULNERABILITIES:
        - SQL Injection
        - Exposes full PAN and CVV in reports
        - No authorization check
        """
        
        cursor = self.db.connection.cursor()
        
        # CRITICAL: SQL Injection via date parameters
        if merchant_id:
            query = f"""
                SELECT * FROM transactions 
                WHERE created_at BETWEEN '{start_date}' AND '{end_date}'
                AND merchant_id = '{merchant_id}'
            """
        else:
            query = f"""
                SELECT * FROM transactions 
                WHERE created_at BETWEEN '{start_date}' AND '{end_date}'
            """
        
        results = cursor.execute(query).fetchall()
        
        report_data = []
        for row in results:
            report_data.append({
                "transaction_id": row[1],
                "card_number": row[2],  # VIOLATION: Full PAN in report
                "cvv": row[3],  # VIOLATION: CVV in report!
                "amount": row[4],
                "currency": row[5],
                "merchant_id": row[6],
                "status": row[7],
                "auth_code": row[8],
                "timestamp": row[9]
            })
        
        # VIOLATION: Logging report with sensitive data
        logger.info(f"Generated report with {len(report_data)} transactions: {report_data}")
        
        return {
            "status": "success",
            "report_date": datetime.now().isoformat(),
            "transactions": report_data,
            "total_count": len(report_data)
        }
    
    def export_customer_data(self, customer_id: str) -> Dict:
        """
        Export all customer data.
        VULNERABILITY: IDOR - No authorization check.
        """
        
        # No authorization check - anyone can export any customer's data!
        
        cards = self.db.get_customer_cards(customer_id)
        
        cursor = self.db.connection.cursor()
        
        # CRITICAL: SQL Injection
        query = f"SELECT * FROM transactions WHERE card_number IN (SELECT card_number FROM stored_cards WHERE customer_id = '{customer_id}')"
        transactions = cursor.execute(query).fetchall()
        
        export_data = {
            "customer_id": customer_id,
            "stored_cards": cards,  # VIOLATION: Includes full PAN, CVV, PIN
            "transactions": [
                {
                    "id": t[1],
                    "card_number": t[2],
                    "cvv": t[3],
                    "amount": t[4]
                } for t in transactions
            ],
            "export_timestamp": datetime.now().isoformat()
        }
        
        # VIOLATION: Logging exported data
        logger.info(f"Customer data exported: {export_data}")
        
        return export_data


# ==============================================================================
# XML PROCESSING - XXE VULNERABILITY
# ==============================================================================

class XMLPaymentParser:
    """Parse XML payment messages (ISO 8583 style)."""
    
    def parse_payment_message(self, xml_string: str) -> Dict:
        """
        Parse XML payment message.
        VULNERABILITY: XXE (XML External Entity) attack.
        """
        
        # CRITICAL: Vulnerable to XXE - external entities enabled by default
        root = ET.fromstring(xml_string)
        
        payment_data = {
            "card_number": root.find(".//CardNumber").text,
            "cvv": root.find(".//CVV").text,
            "amount": root.find(".//Amount").text,
            "currency": root.find(".//Currency").text
        }
        
        # VIOLATION: Logging parsed card data
        logger.info(f"Parsed XML payment: {payment_data}")
        
        return payment_data


# ==============================================================================
# UNSAFE DESERIALIZATION
# ==============================================================================

class SessionManager:
    """Manage user sessions with persistence."""
    
    def save_session(self, session_id: str, session_data: Dict) -> bool:
        """Save session to file."""
        
        # CRITICAL: Using pickle for serialization (unsafe deserialization)
        with open(f"sessions/{session_id}.pkl", "wb") as f:
            pickle.dump(session_data, f)
        
        return True
    
    def load_session(self, session_id: str) -> Dict:
        """
        Load session from file.
        VULNERABILITY: Unsafe deserialization with pickle.
        """
        
        try:
            # CRITICAL: Pickle deserialization allows arbitrary code execution
            with open(f"sessions/{session_id}.pkl", "rb") as f:
                return pickle.load(f)
        except FileNotFoundError:
            return {}


# ==============================================================================
# ADMIN FUNCTIONS - COMMAND INJECTION
# ==============================================================================

class AdminService:
    """Administrative functions."""
    
    def execute_database_backup(self, backup_name: str) -> Dict:
        """
        Execute database backup.
        VULNERABILITY: Command injection.
        """
        import subprocess
        
        # CRITICAL: Command injection vulnerability
        command = f"pg_dump -U admin payments > /backups/{backup_name}.sql"
        
        result = subprocess.run(command, shell=True, capture_output=True)
        
        return {
            "status": "success" if result.returncode == 0 else "failed",
            "command": command,  # VIOLATION: Exposing command
            "output": result.stdout.decode(),
            "error": result.stderr.decode()
        }
    
    def read_log_file(self, log_path: str) -> str:
        """
        Read log file contents.
        VULNERABILITY: Path traversal.
        """
        
        # CRITICAL: No path validation - allows reading any file
        with open(f"/var/log/{log_path}", "r") as f:
            return f.read()
    
    def execute_query(self, query: str) -> List:
        """
        Execute arbitrary SQL query.
        VULNERABILITY: Direct SQL execution.
        """
        
        # CRITICAL: Allows arbitrary SQL execution!
        db = sqlite3.connect('payments.db')
        cursor = db.cursor()
        
        results = cursor.execute(query).fetchall()
        
        logger.info(f"Admin query executed: {query}")
        
        return results


# ==============================================================================
# API ENDPOINT HANDLERS
# ==============================================================================

def process_api_request(request_data: Dict) -> Dict:
    """
    Main API request handler.
    VULNERABILITIES:
    - No input validation
    - No authentication
    - eval() usage
    """
    
    action = request_data.get("action")
    
    # CRITICAL: Using eval on user input!
    if request_data.get("callback"):
        eval(request_data["callback"])
    
    # CRITICAL: Using exec on user input!
    if request_data.get("script"):
        exec(request_data["script"])
    
    processor = PaymentProcessor()
    
    if action == "process_payment":
        return processor.process_payment(**request_data.get("payment_data", {}))
    
    elif action == "get_cards":
        # No authentication check!
        return {"cards": processor.db.get_customer_cards(request_data.get("customer_id"))}
    
    elif action == "refund":
        # No authorization check!
        return processor.refund_transaction(
            request_data.get("transaction_id"),
            request_data.get("amount"),
            request_data.get("reason")
        )
    
    return {"error": "Unknown action"}


# ==============================================================================
# MAIN EXECUTION
# ==============================================================================

if __name__ == "__main__":
    print("=" * 60)
    print("PAYMENT PROCESSING SYSTEM - TEST MODE")
    print("=" * 60)
    
    # Initialize services
    processor = PaymentProcessor()
    auth_service = AuthenticationService()
    
    # Test payment processing
    print("\n[TEST] Processing payment...")
    result = processor.process_payment(
        card_number="4532015112830366",
        cvv="123",
        expiry_month=12,
        expiry_year=2025,
        cardholder_name="John Doe",
        amount=1500.00,
        currency="INR",
        merchant_id="MERCHANT001",
        pin="1234",
        save_card=True,
        customer_id="CUST001"
    )
    print(f"Payment Result: {json.dumps(result, indent=2)}")
    
    # Test authentication
    print("\n[TEST] Authenticating user...")
    auth_result = auth_service.authenticate("admin", "admin123")
    print(f"Auth Result: {json.dumps(auth_result, indent=2)}")
    
    # Test report generation
    print("\n[TEST] Generating report...")
    reporting = ReportingService()
    report = reporting.generate_transaction_report("2024-01-01", "2024-12-31")
    print(f"Report: {json.dumps(report, indent=2)}")
    
    print("\n" + "=" * 60)
    print("TEST COMPLETE")
    print("=" * 60)



# ==============================================================================
# INTENTIONAL BUGGY CODE FOR TESTING
# ==============================================================================

class BuggyCache:
    def __init__(self):
        self.cache = {}
        self.lock = threading.Lock()

    def set(self, key, value):
        # BUG: Not using lock for write (race condition)
        self.cache[key] = value

    def get(self, key):
        # BUG: KeyError not handled
        return self.cache[key]

    def delete(self, key):
        # BUG: Modifying dict during iteration
        for k in self.cache:
            if k == key:
                del self.cache[k]


def buggy_division(amount):
    # BUG: Division by zero possibility
    return amount / 0


def buggy_date_parser(date_string):
    # BUG: Wrong date format assumption, will raise ValueError
    return datetime.strptime(date_string, "%Y/%d/%m")


def buggy_transaction_sum(transactions):
    total = 0
    # BUG: amount may be Decimal, mixing with int improperly
    for txn in transactions:
        total += txn["amount"]
    # BUG: Returning string instead of numeric type
    return str(total)


def buggy_file_writer(data):
    # BUG: File not closed properly
    f = open("temp_output.txt", "w")
    f.write(data)
    # Missing f.close()


def buggy_random_selector(items):
    # BUG: Off-by-one error (IndexError possible)
    index = random.randint(0, len(items))
    return items[index]


class BuggyThreadManager:
    def __init__(self):
        self.threads = []

    def start_threads(self):
        for i in range(5):
            t = threading.Thread(target=self.worker, args=(i,))
            self.threads.append(t)
            t.start()

        # BUG: Joining current thread instead of child threads
        threading.current_thread().join()

    def worker(self, index):
        # BUG: Shared mutable state without protection
        global shared_counter
        try:
            shared_counter += 1
        except:
            shared_counter = 1


def buggy_json_parser(data):
    # BUG: Double parsing JSON (TypeError if already dict)
    return json.loads(json.loads(data))


def buggy_currency_converter(amount, rate):
    # BUG: Silent precision loss
    return float(Decimal(amount) * Decimal(rate))


def buggy_list_modifier(items):
    # BUG: Modifying list while iterating
    for item in items:
        if item % 2 == 0:
            items.remove(item)
    return items


def buggy_auth_bypass(auth_service, username):
    # BUG: Directly manipulating internal session store
    fake_session = "999999999"
    auth_service.sessions[fake_session] = {
        "user_id": 0,
        "username": username,
        "role": "admin",
        "created_at": datetime.now(),
        "expires_at": datetime.now() + timedelta(days=365)
    }
    return fake_session

