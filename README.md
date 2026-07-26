# PCI payment security examples

This repository demonstrates payment-handling patterns and the controls required
by `PCI-DSS-SECURE-CODING-GUIDELINE.md`.

## Local validation

```bash
python -m venv .venv
. .venv/bin/activate
python -m pip install -e '.[dev]'
ruff check payment_processor.py tests
bandit -c pyproject.toml -r payment_processor.py
pytest
```

The same gate is available as `scripts/security_check.sh` for CI runners. A
repository administrator must configure that command as a required status check,
require review approval and resolved conversations, and restrict merge bypasses.

## Required configuration

The payment service loads runtime values through `Settings.from_env()`:

- `DATABASE_URL`, currently using the explicit `sqlite:///path` form
- `PAYMENT_GATEWAY_URL`, which must use HTTPS
- `PAYMENT_GATEWAY_API_KEY`
- `CARD_ENCRYPTION_KEY_B64`, containing a base64-encoded AES key

Do not commit real values. Use a managed secret store in deployed environments.

## Existing-card-data migration

Startup fails closed if the existing `stored_cards` table contains PAN, CVV,
PIN, or track-data columns. Before deployment, purge prohibited sensitive
authentication data according to the incident-response and retention policy,
then migrate the table to these fields only:

- `customer_id`
- provider-issued `gateway_token`
- `pan_last4`
- `expiry`

Historical secrets and keys exposed by earlier revisions must be rotated outside
the application deployment.
