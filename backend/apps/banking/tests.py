from decimal import Decimal
from django.contrib.auth import get_user_model
from django.contrib.auth.hashers import make_password
from django.urls import reverse
from rest_framework.test import APITestCase
from django.test import override_settings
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
        self.alice = User.objects.create_user(
            username="alice@example.test",
            email="alice@example.test",
            password="StrongPass!12345",
            first_name="Alice",
        )
        CustomerProfile.objects.create(
            user=self.alice, transaction_pin=make_password("246810")
        )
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
        CustomerProfile.objects.create(
            user=self.bob, transaction_pin=make_password("135790")
        )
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
                "transaction_pin": "9988",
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
            {"current_pin": "246810", "new_pin": "1234"},
            format="json",
        )
        self.assertEqual(r.status_code, 200)
        transfer = {
            "from_account_id": self.a1.id,
            "account_number": self.b1.account_number,
            "amount": "1.00",
            "transaction_pin": "1234",
            "idempotency_key": "72077ec1-07bf-48a7-89fb-e6c76e43619c",
        }
        Beneficiary.objects.create(owner=self.alice, account=self.b1)
        self.assertEqual(
            self.client.post("/api/transfer/", transfer, format="json").status_code, 201
        )

    def test_statement_exports_csv_and_pdf_for_customer(self):
        tx = Transaction.objects.create(
            sender=self.a1,
            initiated_by=self.alice,
            kind="withdrawal",
            amount=Decimal("10.00"),
            description="Demo",
        )
        csv_response = self.client.get("/api/statement/")
        self.assertEqual(csv_response["Content-Type"], "text/csv")
        self.assertIn(tx.reference.encode(), csv_response.content)
        pdf_response = self.client.get("/api/statement/?output=pdf")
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

    def test_admin_metrics_requires_staff(self):
        self.assertEqual(self.client.get("/api/admin/overview/").status_code, 403)
        self.alice.is_staff = True
        self.alice.save()
        self.assertEqual(self.client.get("/api/admin/overview/").status_code, 200)

    def test_customer_cannot_read_another_customer_transactions(self):
        tx = Transaction.objects.create(
            sender=self.b1,
            initiated_by=self.bob,
            kind="withdrawal",
            amount=Decimal("10.00"),
        )
        self.assertNotIn(
            tx.id, [x["id"] for x in self.client.get("/api/transactions/").data]
        )

    def test_refresh_token_logout_revokes_refresh(self):
        token = str(RefreshToken.for_user(self.alice))
        r = self.client.post("/api/auth/logout/", {"refresh": token}, format="json")
        self.assertEqual(r.status_code, 205)
        r = self.client.post("/api/auth/refresh/", {"refresh": token}, format="json")
        self.assertEqual(r.status_code, 401)
