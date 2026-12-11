from django.contrib import admin
from django.urls import path, include
from rest_framework.routers import DefaultRouter
from rest_framework_simplejwt.views import TokenObtainPairView, TokenRefreshView
from drf_spectacular.views import SpectacularAPIView, SpectacularSwaggerView
from apps.banking.views import (
    RegisterView,
    MeView,
    DashboardView,
    AccountViewSet,
    BeneficiaryViewSet,
    TransactionViewSet,
    TransferView,
    CashActionView,
    BillPaymentViewSet,
    LoanViewSet,
    DepositViewSet,
    CardViewSet,
    NotificationViewSet,
    ProfileView,
    AdminOverviewView,
    StatementView,
    LogoutView,
    ChangePasswordView,
    ChangePinView,
    SetupPinView,
    ForgotPinView,
    ResetPinView,
    ForgotPasswordView,
    ResetPasswordView,
    SendVerificationView,
    VerifyEmailView,
    LoginView,
)

router = DefaultRouter()
router.register("accounts", AccountViewSet, basename="accounts")
router.register("beneficiaries", BeneficiaryViewSet, basename="beneficiaries")
router.register("transactions", TransactionViewSet, basename="transactions")
router.register("bills", BillPaymentViewSet, basename="bills")
router.register("loans", LoanViewSet, basename="loans")
router.register("deposits", DepositViewSet, basename="deposits")
router.register("cards", CardViewSet, basename="cards")
router.register("notifications", NotificationViewSet, basename="notifications")
urlpatterns = [
    path("admin/", admin.site.urls),
    path("api/auth/register/", RegisterView.as_view()),
    path("api/auth/token/", LoginView.as_view()),
    path("api/auth/refresh/", TokenRefreshView.as_view()),
    path("api/auth/logout/", LogoutView.as_view()),
    path("api/auth/password/change/", ChangePasswordView.as_view()),
    path("api/auth/pin/change/", ChangePinView.as_view()),
    path("api/auth/pin/setup/", SetupPinView.as_view()),
    path("api/auth/pin/forgot/", ForgotPinView.as_view()),
    path("api/auth/pin/reset/", ResetPinView.as_view()),
    path("api/auth/password/forgot/", ForgotPasswordView.as_view()),
    path("api/auth/password/reset/", ResetPasswordView.as_view()),
    path("api/auth/email/send-verification/", SendVerificationView.as_view()),
    path("api/auth/email/verify/", VerifyEmailView.as_view()),
    path("api/me/", MeView.as_view()),
    path("api/profile/", ProfileView.as_view()),
    path("api/dashboard/", DashboardView.as_view()),
    path("api/transfer/", TransferView.as_view()),
    path("api/statement/", StatementView.as_view()),
    path("api/cash/", CashActionView.as_view()),
    path("api/admin/overview/", AdminOverviewView.as_view()),
    path("api/schema/", SpectacularAPIView.as_view(), name="schema"),
    path(
        "api/docs/",
        SpectacularSwaggerView.as_view(url_name="schema"),
        name="swagger-ui",
    ),
    path("api/", include(router.urls)),
]
