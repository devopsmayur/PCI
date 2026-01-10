# PCI-DSS 4.0 Secure Coding Guidelines for Banking Applications

> **Purpose**: This document serves as the authoritative code review reference for all applications that store, process, or transmit cardholder data (CHD) or sensitive authentication data (SAD). All code reviews must enforce these guidelines to maintain PCI-DSS 4.0 compliance.

---

## 1. Scope and Applicability

### 1.1 In-Scope Applications
These guidelines apply to all code that:
- Processes payment card transactions
- Stores or transmits Primary Account Numbers (PAN)
- Handles Sensitive Authentication Data (SAD) including CVV, PIN, magnetic stripe data
- Integrates with payment gateways, switches, or card networks
- Manages tokenization or encryption of cardholder data
- Provides authentication for payment systems
- Logs or audits payment-related activities

### 1.2 PCI-DSS Requirement Mapping
This document primarily addresses:
- **Requirement 6**: Develop and Maintain Secure Systems and Software
- **Requirement 3**: Protect Stored Account Data
- **Requirement 4**: Protect Cardholder Data with Strong Cryptography During Transmission
- **Requirement 7**: Restrict Access to System Components
- **Requirement 8**: Identify Users and Authenticate Access
- **Requirement 10**: Log and Monitor All Access

---

## 2. Prohibited Practices - MUST REJECT

The following patterns MUST trigger code review rejection:

### 2.1 Sensitive Data Exposure

```
# REJECT: Hardcoded credentials or keys
REJECT patterns containing:
- API keys, passwords, or secrets in source code
- Hardcoded encryption keys or certificates
- Database connection strings with embedded credentials
- Private keys or certificates in code

# REJECT: Logging sensitive data
REJECT any logging of:
- Full PAN (Primary Account Number)
- CVV/CVC/CAV2 codes
- PIN or PIN blocks
- Full magnetic stripe data
- Sensitive authentication data
- Encryption keys or secrets
```

### 2.2 Insecure Data Storage

```
# REJECT: Storing prohibited data
REJECT code that stores:
- CVV/CVC after authorization
- PIN or encrypted PIN blocks after authorization
- Full magnetic stripe/track data after authorization
- Sensitive authentication data post-authorization

# REJECT: Unencrypted PAN storage
REJECT storage of PAN without:
- Strong cryptography (AES-256 minimum)
- Proper key management
- Truncation or tokenization where full PAN not required
```

### 2.3 Cryptographic Weaknesses

```
# REJECT: Weak cryptographic algorithms
REJECT usage of:
- MD5 for any security purpose
- SHA-1 for cryptographic operations
- DES or 3DES for new implementations
- RC4 or other deprecated ciphers
- RSA keys < 2048 bits
- ECC keys < 224 bits
- Custom or proprietary encryption algorithms

# REJECT: Insecure random number generation
REJECT usage of:
- Math.random() for security purposes
- java.util.Random for cryptographic operations
- time-based seeds for security tokens
- Predictable token generation
```

---

## 3. Injection Prevention (Requirement 6.2.4)

### 3.1 SQL Injection

```
# REQUIRE: Parameterized queries ONLY
All database interactions MUST use:
- Prepared statements with bound parameters
- ORM frameworks with parameterized queries
- Stored procedures with parameterized inputs

# REJECT: String concatenation in queries
REJECT patterns like:
- "SELECT * FROM users WHERE id = " + userId
- String.format() for SQL query construction
- Dynamic query building with user input
```

### 3.2 Command Injection

```
# REJECT: Direct command execution with user input
REJECT patterns including:
- Runtime.exec() with concatenated user input
- ProcessBuilder with unvalidated parameters
- Shell command construction from user data
- eval() or similar dynamic code execution
```

### 3.3 LDAP Injection

```
# REQUIRE: LDAP query parameterization
All LDAP queries MUST:
- Use framework-provided escaping functions
- Validate and sanitize distinguished names
- Avoid string concatenation for filter construction
```

### 3.4 XPath/XML Injection

```
# REQUIRE: Safe XML processing
All XML processing MUST:
- Use parameterized XPath queries
- Disable external entity processing (XXE prevention)
- Validate XML schema before processing
- Use safe XML parsers with secure defaults
```

---

## 4. Authentication and Session Management (Requirement 8)

### 4.1 Password Handling

```
# REQUIRE: Secure password storage
Passwords MUST be stored using:
- bcrypt with cost factor >= 12
- Argon2id (preferred for new implementations)
- PBKDF2 with >= 310,000 iterations (OWASP 2023 recommendation)

# REJECT: Insecure password storage
REJECT:
- Plain text password storage
- MD5, SHA-1, or unsalted hashes
- Reversible encryption for passwords
- Insufficient iteration counts
```

### 4.2 Session Management

```
# REQUIRE: Secure session handling
Session implementation MUST:
- Generate cryptographically random session IDs (>= 128 bits entropy)
- Regenerate session ID after authentication
- Implement absolute and idle timeout
- Invalidate sessions on logout
- Use secure, HttpOnly, SameSite cookies

# REJECT: Insecure session patterns
REJECT:
- Session IDs in URLs
- Predictable session tokens
- Sessions without expiration
- Missing session invalidation on logout
```

### 4.3 Multi-Factor Authentication

```
# REQUIRE: MFA for administrative access
Administrative and privileged access MUST:
- Implement multi-factor authentication
- Use time-based OTP (TOTP) or hardware tokens
- Validate MFA on every privileged operation

# REJECT: Single-factor admin access
REJECT administrative functions accessible with password only
```

---

## 5. Access Control (Requirement 7)

### 5.1 Authorization Checks

```
# REQUIRE: Authorization on every request
All protected resources MUST:
- Verify user authentication status
- Validate user authorization for specific resource
- Implement principle of least privilege
- Check permissions server-side

# REJECT: Client-side only authorization
REJECT:
- Authorization decisions based solely on client data
- Hidden UI elements as security controls
- Missing server-side authorization checks
- Direct object references without authorization
```

### 5.2 Broken Access Control Prevention

```
# REQUIRE: Indirect object references
Sensitive resources MUST:
- Use indirect references mapped server-side
- Validate object ownership before access
- Implement row-level security where applicable
- Log authorization failures

# REJECT: IDOR vulnerabilities
REJECT:
- Direct database IDs exposed to users
- Missing ownership validation
- Horizontal privilege escalation paths
- Vertical privilege escalation vulnerabilities
```

---

## 6. Cryptography Requirements (Requirements 3 & 4)

### 6.1 Data at Rest

```
# REQUIRE: Strong encryption for stored PAN
PAN storage MUST use:
- AES-256 encryption (GCM mode preferred)
- Secure key management (HSM recommended)
- Key rotation procedures
- Encryption key separation from data

# REQUIRE: Truncation and masking
Display and storage MUST:
- Mask PAN when displayed (first 6, last 4 only)
- Truncate stored PAN where full number not required
- Use tokenization for recurring transactions
```

### 6.2 Data in Transit

```
# REQUIRE: TLS 1.2+ for all transmissions
All network communications MUST:
- Use TLS 1.2 or higher (TLS 1.3 preferred)
- Implement certificate validation
- Use strong cipher suites only
- Disable SSL and TLS 1.0/1.1

# REJECT: Insecure transmission
REJECT:
- Unencrypted transmission of cardholder data
- Self-signed certificates in production
- Disabled certificate validation
- Weak cipher suite configurations
```

### 6.3 Key Management

```
# REQUIRE: Secure key handling
Cryptographic keys MUST:
- Be generated using cryptographically secure methods
- Be stored separately from encrypted data
- Have documented rotation procedures
- Never be hardcoded in source code
- Use HSM for production environments

# REJECT: Poor key management
REJECT:
- Keys in source code or configuration files
- Keys transmitted in clear text
- Missing key rotation capability
- Shared keys across environments
```

---

## 7. Input Validation and Output Encoding

### 7.1 Input Validation

```
# REQUIRE: Server-side validation
All input MUST be validated:
- Server-side (never trust client validation alone)
- Using allowlist approach where possible
- With strict type checking
- Against maximum length limits
- For expected format and character set

# Card number validation specifics:
- Validate using Luhn algorithm
- Verify BIN/IIN ranges
- Check card number length by card type
- Reject invalid or test card numbers in production
```

### 7.2 Output Encoding

```
# REQUIRE: Context-appropriate encoding
Output MUST be encoded based on context:
- HTML entity encoding for HTML context
- JavaScript encoding for JS context
- URL encoding for URL parameters
- CSS encoding for style contexts
- LDAP encoding for LDAP contexts

# REJECT: Missing output encoding
REJECT:
- Direct output of user-supplied data
- innerHTML with unsanitized content
- Dynamic script generation with user data
```

---

## 8. Error Handling and Logging (Requirement 10)

### 8.1 Error Handling

```
# REQUIRE: Secure error handling
Error responses MUST:
- Display generic messages to users
- Log detailed errors server-side only
- Never expose stack traces in production
- Not reveal system architecture details

# REJECT: Information disclosure
REJECT:
- Detailed error messages to end users
- Stack traces in API responses
- Database error details exposed
- System paths in error messages
```

### 8.2 Security Logging

```
# REQUIRE: Comprehensive audit logging
Log the following events:
- All authentication attempts (success and failure)
- Authorization failures
- Input validation failures
- Modifications to cardholder data
- Administrative actions
- Audit log access and modifications
- Security configuration changes

# Log format MUST include:
- Timestamp (synchronized to reliable time source)
- User identification
- Event type
- Success/failure indication
- Origin of event (source IP, terminal)
- Affected data/resource identity
```

### 8.3 Log Protection

```
# REQUIRE: Secure log handling
Audit logs MUST:
- Never contain full PAN, CVV, PIN, or SAD
- Be protected against unauthorized modification
- Have integrity verification mechanisms
- Be retained per regulatory requirements
- Be immediately available for analysis

# REJECT: Sensitive data in logs
REJECT logging of:
- Full Primary Account Numbers
- CVV/CVC codes
- PIN or PIN blocks
- Full track data
- Encryption keys or secrets
- Passwords (even hashed)
```

---

## 9. API Security

### 9.1 API Authentication

```
# REQUIRE: Strong API authentication
APIs MUST implement:
- OAuth 2.0 or OpenID Connect for user-facing APIs
- Mutual TLS (mTLS) for service-to-service
- API key rotation capability
- Rate limiting and throttling
- Request signing for sensitive operations
```

### 9.2 API Input Validation

```
# REQUIRE: API request validation
All API endpoints MUST:
- Validate Content-Type headers
- Enforce schema validation (JSON Schema/OpenAPI)
- Limit request payload size
- Validate all path and query parameters
- Implement proper error responses (no sensitive data)
```

### 9.3 API Security Headers

```
# REQUIRE: Security headers
Responses MUST include:
- Strict-Transport-Security (HSTS)
- Content-Security-Policy
- X-Content-Type-Options: nosniff
- X-Frame-Options: DENY
- Cache-Control: no-store (for sensitive data)
```

---

## 10. Dependency Management

### 10.1 Third-Party Components

```
# REQUIRE: Vulnerability management
All dependencies MUST:
- Be from trusted sources
- Have known vulnerabilities addressed
- Be kept up to date
- Have their licenses verified
- Be inventoried (SBOM)

# REJECT: Vulnerable dependencies
REJECT code with:
- Known critical or high CVE vulnerabilities
- Unmaintained/abandoned libraries
- Dependencies from untrusted sources
- Unpatched security vulnerabilities
```

### 10.2 Patch Management

```
# REQUIRE: Timely patching
Security patches MUST be:
- Applied within 30 days for critical vulnerabilities
- Tracked and documented
- Tested before production deployment
- Verified after application
```

---

## 11. Code Review Checklist

### Pre-Merge Requirements

Before approving any pull request, verify:

- [ ] No hardcoded credentials, keys, or secrets
- [ ] No sensitive data logged (PAN, CVV, PIN)
- [ ] All user input validated server-side
- [ ] Parameterized queries for all database operations
- [ ] Output encoding applied appropriately
- [ ] Strong cryptography used (AES-256, TLS 1.2+)
- [ ] Session management follows security requirements
- [ ] Authorization checks on all protected resources
- [ ] Error handling reveals no sensitive information
- [ ] Audit logging implemented for security events
- [ ] No known vulnerable dependencies
- [ ] Security headers configured correctly
- [ ] PAN masked/truncated in displays
- [ ] CVV/PIN never stored after authorization

---

## 12. Language-Specific Guidelines

### 12.1 Java/Kotlin

```java
// REQUIRE: Prepared statements
PreparedStatement stmt = conn.prepareStatement(
    "SELECT * FROM accounts WHERE id = ?"
);
stmt.setString(1, accountId);

// REQUIRE: Secure random
SecureRandom random = new SecureRandom();

// REQUIRE: Modern crypto
Cipher cipher = Cipher.getInstance("AES/GCM/NoPadding");
```

### 12.2 Python

```python
# REQUIRE: Parameterized queries
cursor.execute("SELECT * FROM accounts WHERE id = %s", (account_id,))

# REQUIRE: Secure password hashing
import bcrypt
hashed = bcrypt.hashpw(password.encode(), bcrypt.gensalt(rounds=12))

# REQUIRE: Cryptographically secure random
import secrets
token = secrets.token_urlsafe(32)
```

### 12.3 JavaScript/Node.js

```javascript
// REQUIRE: Parameterized queries (using prepared statements)
const result = await db.query(
    'SELECT * FROM accounts WHERE id = $1',
    [accountId]
);

// REQUIRE: Secure random
const crypto = require('crypto');
const token = crypto.randomBytes(32).toString('hex');

// REJECT: Never use
// Math.random() for security purposes
// eval() with user input
```

### 12.4 .NET/C#

```csharp
// REQUIRE: Parameterized queries
using var cmd = new SqlCommand(
    "SELECT * FROM Accounts WHERE Id = @Id", conn);
cmd.Parameters.AddWithValue("@Id", accountId);

// REQUIRE: Secure password hashing
using BCrypt.Net;
var hash = BCrypt.HashPassword(password, workFactor: 12);

// REQUIRE: Cryptographically secure random
using var rng = RandomNumberGenerator.Create();
var bytes = new byte[32];
rng.GetBytes(bytes);
```

---

## 13. Compliance Verification

### 13.1 Automated Checks

The following MUST be verified automatically:
- Static Application Security Testing (SAST)
- Software Composition Analysis (SCA)
- Secret scanning
- Dependency vulnerability scanning
- Code quality gates

### 13.2 Documentation Requirements

Each code change affecting payment systems MUST include:
- Security impact assessment
- Test evidence for security controls
- Compliance mapping to PCI-DSS requirements
- Rollback procedures

---

## Document Control

| Version | Date | Author | Changes |
|---------|------|--------|---------|
| 1.0 | 2025-01 | Security Team | Initial release aligned with PCI-DSS 4.0 |

---

## References

- PCI DSS v4.0 Standard
- OWASP Top 10 2021
- OWASP ASVS 4.0
- OWASP API Security Top 10
- NIST Secure Software Development Framework (SSDF)
- CWE/SANS Top 25

---

> **Note**: This document should be reviewed and updated at least annually or when significant changes occur in PCI-DSS requirements or organizational security policies.
