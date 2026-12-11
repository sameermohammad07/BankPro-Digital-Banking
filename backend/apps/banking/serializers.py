from decimal import Decimal
from django.contrib.auth import get_user_model
from django.contrib.auth.password_validation import validate_password
from django.utils import timezone
from rest_framework import serializers
from .models import (
    CustomerProfile,
    BankAccount,
    Beneficiary,
    Transaction,
    BillPayment,
    LoanApplication,
    DepositProduct,
    BankCard,
    Notification,
)

User = get_user_model()


class RegisterSerializer(serializers.ModelSerializer):
    password = serializers.CharField(write_only=True, validators=[validate_password])
    confirm_password = serializers.CharField(write_only=True)
    phone = serializers.CharField(write_only=True, required=False, allow_blank=True)
    address = serializers.CharField(write_only=True, required=False, allow_blank=True)
    date_of_birth = serializers.DateField(
        write_only=True, required=False, allow_null=True
    )
    gender = serializers.CharField(write_only=True, required=False, allow_blank=True)
    pan_number = serializers.CharField(
        write_only=True, required=False, allow_blank=True, max_length=10
    )
    transaction_pin = serializers.CharField(write_only=True, min_length=6, max_length=6)
    confirm_transaction_pin = serializers.CharField(
        write_only=True, min_length=6, max_length=6
    )

    class Meta:
        model = User
        fields = [
            "first_name",
            "last_name",
            "email",
            "password",
            "confirm_password",
            "phone",
            "address",
            "date_of_birth",
            "gender",
            "pan_number",
            "transaction_pin",
            "confirm_transaction_pin",
        ]

    def validate_email(self, value):
        value = value.lower().strip()
        if User.objects.filter(username=value).exists():
            raise serializers.ValidationError(
                "An account with this email already exists."
            )
        return value

    def validate(self, attrs):
        if attrs["password"] != attrs.pop("confirm_password"):
            raise serializers.ValidationError(
                {"confirm_password": "Passwords do not match."}
            )
        pin = attrs["transaction_pin"]
        if not pin.isascii() or not pin.isdigit():
            raise serializers.ValidationError(
                {"transaction_pin": "PIN must contain digits only."}
            )
        if pin != attrs["confirm_transaction_pin"]:
            raise serializers.ValidationError(
                {"confirm_transaction_pin": "Transaction PINs do not match."}
            )
        if pin == attrs["password"]:
            raise serializers.ValidationError(
                {"transaction_pin": "Transaction PIN must differ from your password."}
            )
        pan = attrs.get("pan_number", "").upper()
        if pan and (
            len(pan) != 10
            or not (pan[:5].isalpha() and pan[5:9].isdigit() and pan[9].isalpha())
        ):
            raise serializers.ValidationError(
                {"pan_number": "Enter a valid demo PAN format, such as ABCDE1234F."}
            )
        return attrs

    def create(self, attrs):
        pin = attrs.pop("transaction_pin")
        attrs.pop("confirm_transaction_pin")
        phone = attrs.pop("phone", "")
        address = attrs.pop("address", "")
        dob = attrs.pop("date_of_birth", None)
        gender = attrs.pop("gender", "")
        pan = attrs.pop("pan_number", "").upper()
        attrs.pop("confirm_password", None)
        email = attrs.pop("email")
        user = User.objects.create_user(username=email, email=email, **attrs)
        profile = CustomerProfile.objects.create(
            user=user,
            phone=phone,
            address=address,
            date_of_birth=dob,
            gender=gender,
            pan_number=pan,
        )
        profile.set_pin(pin)
        profile.save(update_fields=["transaction_pin"])
        BankAccount.objects.create(owner=user, account_type="savings")
        return user


class ProfileSerializer(serializers.ModelSerializer):
    phone = serializers.CharField(
        source="profile.phone", required=False, allow_blank=True
    )
    address = serializers.CharField(
        source="profile.address", required=False, allow_blank=True
    )
    date_of_birth = serializers.DateField(
        source="profile.date_of_birth", required=False, allow_null=True
    )
    gender = serializers.CharField(
        source="profile.gender", required=False, allow_blank=True
    )
    pan_number = serializers.CharField(
        source="profile.pan_number", required=False, allow_blank=True
    )

    class Meta:
        model = User
        fields = [
            "first_name",
            "last_name",
            "email",
            "phone",
            "address",
            "date_of_birth",
            "gender",
            "pan_number",
        ]
        read_only_fields = ["email"]

    def validate_pan_number(self, value):
        value = value.upper()
        if value and (
            len(value) != 10
            or not (value[:5].isalpha() and value[5:9].isdigit() and value[9].isalpha())
        ):
            raise serializers.ValidationError(
                "Enter a valid demo PAN format, such as ABCDE1234F."
            )
        return value

    def update(self, instance, validated):
        profile_data = validated.pop("profile", {})
        for key, value in validated.items():
            setattr(instance, key, value)
        instance.save()
        for key, value in profile_data.items():
            setattr(instance.profile, key, value)
        instance.profile.save()
        return instance


class AccountSerializer(serializers.ModelSerializer):
    class Meta:
        model = BankAccount
        fields = [
            "id",
            "account_number",
            "account_type",
            "balance",
            "minimum_balance",
            "ifsc",
            "status",
            "created_at",
        ]
        read_only_fields = ["account_number", "balance", "ifsc", "status", "created_at"]

    def create(self, validated):
        return BankAccount.objects.create(**validated)


class BeneficiarySerializer(serializers.ModelSerializer):
    account_number = serializers.RegexField(
        regex=r"^\d{12,14}$", write_only=True, trim_whitespace=True
    )
    name = serializers.CharField(source="account.owner.get_full_name", read_only=True)
    masked_account = serializers.SerializerMethodField()

    class Meta:
        model = Beneficiary
        fields = [
            "id",
            "nickname",
            "account_number",
            "name",
            "masked_account",
            "created_at",
        ]
        read_only_fields = ["id", "created_at"]

    def get_masked_account(self, obj):
        return "•••• " + obj.account.account_number[-4:]

    def create(self, attrs):
        number = attrs.pop("account_number")
        attrs.pop("owner", None)
        request = self.context["request"]
        try:
            target = BankAccount.objects.get(account_number=number, status="active")
        except BankAccount.DoesNotExist:
            raise serializers.ValidationError(
                {"account_number": "No active BankPro account was found."}
            )
        if target.owner_id == request.user.id:
            raise serializers.ValidationError(
                {"account_number": "Choose another customer’s account."}
            )
        beneficiary, _ = Beneficiary.objects.get_or_create(
            owner=request.user, account=target, defaults=attrs
        )
        return beneficiary


class TransactionSerializer(serializers.ModelSerializer):
    sender_account = serializers.SerializerMethodField()
    receiver_account = serializers.SerializerMethodField()
    direction = serializers.SerializerMethodField()

    class Meta:
        model = Transaction
        fields = [
            "id",
            "reference",
            "kind",
            "amount",
            "status",
            "description",
            "sender_account",
            "receiver_account",
            "direction",
            "channel",
            "created_at",
        ]

    def get_sender_account(self, obj):
        return obj.sender.account_number[-4:] if obj.sender else None

    def get_receiver_account(self, obj):
        return obj.receiver.account_number[-4:] if obj.receiver else None

    def get_direction(self, obj):
        user = self.context["request"].user
        return (
            "credit"
            if obj.receiver_id
            and obj.receiver.owner_id == user.id
            and (not obj.sender_id or obj.sender.owner_id != user.id)
            else "debit"
        )


class BillPaymentSerializer(serializers.ModelSerializer):
    account_id = serializers.IntegerField(write_only=True)
    amount = serializers.DecimalField(
        max_digits=12, decimal_places=2, min_value=Decimal("1.00")
    )
    status = serializers.CharField(source="transaction.status", read_only=True)

    class Meta:
        model = BillPayment
        fields = [
            "id",
            "category",
            "consumer_number",
            "account_id",
            "amount",
            "status",
            "scheduled_for",
            "created_at",
        ]
        read_only_fields = ["id", "created_at", "status"]


class LoanSerializer(serializers.ModelSerializer):
    monthly_emi = serializers.SerializerMethodField()
    repayment_schedule = serializers.SerializerMethodField()

    class Meta:
        model = LoanApplication
        fields = [
            "id",
            "loan_type",
            "amount",
            "annual_rate",
            "tenure_months",
            "status",
            "monthly_emi",
            "repayment_schedule",
            "created_at",
        ]
        read_only_fields = ["id", "annual_rate", "status", "created_at"]

    def get_monthly_emi(self, obj):
        r = float(obj.annual_rate) / 1200
        n = obj.tenure_months
        p = float(obj.amount)
        return (
            round(p * r * (1 + r) ** n / ((1 + r) ** n - 1), 2)
            if r
            else round(p / n, 2)
        )

    def get_repayment_schedule(self, obj):
        rate = obj.annual_rate / Decimal("1200")
        n = obj.tenure_months
        balance = obj.amount
        emi = Decimal(str(self.get_monthly_emi(obj))).quantize(Decimal("0.01"))
        schedule = []
        for month in range(1, n + 1):
            interest = (balance * rate).quantize(Decimal("0.01"))
            principal = min(balance, emi - interest)
            balance = max(Decimal("0"), balance - principal)
            schedule.append(
                {
                    "month": month,
                    "emi": str((principal + interest).quantize(Decimal("0.01"))),
                    "principal": str(principal),
                    "interest": str(interest),
                    "balance": str(balance.quantize(Decimal("0.01"))),
                }
            )
        return schedule

    def validate_tenure_months(self, value):
        if value < 3 or value > 360:
            raise serializers.ValidationError(
                "Choose a tenure between 3 and 360 months."
            )
        return value

    def create(self, attrs):
        return LoanApplication.objects.create(**attrs)


class DepositSerializer(serializers.ModelSerializer):
    account_id = serializers.IntegerField(write_only=True)
    estimated_maturity = serializers.SerializerMethodField()

    class Meta:
        model = DepositProduct
        fields = [
            "id",
            "product_type",
            "principal",
            "annual_rate",
            "tenure_months",
            "maturity_date",
            "estimated_maturity",
            "status",
            "opened_at",
            "account_id",
        ]
        read_only_fields = [
            "id",
            "annual_rate",
            "maturity_date",
            "estimated_maturity",
            "status",
            "opened_at",
        ]

    def get_estimated_maturity(self, obj):
        return str(
            (
                obj.principal
                * (1 + obj.annual_rate / Decimal("1200")) ** obj.tenure_months
            ).quantize(Decimal("0.01"))
        )

    def validate_tenure_months(self, value):
        if value not in [3, 6, 12, 24, 36, 60]:
            raise serializers.ValidationError(
                "Available demo tenures: 3, 6, 12, 24, 36, or 60 months."
            )
        return value


class CardSerializer(serializers.ModelSerializer):
    masked_number = serializers.ReadOnlyField()
    account_suffix = serializers.SerializerMethodField()

    class Meta:
        model = BankCard
        fields = [
            "id",
            "account",
            "account_suffix",
            "masked_number",
            "expiry_month",
            "expiry_year",
            "status",
            "daily_limit",
            "created_at",
        ]
        read_only_fields = fields

    def get_account_suffix(self, obj):
        return obj.account.account_number[-4:]


class NotificationSerializer(serializers.ModelSerializer):
    class Meta:
        model = Notification
        fields = ["id", "title", "message", "category", "is_read", "created_at"]
        read_only_fields = fields
