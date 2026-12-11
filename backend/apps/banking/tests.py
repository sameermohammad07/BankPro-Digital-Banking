from decimal import Decimal
from unittest.mock import patch as mock_patch
import bcrypt
from django.contrib.auth import get_user_model
from django.contrib.auth.hashers import check_password
from django.core.management import call_command
from django.core.cache import cache
from django.core import mail
from rest_framework.test import APITestCase
from django.test import override_settings
from django.utils import timezone
from rest_framework_simplejwt.tokens import RefreshToken
from .models import (
    CustomerProfile,
    BankAccount,
    Beneficiary,
    Transaction,
    TransactionLedger,
)

User = get_user_model()


@override_settings(PASSWORD_HASHERS=["django.contrib.auth.hashers.MD5PasswordHasher"])
class BankingApiTests(APITestCase):
    def setUp(self):
        cache.clear()
        self.alice = User.objects.create_user(
            username="alice@example.test",
            email="alice@example.test",
            password="StrongPass!12345",
            first_name="Alice",
        )
        alice_profile = CustomerProfile.objects.create(user=self.alice)
        alice_profile.set_pin("246810")
        alice_profile.save(update_fields=["transaction_pin"])
        self.a1 = BankAccount.objects.create(
            owner=self.alice, balance=Decimal("1000.00")
        )
        self.a2 = BankAccount.objects.create(
            owner=self.alice, account_type="current", balance=Decimal("200.00")
        )
        self.bob = User.objects.create_user(
            username="bob@example.test",
            email="bob@example.test",
            password="StrongPass!12345",
            first_name="Bob",
        )
        bob_profile = CustomerProfile.objects.create(user=self.bob)
        bob_profile.set_pin("135790")
        bob_profile.save(update_fields=["transaction_pin"])
        self.b1 = BankAccount.objects.create(owner=self.bob, balance=Decimal("50.00"))
        self.client.force_authenticate(self.alice)

    def test_registration_and_login(self):
        r = self.client.post(
            "/api/auth/register/",
            {
                "first_name": "New",
                "last_name": "User",
                "email": "new@example.test",
                "password": "ComplexPass!123",
                "confirm_password": "ComplexPass!123",
                "transaction_pin": "998877",
                "confirm_transaction_pin": "998877",
            },
            format="json",
        )
        self.assertEqual(r.status_code, 201)
        self.assertTrue(User.objects.filter(email="new@example.test").exists())
        self.client.logout()
        r = self.client.post(
            "/api/auth/token/",
            {"username": "alice@example.test", "password": "StrongPass!12345"},
            format="json",
        )
        self.assertEqual(r.status_code, 200)
        self.assertIn("access", r.data)

    def test_registration_rejects_invalid_demo_pin_length(self):
        response = self.client.post(
            "/api/auth/register/",
            {
                "first_name": "New",
                "last_name": "Customer",
                "email": "short-pin@example.test",
                "password": "ComplexPass!456",
                "confirm_password": "ComplexPass!456",
                "transaction_pin": "1234",
                "confirm_transaction_pin": "1234",
            },
            format="json",
        )
        self.assertEqual(response.status_code, 400)

    def test_beneficiary_create_is_validated_and_duplicate_safe(self):
        payload = {"account_number": self.b1.account_number, "nickname": "Bob"}
        first = self.client.post("/api/beneficiaries/", payload, format="json")
        second = self.client.post("/api/beneficiaries/", payload, format="json")
        self.assertEqual(first.status_code, 201)
        self.assertEqual(second.status_code, 201)
        self.assertEqual(Beneficiary.objects.filter(owner=self.alice).count(), 1)
        invalid = self.client.post(
            "/api/beneficiaries/",
            {"account_number": "999999999999", "nickname": "Unknown"},
            format="json",
        )
        self.assertEqual(invalid.status_code, 400)

    def test_balance_cannot_be_changed_through_account_api(self):
        response = self.client.patch(
            f"/api/accounts/{self.a1.id}/",
            {"balance": "999999.00"},
            format="json",
        )
        self.assertIn(response.status_code, (200, 400))
        self.a1.refresh_from_db()
        self.assertEqual(self.a1.balance, Decimal("1000.00"))

    def test_account_creation_and_scoping(self):
        r = self.client.post(
            "/api/accounts/", {"account_type": "savings"}, format="json"
        )
        self.assertEqual(r.status_code, 201)
        self.assertEqual(BankAccount.objects.filter(owner=self.alice).count(), 3)
        other = self.client.get(f"/api/accounts/{self.b1.id}/")
        self.assertEqual(other.status_code, 404)

    def test_transfer_updates_both_balances_and_ledger_atomically(self):
        Beneficiary.objects.create(owner=self.alice, account=self.b1)
        r = self.client.post(
            "/api/transfer/",
            {
                "from_account_id": self.a1.id,
                "account_number": self.b1.account_number,
                "amount": "125.50",
                "transaction_pin": "246810",
                "idempotency_key": "5a82a348-7dae-4ba8-a1e3-5744e919f466",
            },
            format="json",
        )
        self.assertEqual(r.status_code, 201)
        self.a1.refresh_from_db()
        self.b1.refresh_from_db()
        self.assertEqual(self.a1.balance, Decimal("874.50"))
        self.assertEqual(self.b1.balance, Decimal("175.50"))
        self.assertEqual(TransactionLedger.objects.count(), 2)

    def test_transfer_rejects_insufficient_funds(self):
        Beneficiary.objects.create(owner=self.alice, account=self.b1)
        r = self.client.post(
            "/api/transfer/",
            {
                "from_account_id": self.a1.id,
                "account_number": self.b1.account_number,
                "amount": "9999.00",
                "transaction_pin": "246810",
                "idempotency_key": "b3d3ae4d-9b92-4bc5-a03d-4d9e753661b2",
            },
            format="json",
        )
        self.assertEqual(r.status_code, 400)
        self.a1.refresh_from_db()
        self.b1.refresh_from_db()
        self.assertEqual(self.a1.balance, Decimal("1000.00"))
        self.assertEqual(self.b1.balance, Decimal("50.00"))
        self.assertEqual(Transaction.objects.filter(status="failed").count(), 1)

    def test_frozen_or_foreign_sender_accounts_cannot_transfer(self):
        Beneficiary.objects.create(owner=self.alice, account=self.b1)
        payload = {
            "from_account_id": self.a1.id,
            "account_number": self.b1.account_number,
            "amount": "25.00",
            "transaction_pin": "246810",
            "idempotency_key": "a56e2dd5-02a6-4518-880a-822d40173660",
        }
        self.a1.status = BankAccount.Status.FROZEN
        self.a1.save(update_fields=["status"])
        frozen = self.client.post("/api/transfer/", payload, format="json")
        self.assertEqual(frozen.status_code, 400)

        self.a1.status = BankAccount.Status.ACTIVE
        self.a1.save(update_fields=["status"])
        payload["from_account_id"] = self.b1.id
        payload["idempotency_key"] = "a56e2dd5-02a6-4518-880a-822d40173661"
        foreign = self.client.post("/api/transfer/", payload, format="json")
        self.assertEqual(foreign.status_code, 400)
        self.a1.refresh_from_db()
        self.b1.refresh_from_db()
        self.assertEqual(self.a1.balance, Decimal("1000.00"))
        self.assertEqual(self.b1.balance, Decimal("50.00"))

    def test_duplicate_idempotency_key_does_not_charge_twice(self):
        Beneficiary.objects.create(owner=self.alice, account=self.b1)
        payload = {
            "from_account_id": self.a1.id,
            "account_number": self.b1.account_number,
            "amount": "100.00",
            "transaction_pin": "246810",
            "idempotency_key": "688e6542-8177-4796-aeba-81c99dd35617",
        }
        self.assertEqual(
            self.client.post("/api/transfer/", payload, format="json").status_code, 201
        )
        self.assertEqual(
            self.client.post("/api/transfer/", payload, format="json").status_code, 200
        )
        replay_with_wrong_pin = {**payload, "transaction_pin": "000000"}
        self.assertEqual(
            self.client.post(
                "/api/transfer/", replay_with_wrong_pin, format="json"
            ).status_code,
            403,
        )
        self.a1.refresh_from_db()
        self.assertEqual(self.a1.balance, Decimal("900.00"))
        self.assertEqual(Transaction.objects.count(), 1)

    def test_deposit_and_withdrawal(self):
        r = self.client.post(
            "/api/cash/",
            {
                "kind": "deposit",
                "account_id": self.a1.id,
                "amount": "45.25",
                "transaction_pin": "246810",
                "idempotency_key": "1de88800-a82f-4bdd-9377-404139c6c5a0",
            },
            format="json",
        )
        self.assertEqual(r.status_code, 201)
        self.a1.refresh_from_db()
        self.assertEqual(self.a1.balance, Decimal("1045.25"))
        r = self.client.post(
            "/api/cash/",
            {
                "kind": "withdrawal",
                "account_id": self.a1.id,
                "amount": "50.00",
                "transaction_pin": "246810",
                "idempotency_key": "dc81dc52-b87b-45f2-96da-4112ae7aab03",
            },
            format="json",
        )
        self.assertEqual(r.status_code, 201)
        self.a1.refresh_from_db()
        self.assertEqual(self.a1.balance, Decimal("995.25"))
        dashboard = self.client.get("/api/dashboard/")
        self.assertEqual(dashboard.status_code, 200)
        self.assertEqual(Decimal(dashboard.data["total_deposits"]), Decimal("45.25"))
        self.assertEqual(Decimal(dashboard.data["total_withdrawals"]), Decimal("50.00"))
        self.assertEqual(len(dashboard.data["weekly_cashflow"]), 7)

    def test_pin_hash_is_not_exposed_by_profile_api(self):
        response = self.client.get("/api/profile/")
        self.assertEqual(response.status_code, 200)
        self.assertNotIn("transaction_pin", response.data)

    def test_duplicate_cash_action_is_idempotent(self):
        payload = {
            "kind": "deposit",
            "account_id": self.a1.id,
            "amount": "30.00",
            "transaction_pin": "246810",
            "idempotency_key": "68fb8f5a-2ad1-48b7-bcc2-7888830b592b",
        }
        self.assertEqual(
            self.client.post("/api/cash/", payload, format="json").status_code, 201
        )
        self.assertEqual(
            self.client.post("/api/cash/", payload, format="json").status_code, 200
        )
        self.a1.refresh_from_db()
        self.assertEqual(self.a1.balance, Decimal("1030.00"))
        self.assertEqual(Transaction.objects.count(), 1)

    def test_bill_payment_debits_and_creates_transaction(self):
        r = self.client.post(
            "/api/bills/",
            {
                "category": "electricity",
                "consumer_number": "ELEC-42",
                "account_id": self.a1.id,
                "amount": "125.75",
            },
            format="json",
        )
        self.assertEqual(r.status_code, 201)
        self.a1.refresh_from_db()
        self.assertEqual(self.a1.balance, Decimal("874.25"))
        self.assertEqual(Transaction.objects.filter(kind="bill_payment").count(), 1)

    def test_scheduled_bill_does_not_debit_until_due(self):
        from django.utils import timezone

        future = (timezone.localdate() + timezone.timedelta(days=7)).isoformat()
        r = self.client.post(
            "/api/bills/",
            {
                "category": "water",
                "consumer_number": "W-1",
                "account_id": self.a1.id,
                "amount": "50.00",
                "scheduled_for": future,
            },
            format="json",
        )
        self.assertEqual(r.status_code, 201)
        self.a1.refresh_from_db()
        self.assertEqual(self.a1.balance, Decimal("1000.00"))
        self.assertEqual(Transaction.objects.get(kind="bill_payment").status, "pending")

    def test_loan_application(self):
        r = self.client.post(
            "/api/loans/",
            {"loan_type": "education", "amount": "250000.00", "tenure_months": 60},
            format="json",
        )
        self.assertEqual(r.status_code, 201)
        self.assertEqual(r.data["status"], "pending")
        self.assertGreater(float(r.data["monthly_emi"]), 0)

    def test_customer_can_change_transaction_pin(self):
        r = self.client.post(
            "/api/auth/pin/change/",
            {
                "current_pin": "246810",
                "new_pin": "112233",
                "confirm_pin": "112233",
            },
            format="json",
        )
        self.assertEqual(r.status_code, 200)
        transfer = {
            "from_account_id": self.a1.id,
            "account_number": self.b1.account_number,
            "amount": "1.00",
            "transaction_pin": "112233",
            "idempotency_key": "72077ec1-07bf-48a7-89fb-e6c76e43619c",
        }
        Beneficiary.objects.create(owner=self.alice, account=self.b1)
        self.assertEqual(
            self.client.post("/api/transfer/", transfer, format="json").status_code, 201
        )

    def test_customer_can_set_pin_after_registration_without_plaintext_storage(self):
        profile = self.alice.profile
        profile.transaction_pin = ""
        profile.save(update_fields=["transaction_pin"])
        response = self.client.post(
            "/api/auth/pin/setup/",
            {"new_pin": "112233", "confirm_pin": "112233"},
            format="json",
        )
        self.assertEqual(response.status_code, 201)
        profile.refresh_from_db()
        self.assertNotEqual(profile.transaction_pin, "112233")
        self.assertTrue(check_password("112233", profile.transaction_pin))
        self.assertEqual(
            self.client.post(
                "/api/auth/pin/setup/",
                {"new_pin": "112233", "confirm_pin": "112233"},
                format="json",
            ).status_code,
            400,
        )

    def test_pin_setup_requires_confirmation_and_login_password_separation(self):
        profile = self.alice.profile
        profile.transaction_pin = ""
        profile.save(update_fields=["transaction_pin"])
        mismatch = self.client.post(
            "/api/auth/pin/setup/",
            {"new_pin": "112233", "confirm_pin": "112234"},
            format="json",
        )
        self.assertEqual(mismatch.status_code, 400)
        self.assertIn("do not match", mismatch.data["detail"])
        self.alice.set_password("112233")
        self.alice.save(update_fields=["password"])
        same_as_password = self.client.post(
            "/api/auth/pin/setup/",
            {"new_pin": "112233", "confirm_pin": "112233"},
            format="json",
        )
        self.assertEqual(same_as_password.status_code, 400)

    def test_forgot_pin_reset_uses_one_time_verified_email_code(self):
        self.alice.profile.email_verified = True
        self.alice.profile.save(update_fields=["email_verified"])
        response = self.client.post("/api/auth/pin/forgot/", {}, format="json")
        self.assertEqual(response.status_code, 200)
        code = mail.outbox[-1].body.split("code is ", 1)[1].split(".", 1)[0]
        reset = self.client.post(
            "/api/auth/pin/reset/",
            {
                "reset_code": code,
                "new_pin": "654321",
                "confirm_pin": "654321",
            },
            format="json",
        )
        self.assertEqual(reset.status_code, 200)
        self.alice.profile.refresh_from_db()
        self.assertTrue(check_password("654321", self.alice.profile.transaction_pin))
        self.assertEqual(
            self.client.post(
                "/api/auth/pin/reset/",
                {
                    "reset_code": code,
                    "new_pin": "654321",
                    "confirm_pin": "654321",
                },
                format="json",
            ).status_code,
            400,
        )

    def test_five_incorrect_pin_attempts_lock_transaction_verification(self):
        payload = {
            "from_account_id": self.a1.id,
            "to_account_id": self.a2.id,
            "amount": "1.00",
            "transaction_pin": "000000",
            "idempotency_key": "0395d1d1-d672-4de1-807c-4744352eb5a5",
        }
        responses = [
            self.client.post("/api/transfer/", payload, format="json") for _ in range(5)
        ]
        self.assertEqual(
            [response.status_code for response in responses[:4]], [403] * 4
        )
        self.assertEqual(responses[4].status_code, 423)
        self.assertEqual(Transaction.objects.count(), 0)
        self.alice.profile.refresh_from_db()
        self.assertEqual(self.alice.profile.pin_failed_attempts, 5)
        self.assertIsNotNone(self.alice.profile.pin_locked_until)
        payload["transaction_pin"] = "246810"
        self.assertEqual(
            self.client.post("/api/transfer/", payload, format="json").status_code,
            423,
        )

    def test_expired_pin_lock_starts_a_fresh_attempt_window(self):
        from django.utils import timezone

        profile = self.alice.profile
        profile.pin_failed_attempts = 5
        profile.pin_locked_until = timezone.now() - timezone.timedelta(minutes=1)
        profile.save(update_fields=["pin_failed_attempts", "pin_locked_until"])
        response = self.client.post(
            "/api/transfer/",
            {
                "from_account_id": self.a1.id,
                "to_account_id": self.a2.id,
                "amount": "1.00",
                "transaction_pin": "000000",
                "idempotency_key": "0395d1d1-d672-4de1-807c-4744352eb5a6",
            },
            format="json",
        )
        self.assertEqual(response.status_code, 403)
        profile.refresh_from_db()
        self.assertEqual(profile.pin_failed_attempts, 1)
        self.assertIsNone(profile.pin_locked_until)

    def test_statement_exports_csv_and_pdf_for_customer(self):
        cash = self.client.post(
            "/api/cash/",
            {
                "kind": "deposit",
                "account_id": self.a1.id,
                "amount": "45.25",
                "transaction_pin": "246810",
                "idempotency_key": "0c361b65-f332-46be-9b9e-a70407f26000",
            },
            format="json",
        )
        self.assertEqual(cash.status_code, 201)
        query = f"from={timezone.localdate()}&to={timezone.localdate()}&account_id={self.a1.id}"
        csv_response = self.client.get(f"/api/statement/?{query}")
        self.assertEqual(csv_response["Content-Type"], "text/csv")
        self.assertIn(cash.data["reference"].encode(), csv_response.content)
        self.assertIn(b"Opening balance", csv_response.content)
        self.assertIn(b"1000.00", csv_response.content)
        self.assertIn(b"1045.25", csv_response.content)
        pdf_response = self.client.get(f"/api/statement/?output=pdf&{query}")
        self.assertEqual(
            pdf_response["Content-Type"], "application/pdf", pdf_response.content[:600]
        )
        self.assertTrue(pdf_response.content.startswith(b"%PDF"))

    def test_minimum_balance_is_enforced(self):
        self.a1.minimum_balance = Decimal("900.00")
        self.a1.save()
        r = self.client.post(
            "/api/cash/",
            {
                "kind": "withdrawal",
                "account_id": self.a1.id,
                "amount": "150.00",
                "transaction_pin": "246810",
                "idempotency_key": "d244c790-f1e7-4958-9815-c45aa50f774f",
            },
            format="json",
        )
        self.assertEqual(r.status_code, 400)
        self.a1.refresh_from_db()
        self.assertEqual(self.a1.balance, Decimal("1000.00"))

    def test_daily_withdrawal_limit_is_enforced(self):
        self.a1.balance = Decimal("1000.00")
        self.a1.save(update_fields=["balance"])
        with mock_patch.dict("os.environ", {"DAILY_WITHDRAWAL_LIMIT": "100"}):
            response = self.client.post(
                "/api/cash/",
                {
                    "kind": "withdrawal",
                    "account_id": self.a1.id,
                    "amount": "100.01",
                    "transaction_pin": "246810",
                    "idempotency_key": "86ef63ba-f03d-43e7-87bc-7c19c05e4c51",
                },
                format="json",
            )
        self.assertEqual(response.status_code, 400)
        self.a1.refresh_from_db()
        self.assertEqual(self.a1.balance, Decimal("1000.00"))

    def test_admin_metrics_requires_staff(self):
        self.assertEqual(self.client.get("/api/admin/overview/").status_code, 403)
        self.alice.is_staff = True
        self.alice.save()
        response = self.client.get("/api/admin/overview/")
        self.assertEqual(response.status_code, 200)
        self.assertIn("transfers", response.data)
        self.assertIn("transaction_volume", response.data)

    def test_customer_cannot_read_another_customer_transactions(self):
        tx = Transaction.objects.create(
            sender=self.b1,
            initiated_by=self.bob,
            kind="withdrawal",
            amount=Decimal("10.00"),
        )
        response = self.client.get("/api/transactions/")
        self.assertNotIn(tx.id, [x["id"] for x in response.data["results"]])

    def test_transaction_history_is_paginated_and_account_scoped(self):
        response = self.client.get(
            f"/api/transactions/?page_size=1&account_id={self.a1.id}"
        )
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.data["count"], 0)
        self.assertEqual(response.data["results"], [])
        self.assertIn("next", response.data)

    def test_refresh_token_logout_revokes_refresh(self):
        token = str(RefreshToken.for_user(self.alice))
        r = self.client.post("/api/auth/logout/", {"refresh": token}, format="json")
        self.assertEqual(r.status_code, 205)
        r = self.client.post("/api/auth/refresh/", {"refresh": token}, format="json")
        self.assertEqual(r.status_code, 401)

    def test_legacy_bcrypt_pin_upgrades_to_django_password_hash(self):
        profile = self.alice.profile
        profile.transaction_pin = bcrypt.hashpw(b"246810", bcrypt.gensalt()).decode(
            "ascii"
        )
        profile.save(update_fields=["transaction_pin"])
        self.assertTrue(profile.check_pin("246810"))
        profile.refresh_from_db()
        self.assertTrue(check_password("246810", profile.transaction_pin))

    def test_wrong_pin_does_not_change_either_transfer_balance(self):
        Beneficiary.objects.create(owner=self.alice, account=self.b1)
        response = self.client.post(
            "/api/transfer/",
            {
                "from_account_id": self.a1.id,
                "account_number": self.b1.account_number,
                "amount": "100.00",
                "transaction_pin": "111111",
                "idempotency_key": "86ef63ba-f03d-43e7-87bc-7c19c05e4c50",
            },
            format="json",
        )
        self.assertEqual(response.status_code, 403)
        self.a1.refresh_from_db()
        self.b1.refresh_from_db()
        self.assertEqual(self.a1.balance, Decimal("1000.00"))
        self.assertEqual(self.b1.balance, Decimal("50.00"))
        self.assertTrue(check_password("246810", self.alice.profile.transaction_pin))

    def test_seed_demo_creates_required_bcrypt_customers_and_admin(self):
        call_command("seed_demo", verbosity=0)
        customer_a = User.objects.get(username="customer1@demobank.test")
        customer_b = User.objects.get(username="customer2@demobank.test")
        admin = User.objects.get(username="admin@demobank.test")
        account_a = BankAccount.objects.get(owner=customer_a)
        account_b = BankAccount.objects.get(owner=customer_b)

        self.assertTrue(customer_a.check_password("Demo@123"))
        self.assertTrue(customer_b.check_password("Demo@123"))
        self.assertTrue(admin.check_password("Admin@123"))
        self.assertTrue(admin.is_staff)
        self.assertTrue(customer_a.profile.check_pin("123456"))
        self.assertTrue(customer_b.profile.check_pin("123456"))
        self.assertTrue(check_password("123456", customer_a.profile.transaction_pin))
        self.assertEqual(account_a.account_number, "100000000001")
        self.assertEqual(account_b.account_number, "100000000002")
        self.assertEqual(account_a.balance, Decimal("10000.00"))
        self.assertEqual(account_b.balance, Decimal("5000.00"))

        self.client.force_authenticate(customer_a)
        payload = {
            "from_account_id": account_a.id,
            "account_number": account_b.account_number,
            "amount": "2000.00",
            "transaction_pin": "123456",
            "idempotency_key": "3a796f19-6384-46f6-9c42-4f95de19d572",
        }
        transfer = self.client.post("/api/transfer/", payload, format="json")
        self.assertEqual(transfer.status_code, 201, transfer.data)
        account_a.refresh_from_db()
        account_b.refresh_from_db()
        self.assertEqual(account_a.balance, Decimal("8000.00"))
        self.assertEqual(account_b.balance, Decimal("7000.00"))
        self.assertEqual(
            Transaction.objects.filter(reference=transfer.data["reference"]).count(), 1
        )
        self.assertEqual(
            self.client.post("/api/transfer/", payload, format="json").status_code, 200
        )
        self.assertEqual(Transaction.objects.filter(kind="transfer").count(), 1)

        wrong_pin_payload = {
            **payload,
            "amount": "100.00",
            "transaction_pin": "111111",
            "idempotency_key": "2a696f19-6384-46f6-9c42-4f95de19d571",
        }
        self.assertEqual(
            self.client.post(
                "/api/transfer/", wrong_pin_payload, format="json"
            ).status_code,
            403,
        )
        account_a.refresh_from_db()
        account_b.refresh_from_db()
        self.assertEqual(account_a.balance, Decimal("8000.00"))
        self.assertEqual(account_b.balance, Decimal("7000.00"))

        account_a.balance = Decimal("1.00")
        account_a.save(update_fields=["balance"])
        customer_a.set_password("ChangedDemoPass!23")
        customer_a.save(update_fields=["password"])
        customer_a.profile.set_pin("987654")
        customer_a.profile.save(update_fields=["transaction_pin"])
        call_command("seed_demo", verbosity=0)
        account_a.refresh_from_db()
        customer_a.refresh_from_db()
        customer_a.profile.refresh_from_db()
        self.assertEqual(account_a.balance, Decimal("1.00"))
        self.assertTrue(customer_a.check_password("ChangedDemoPass!23"))
        self.assertTrue(customer_a.profile.check_pin("987654"))
