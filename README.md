# CodeRabbit PCI-DSS Demo - Vulnerable Payment Processor

## 🎯 Demo Purpose

This repository contains **intentionally vulnerable code** designed to demonstrate CodeRabbit's AI-powered code review capabilities for banking and financial services customers. 

**DO NOT use this code in any production environment.**

---

## 🔴 Intentional Vulnerabilities (What CodeRabbit Should Catch)

### CRITICAL - PCI-DSS Violations

| Line(s) | Vulnerability | PCI-DSS Requirement |
|---------|--------------|---------------------|
| 22-28 | Hardcoded credentials & API keys | Req 2.2, 6.2.2 |
| 55-56 | Logging full PAN and CVV | Req 3.2, 10.3.4 |
| 68 | Storing CVV after authorization | Req 3.2.2 |
| 69 | Using MD5 for encryption | Req 3.5.1 |
| 72-73 | SQL Injection vulnerability | Req 6.2.4 |
| 89-97 | HTTP instead of HTTPS, disabled SSL verification | Req 4.1 |
| 111-112 | SQL Injection in authentication | Req 6.2.4 |
| 114-115 | Logging passwords in plaintext | Req 8.2.1 |
| 121 | Weak session token (predictable random) | Req 8.2.2 |
| 133 | MD5 password hashing | Req 8.2.1 |
| 177-178 | Logging PIN and track data | Req 3.2 |
| 196-197 | DES encryption (deprecated) | Req 3.5.1 |
| 197 | ECB mode encryption | Req 3.5.1 |
| 203 | SHA-1 hashing (deprecated) | Req 3.5.1 |

### HIGH - Security Vulnerabilities

| Line(s) | Vulnerability | Impact |
|---------|--------------|--------|
| 232-233 | IDOR - No authorization check | Unauthorized data access |
| 260-261 | SQL Injection in fund transfer | Financial fraud |
| 282 | eval() with user input | Remote code execution |
| 287-290 | Command injection via subprocess | System compromise |

### MEDIUM - Code Quality Issues

| Line(s) | Issue | Description |
|---------|-------|-------------|
| 79-81 | No Luhn algorithm validation | Weak card validation |
| 144-145 | Predictable password reset token | Account takeover risk |
| 193 | Static IV for encryption | Weakens encryption |
| Various | No input validation | Multiple injection vectors |

---

## 📊 Expected CodeRabbit Findings Summary

When you raise a PR with this code, CodeRabbit should identify:

- **~8-10 Critical** security issues
- **~5-7 High** security issues  
- **~3-5 Medium** issues
- **Multiple** PCI-DSS requirement violations

---

## 🎬 Demo Script

### Step 1: Setup
1. Create a new branch: `git checkout -b feature/payment-processor`
2. Add the `payment_processor.py` file
3. Commit: `git commit -m "Add payment processing module"`

### Step 2: Create Pull Request
1. Push branch and create PR to `main`
2. Wait for CodeRabbit to analyze (usually 1-2 minutes)

### Step 3: Walk Through Findings

**Talk Track:**
> "Let's look at what CodeRabbit found in this payment processing code. Notice how it immediately flagged the hardcoded API keys on line 24-28. In a PCI-DSS environment, this is an automatic audit failure..."

> "Here's where it gets interesting - CodeRabbit detected that we're logging full card numbers and CVV codes. This violates PCI-DSS Requirement 3.2, which prohibits storage of sensitive authentication data after authorization..."

> "The SQL injection vulnerabilities on lines 72 and 111 would allow an attacker to bypass authentication or extract cardholder data. CodeRabbit correctly identified string concatenation as the root cause and suggested parameterized queries..."

### Step 4: Show Remediation
- Click on CodeRabbit's suggested fixes
- Demonstrate how it provides secure code alternatives
- Show the learning capability for organization-specific patterns

---

## 🔧 Files in This Demo

```
demo/
├── payment_processor.py    # Main vulnerable code (for PR demo)
├── README.md              # This file (demo documentation)
```

---

## 📝 Key Talking Points for Banking Customers

1. **Compliance Automation**: "CodeRabbit maps findings directly to PCI-DSS requirements, reducing audit preparation time by 60%+"

2. **Shift-Left Security**: "Catch these issues at PR time, not during penetration testing or audits"

3. **Developer Education**: "Each finding includes explanation and secure coding guidance, upskilling your team"

4. **Consistency**: "Every PR gets the same thorough review, 24/7, regardless of reviewer availability"

5. **Audit Trail**: "All findings are documented in the PR, providing evidence for compliance audits"

---

## ⚠️ Disclaimer

This code is **INTENTIONALLY VULNERABLE** and created solely for demonstration purposes. It contains:

- Fake API keys and credentials
- Multiple security vulnerabilities
- PCI-DSS non-compliant patterns
- Code injection risks

**Never deploy this code or use these patterns in real applications.**

---

## 📞 Contact

For questions about this demo or CodeRabbit's capabilities for your banking/BFSI needs, contact your CodeRabbit representative.
