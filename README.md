# BankPro — Digital Banking Demo

BankPro is a local digital banking **simulation** with a React/Vite customer portal and Django REST API. It uses a local SQLite database by default, Decimal fields for money, customer-scoped API queries, JWT access/refresh tokens, hashed passwords and transaction PINs, atomic ledger updates, transfer idempotency keys, audit records, and a staff-only Django admin. It is not a real bank and does not use payment rails or real funds.

## Requirements

- Python 3.10+ (tested with Django 5.2)
- Node.js 20.19+ and pnpm or npm
- PostgreSQL is optional; SQLite is the default for local demo use

## Start the backend

In PowerShell:

```powershell
cd bankpro/backend
py -m venv .venv
.\.venv\Scripts\Activate.ps1
python -m pip install -r requirements.txt
Copy-Item .env.example .env
python manage.py migrate
python manage.py seed_demo
python manage.py runserver
```

API: `http://127.0.0.1:8000/api/` · Swagger: `http://127.0.0.1:8000/api/docs/` · Django admin: `http://127.0.0.1:8000/admin/`.

Seeded local demo users (created by `python manage.py seed_demo`):

| Role | Email | Password | Account | Starting balance | Transaction PIN |
| --- | --- | --- | --- | ---: | --- |
| Customer A | `customer1@demobank.test` | `Demo@123` | `100000000001` | ₹10,000 | `123456` |
| Customer B | `customer2@demobank.test` | `Demo@123` | `100000000002` | ₹5,000 | `123456` |
| Admin | `admin@demobank.test` | `Admin@123` | — | — | — |

New PINs use Django's configured password hasher and are checked with Django's `check_password()`. Existing bcrypt PIN hashes from older local versions are verified and upgraded after a valid PIN entry. The demo PIN is configured only when a seeded profile is first created or has no PIN. Re-running the seed command preserves existing balances, passwords, and configured PINs. Do not use these credentials outside local development. `bcrypt` remains listed as a dependency only for verifying older stored demo PIN hashes.

## Start the frontend

In a second terminal:

```powershell
cd bankpro/frontend
Copy-Item .env.example .env
pnpm install
pnpm dev
```

Open `http://127.0.0.1:5173`. Set `VITE_API_URL` in `.env` when the API is hosted elsewhere. Build with `pnpm build` and preview with `pnpm preview`.

## Demo workflows

- Register, verify email, sign in, edit profile, and change password or transaction PIN. Transaction PINs can be set, changed, or reset by a code sent to the verified email address.
- Create and close zero-balance accounts, save/delete beneficiaries, transfer to own accounts or saved customers, simulate cash deposits/withdrawals, pay bills, and open/close fixed or recurring demo deposits.
- Transfers require a unique idempotency UUID and transaction PIN. Debits, credits, ledger entries, audit rows, and notifications are written inside database transactions. Transfers to other customers require a saved beneficiary.
- Cash withdrawals enforce a per-account daily cap of ₹50,000 by default; set `DAILY_WITHDRAWAL_LIMIT` in `backend/.env` to change the local simulation limit.
- Future bill dates create pending, uncharged schedules. Run `python manage.py process_scheduled_bills` daily to process due demo bills; running it repeatedly is safe. Cancelling a pending bill marks it cancelled without debiting the account.
- Transaction history supports search, account/date/type/status/amount filters, ordering, and 25-row pagination. CSV/PDF statement exports accept `from`, `to`, and `account_id` query parameters and include opening and closing balances. Loan EMI and repayment schedules are available from the loan API; staff can approve/reject applications in Django admin.
- Virtual card controls support block/unblock, replacement requests, and PIN-protected daily limit changes. Full card numbers and CVV are never stored.

## Email and database configuration

The development email backend prints password-reset links and email-verification codes in the backend terminal. Configure SMTP by setting Django’s `EMAIL_BACKEND`, `EMAIL_HOST`, `EMAIL_PORT`, `EMAIL_HOST_USER`, `EMAIL_HOST_PASSWORD`, and `EMAIL_USE_TLS` in `.env` to deliver mail. Do not commit `.env`.

For PostgreSQL, set `DATABASE_URL=postgres://...` in `backend/.env`. The app switches from SQLite to PostgreSQL when that value is configured. SQLite is intended for local demo use; use PostgreSQL for concurrent testing and deployment.

## Tests and admin

```powershell
cd bankpro/backend
python manage.py test apps.banking
```

Django admin is staff-gated and exposes customer/account controls, transaction records, notification/audit data, and approve/reject loan actions. The dashboard’s `/api/admin/overview/` endpoint requires `is_staff`.

## API outline

Auth: `/api/auth/register/`, `/token/`, `/refresh/`, `/logout/`, password and email verification routes. Customer APIs: `/api/me/`, `/profile/`, `/dashboard/`, `/accounts/`, `/beneficiaries/`, `/transactions/`, `/transfer/`, `/cash/`, `/statement/`, `/bills/`, `/loans/`, `/deposits/`, `/cards/`, and `/notifications/`.

Domain packages live under `backend/apps/` (`accounts`, `customers`, `banking`, `transactions`, `beneficiaries`, `payments`, `loans`, `deposits`, `cards`, `notifications`, and `audit`). Shared banking constraints and write workflows are kept together in `apps/banking`; each domain package exposes its models as a Django app entry point.

## Scope and security note

BankPro demonstrates common application patterns, but it has not been audited, certified, or designed for real financial services. Do not use real customer data, passwords, PAN values, card data, bank account credentials, or funds. Before any public deployment, use a strong production secret, `DEBUG=false`, HTTPS, production email, PostgreSQL, secure hosting, an audited threat model, and specialist security/compliance review. Simulated transfers and deposits do not connect to banking networks.
