<!-- coderabbit-ai-generated:v1 -->

Build the first stage of a Python-to-Rust migration in this repository: a card-management service backed by a test database.

Read the existing card API and PCI secure-coding guideline first. Keep the Python code intact.

Implement:
- A Rust service with endpoints to add and list cards for the authenticated customer.
- A provider interface and fake provider for local development and tests. The fake provider must verify that a test token belongs to the customer.
- A database interface, SQLite test implementation, and versioned schema migrations.
- Storage for the provider token and limited display details: brand, last four digits, and expiry.
- Idempotent card creation, including rejection when an idempotency key is reused with different input.

Security requirements:
- Never store CVV or return provider tokens, full card numbers, or CVV in API responses or logs.
- Enforce customer ownership on every operation.
- Use a test-only authentication implementation; fail closed when no verified authentication provider is configured.
- Use synthetic data only. Do not connect to a real payment provider.

Use a versioned API because the existing API exposes sensitive data and its contract must change. Document the new request and response formats, how to run the service and tests, and what remains before production use.

Add tests for successful requests, invalid tokens, duplicate requests, cross-customer access, database failures, and sensitive-data exposure. Run the relevant checks and report results and remaining production gaps.
