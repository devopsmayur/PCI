# PCI-DSS 4.0 Secure Coding Guidelines for Banking Applications

> **Classification**: MANDATORY | **Compliance**: PCI-DSS 4.0  
> **Scope**: All code handling cardholder data, payment processing, and authentication  
> **Enforcement**: Code reviews MUST reject non-compliant code

---

## 1. CRITICAL: Prohibited Patterns - IMMEDIATE REJECTION

### 1.1 Hardcoded Credentials and Secrets

**REJECT any code containing hardcoded:**
- Database passwords or connection strings with credentials
- API keys (patterns: `api_key`, `apikey`, `API_KEY`, `sk_live_`, `sk_prod_`)
- Encryption keys or secrets
- JWT secrets
- HSM passwords or partition credentials
- Gateway credentials (Visa, Mastercard, Amex, RuPay, UPI)
- AWS/Azure/GCP credentials (`AKIA`, `AWS_SECRET`, `AZURE_`)

**Detection Patterns:**
```
password = "..."
PASSWORD = "..."
api_key = "..."
secret_key = "..."
encryption_key = "..."
JWT_SECRET = "..."
DB_CONFIG = {..., "password": "..."}
```

**PCI-DSS Reference**: Requirements 2.2.2, 3.6.1, 8.2.1

---

### 1.2 Sensitive Data Logging

**REJECT any logging, printing, or output of:**
- Full Primary Account Number (PAN) - 15-16 digit card numbers
- CVV/CVC/CAV2 (3-4 digit security codes)
- PIN or encrypted PIN blocks
- Magnetic stripe data (track1, track2)
- Passwords (plaintext or hashed)
- Full authentication credentials
- Session tokens with user identification

**Detection Patterns:**
```python
# REJECT these patterns:
logger.info(f"Card Number: {card_number}")
logger.debug(f"CVV: {cvv}")
print(f"PIN: {pin}")
logger.info(f"Password: {password}")
print(f"Card={card_number}, CVV={cvv}")
logger.info(f"track_data: {track_data}")
```

**PCI-DSS Reference**: Requirements 3.2, 3.3, 3.4, 10.3.4

---

### 1.3 Prohibited Data Storage

**REJECT code that stores after authorization:**
- CVV/CVC/CAV2 (even encrypted)
- PIN or PIN blocks (even encrypted)
- Full magnetic stripe data
- Track 1 or Track 2 data

**Detection Patterns:**
```python
# REJECT: Storing CVV
cvv_encrypted = hashlib.md5(cvv.encode()).hexdigest()
INSERT INTO ... cvv_encrypted ...

# REJECT: Storing PIN
pin_encrypted = encrypt(pin)
self.store_pin(pin)

# REJECT: Storing track data
track_data TEXT  # in CREATE TABLE
```

**PCI-DSS Reference**: Requirement 3.2 (3.2.1, 3.2.2, 3.2.3)

---

## 2. SQL Injection Prevention

### 2.1 Prohibited SQL Patterns

**REJECT any SQL query using:**
- String concatenation with variables
- f-strings with user input
- `.format()` with user input
- `%` formatting with user input

**Detection Patterns to REJECT:**
```python
# REJECT: String concatenation
query = "SELECT * FROM users WHERE id = '" + user_id + "'"

# REJECT: f-string interpolation
query = f"SELECT * FROM cards WHERE customer_id = '{customer_id}'"

# REJECT: .format() method
query = "SELECT * FROM transactions WHERE id = '{}'".format(txn_id)

# REJECT: % formatting
query = "SELECT * FROM accounts WHERE account = '%s'" % account_id

# REJECT: Dynamic WHERE clause construction
for key, value in criteria.items():
    where_clauses.append(f"{key} = '{value}'")
```

### 2.2 Required SQL Patterns

**REQUIRE parameterized queries:**
```python
# CORRECT: Parameterized query
cursor.execute("SELECT * FROM users WHERE id = ?", (user_id,))

# CORRECT: Named parameters
cursor.execute("SELECT * FROM cards WHERE customer_id = :cid", {"cid": customer_id})
```

**PCI-DSS Reference**: Requirement 6.2.4

---

## 3. Cryptographic Requirements

### 3.1 Prohibited Algorithms - REJECT

**REJECT usage of:**
- `MD5` - for any security purpose
- `SHA-1` / `sha1` - for cryptographic operations
- `DES` - deprecated encryption
- `3DES` / `Triple DES` - deprecated
- `RC4` - broken cipher
- `ECB` mode - insecure block cipher mode
- `Blowfish` with key < 256 bits

**Detection Patterns:**
```python
# REJECT: MD5 usage
hashlib.md5(password.encode())
hashlib.md5(data).hexdigest()

# REJECT: SHA-1 usage
hashlib.sha1(card_number.encode())

# REJECT: DES encryption
from Crypto.Cipher import DES
DES.new(key, DES.MODE_ECB)

# REJECT: ECB mode
AES.new(key, AES.MODE_ECB)
cipher = DES.new(key, DES.MODE_ECB)
```

### 3.2 Required Algorithms

**REQUIRE:**
- `AES-256` with `GCM` or `CBC` mode (with proper IV)
- `SHA-256` or stronger for hashing
- `bcrypt` (cost >= 12) or `Argon2id` for passwords
- `RSA-2048` or stronger for asymmetric encryption
- Cryptographically secure random: `secrets`, `os.urandom`, `SecureRandom`

**PCI-DSS Reference**: Requirements 3.5, 3.6, 4.1

---

### 3.3 Weak Random Number Generation

**REJECT for security purposes:**
```python
# REJECT: Predictable random
random.randint(...)
random.random()
random.choice(...)
random.seed(time.time())  # Time-based seeding

# REJECT: Predictable token generation
str(random.randint(100000, 999999))
hashlib.md5(f"{data}{datetime.now()}").hexdigest()
```

**REQUIRE:**
```python
# CORRECT: Cryptographically secure
import secrets
token = secrets.token_urlsafe(32)
otp = secrets.randbelow(1000000)

import os
random_bytes = os.urandom(32)
```

---

## 4. Authentication and Session Security

### 4.1 Password Storage

**REJECT:**
```python
# REJECT: MD5/SHA hashing for passwords
password_hash = hashlib.md5(password.encode()).hexdigest()
password_hash = hashlib.sha256(password.encode()).hexdigest()

# REJECT: No salt
hash(password)
```

**REQUIRE:**
```python
# CORRECT: bcrypt with appropriate cost
import bcrypt
password_hash = bcrypt.hashpw(password.encode(), bcrypt.gensalt(rounds=12))

# CORRECT: Argon2
from argon2 import PasswordHasher
ph = PasswordHasher()
hash = ph.hash(password)
```

### 4.2 Session Management

**REJECT:**
```python
# REJECT: Weak session ID
session_id = str(random.randint(100000000, 999999999))

# REJECT: Long session expiry
expires_at = datetime.now() + timedelta(days=30)
expires_at = datetime.now() + timedelta(days=365)
JWT_EXPIRY_DAYS = 365

# REJECT: Session ID in response with sensitive data
return {"session_id": session_id, "password_hash": hash}
```

**PCI-DSS Reference**: Requirement 8.2, 8.3

---

## 5. Network Security

### 5.1 Transport Layer Security

**REJECT:**
```python
# REJECT: HTTP for sensitive data
url = "http://payment-gateway.example.com"
requests.post("http://...")

# REJECT: Disabled SSL verification
requests.post(url, verify=False)
ssl_context = None

# REJECT: Disabled SSL in database
"ssl_mode": "disable"
```

**REQUIRE:**
```python
# CORRECT: HTTPS only
url = "https://payment-gateway.example.com"

# CORRECT: SSL verification enabled
requests.post(url, verify=True)
requests.post(url, verify='/path/to/cert.pem')
```

**PCI-DSS Reference**: Requirement 4.1, 4.2

---

## 6. Input Validation

### 6.1 Card Number Validation

**REJECT:**
```python
# REJECT: Length-only validation
def validate_card(card_number):
    return len(card_number) == 16

# REJECT: No validation
card_number = request.get("card_number")
process_payment(card_number)
```

**REQUIRE:**
- Luhn algorithm validation
- BIN/IIN range validation
- Card type verification
- Length validation per card type

### 6.2 General Input Validation

**REJECT code that processes user input without validation:**
```python
# REJECT: Direct use of user input
customer_id = request.get("customer_id")
query = f"SELECT * FROM cards WHERE customer_id = '{customer_id}'"

# REJECT: No type checking
amount = request.get("amount")
# Used directly without validation
```

---

## 7. Error Handling and Information Disclosure

### 7.1 Prohibited Error Responses

**REJECT error responses containing:**
- Full card numbers
- SQL queries
- Database names or structure
- Stack traces in production
- Internal system paths
- Credential information

**Detection Patterns:**
```python
# REJECT: Exposing card in error
return {"error": f"Invalid card number: {card_number}"}

# REJECT: Exposing SQL query
return {"error": str(e), "query": query}

# REJECT: Exposing database info
return {"error": str(e), "database": "transactions.db"}

# REJECT: User enumeration
return {"error": f"User '{username}' not found"}  # Reveals user existence
```

**PCI-DSS Reference**: Requirement 6.5.5

---

## 8. Access Control

### 8.1 Authorization Checks

**REJECT functions without authorization:**
```python
# REJECT: No auth check on sensitive operations
def get_customer_cards(customer_id):
    # Missing: verify requester can access this customer's data
    return db.query(f"SELECT * FROM cards WHERE customer_id = '{customer_id}'")

# REJECT: IDOR vulnerability
def export_customer_data(customer_id):
    # No verification that requester owns this data
    return db.get_all_data(customer_id)

# REJECT: No auth on password change
def change_password(user_id, new_password):
    # Missing: verify old password
    # Missing: verify requester is this user
    db.update_password(user_id, new_password)
```

**PCI-DSS Reference**: Requirement 7.1, 7.2

---

## 9. Dangerous Functions

### 9.1 Code Execution - IMMEDIATE REJECTION

**REJECT any usage of:**
```python
# REJECT: eval with any external input
eval(request.get("callback"))
eval(user_data)

# REJECT: exec with any external input
exec(request.get("script"))
exec(code_string)

# REJECT: Command injection
import subprocess
subprocess.run(command, shell=True)
subprocess.Popen(user_input, shell=True)
os.system(command)
```

### 9.2 Unsafe Deserialization

**REJECT:**
```python
# REJECT: Pickle with untrusted data
import pickle
pickle.load(file)
pickle.loads(data)

# REJECT: YAML unsafe load
yaml.load(data)  # Without Loader=SafeLoader
```

### 9.3 Path Traversal

**REJECT:**
```python
# REJECT: Unvalidated file paths
open(f"/var/log/{user_input}", "r")
open(os.path.join(base_path, user_filename))
```

**PCI-DSS Reference**: Requirement 6.2.4

---

## 10. XML Processing

### 10.1 XXE Prevention

**REJECT:**
```python
# REJECT: Default XML parsing (vulnerable to XXE)
import xml.etree.ElementTree as ET
ET.fromstring(xml_string)

from lxml import etree
etree.parse(xml_file)
```

**REQUIRE:**
```python
# CORRECT: Disable external entities
from defusedxml import ElementTree
ElementTree.fromstring(xml_string)
```

---

## 11. API Security

### 11.1 Response Data

**REJECT API responses containing:**
- Full PAN (card numbers)
- CVV/CVC
- Passwords or password hashes
- Reset tokens
- Internal error details

```python
# REJECT: Sensitive data in response
return {
    "card_number": card_number,  # Full PAN
    "cvv": cvv,
    "password_hash": password_hash,
    "reset_token": token
}
```

### 11.2 Sensitive Data in Function Returns

**REJECT returning sensitive data from functions:**
```python
# REJECT: CardData.to_dict() exposing CVV/PIN
def to_dict(self):
    return {
        "card_number": self.card_number,
        "cvv": self.cvv,  # NEVER return CVV
        "pin": self.pin   # NEVER return PIN
    }
```

---

## 12. Code Review Checklist

Before approving any PR affecting payment systems, verify:

### Secrets Management
- [ ] No hardcoded passwords, API keys, or secrets
- [ ] No hardcoded encryption keys or IVs
- [ ] No hardcoded JWT secrets
- [ ] Credentials loaded from secure vault/environment

### Data Protection
- [ ] No logging of PAN, CVV, PIN, track data, or passwords
- [ ] No storage of CVV/PIN after authorization
- [ ] PAN masked in any display (first 6, last 4 only)
- [ ] Sensitive data encrypted with AES-256

### SQL Security
- [ ] All queries use parameterized statements
- [ ] No string concatenation in SQL
- [ ] No f-strings or .format() in SQL queries

### Cryptography
- [ ] No MD5 or SHA-1 for security
- [ ] No DES or 3DES encryption
- [ ] No ECB mode encryption
- [ ] Passwords use bcrypt/Argon2
- [ ] Random generation uses secrets/os.urandom

### Authentication
- [ ] Session tokens cryptographically random
- [ ] Session expiry < 24 hours for sensitive operations
- [ ] Password changes require old password verification
- [ ] No user enumeration in error messages

### Network
- [ ] HTTPS for all external communications
- [ ] SSL verification enabled
- [ ] No SSL_MODE=disable

### Access Control
- [ ] Authorization checks on all sensitive operations
- [ ] No IDOR vulnerabilities
- [ ] Principle of least privilege enforced

### Dangerous Functions
- [ ] No eval() or exec() with user input
- [ ] No pickle deserialization of untrusted data
- [ ] No shell=True with user input
- [ ] No unvalidated file paths

---

## Document Information

| Version | Date | Changes |
|---------|------|---------|
| 2.0 | 2025-01 | Comprehensive update for PCI-DSS 4.0, added specific detection patterns |

**References:**
- PCI DSS v4.0 Standard
- OWASP Top 10 2021
- OWASP ASVS 4.0
- CWE/SANS Top 25
