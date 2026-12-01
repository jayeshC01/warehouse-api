import os
import time
from datetime import timedelta
from io import StringIO
from unittest import mock

from django.core.cache import cache
from django.core.management import call_command
from django.core.management.base import CommandError
from django.utils import timezone
from rest_framework.exceptions import ValidationError
from rest_framework.test import APITestCase
from rest_framework.throttling import UserRateThrottle

from warehouse.model.constants.user_constants import AccountStatus, Role
from warehouse.model.db.auth_token import AuthToken
from warehouse.model.db.login_attempt import LoginAttempt
from warehouse.model.db.user import User
from warehouse.resources.error_handler import error_handler
from warehouse.security import login_attempt_guard, password_encoder

PASSWORD = "correct-horse-battery-1"


def create_user(username: str, role: str) -> User:
    return User.objects.create(
        username=username, password_hash=password_encoder.encode(PASSWORD), role=role, status=AccountStatus.ACTIVE
    )


class AuthTestCase(APITestCase):
    @classmethod
    def setUpTestData(cls):
        cls.admin = create_user("admin1", Role.ADMIN)
        cls.auditor = create_user("auditor1", Role.AUDITOR)
        cls.technician = create_user("tech1", Role.TECHNICIAN)

    def setUp(self):
        LoginAttempt.objects.all().delete()
        cache.clear()

    def login(self, username, password=PASSWORD):
        return self.client.post("/api/auth/login/", {"username": username, "password": password}, format="json")

    def token_of(self, user) -> str:
        # Logins made only to get a token shouldn't count towards the lockout or the request limits
        LoginAttempt.objects.all().delete()
        cache.clear()
        response = self.login(user.username)
        self.assertEqual(response.status_code, 200, response.content)
        return response.json()["token"]

    def use_token_of(self, user):
        self.use_token(self.token_of(user))

    def use_token(self, token: str | None):
        self.client.credentials(**({"HTTP_AUTHORIZATION": f"Token {token}"} if token else {}))


class AuthTest(AuthTestCase):
    def test_correct_login_gives_a_working_token(self):
        response = self.login("tech1")
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.json()["user"]["role"], "TECHNICIAN")

        self.use_token(response.json()["token"])
        self.assertEqual(self.client.get("/api/auth/me/").json()["username"], "tech1")

    def test_wrong_password_is_refused(self):
        response = self.login("tech1", "not-the-password")
        self.assertEqual(response.status_code, 401)
        self.assertEqual(response.json()["code"], "INVALID_CREDENTIALS")

    def test_username_is_case_insensitive(self):
        self.assertEqual(self.login("TECH1").json()["user"]["username"], "tech1")

    def test_three_failed_logins_lock_that_username_for_a_minute(self):
        statuses = [self.login("tech1", "wrong-password-x").status_code for _ in range(3)]
        self.assertEqual(statuses, [401, 401, 401])

        locked = self.login("tech1")
        self.assertEqual((locked.status_code, locked.json()["code"]), (429, "LOGIN_LOCKED"))
        self.assertEqual(locked["Retry-After"], "60")
        self.assertEqual(self.login("auditor1").status_code, 200)

        real_time = time.time()
        with mock.patch.object(login_attempt_guard, "time") as fake_time:
            fake_time.time.return_value = real_time + 61
            self.assertEqual(self.login("tech1").status_code, 200)

    def test_successful_login_resets_the_failed_count(self):
        for _ in range(2):
            self.login("tech1", "wrong-password-x")
        self.assertEqual(self.login("tech1").status_code, 200)
        for _ in range(2):
            self.login("TECH1", "wrong-password-x")
        self.assertEqual(self.login("tech1").status_code, 200)

    def test_lockout_cannot_be_bypassed_with_a_forged_client_ip(self):
        for i in range(3):
            self.client.post("/api/auth/login/", {"username": "tech1", "password": "wrong-password-x"},
                             format="json", HTTP_X_FORWARDED_FOR=f"10.0.0.{i}")
        response = self.client.post("/api/auth/login/", {"username": "tech1", "password": PASSWORD},
                                    format="json", HTTP_X_FORWARDED_FOR="10.0.0.99")
        self.assertEqual(response.status_code, 429)

    def test_request_without_a_token_is_refused(self):
        self.assertEqual(self.client.get("/api/auth/me/").status_code, 401)

    def test_expired_token_is_refused(self):
        self.use_token_of(self.technician)
        AuthToken.objects.update(expires_at=timezone.now() - timedelta(seconds=1))
        response = self.client.get("/api/auth/me/")
        self.assertEqual(response.status_code, 401)
        self.assertEqual(response.json()["code"], "SESSION_EXPIRED")

    def test_token_stops_working_after_logout(self):
        self.use_token_of(self.technician)
        self.assertEqual(self.client.post("/api/auth/logout/").status_code, 204)
        self.assertEqual(self.client.get("/api/auth/me/").status_code, 401)


    def test_blocking_a_user_stops_their_token_immediately(self):
        self.use_token_of(self.technician)
        User.objects.filter(pk=self.technician.pk).update(status=AccountStatus.BLOCKED)

        response = self.client.get("/api/auth/me/")
        self.assertEqual(response.status_code, 401)
        self.assertEqual(response.json()["code"], "ACCOUNT_BLOCKED")

    def test_blocked_user_cannot_log_in(self):
        User.objects.filter(pk=self.technician.pk).update(status=AccountStatus.BLOCKED)
        self.assertEqual(self.login("tech1").json()["code"], "ACCOUNT_BLOCKED")

    def test_role_change_applies_to_an_existing_token(self):
        self.use_token_of(self.technician)
        User.objects.filter(pk=self.technician.pk).update(role=Role.AUDITOR)
        self.assertEqual(self.client.get("/api/auth/me/").json()["role"], "AUDITOR")


    def test_each_role_gets_the_expected_status_on_each_route(self):
        # Login with an empty body is a 400, i.e. it got past authentication
        expected = {
            ("post", "/api/auth/login/"): {None: 400, "admin": 400, "auditor": 400, "technician": 400},
            ("get", "/api/auth/me/"): {None: 401, "admin": 200, "auditor": 200, "technician": 200},
            ("post", "/api/auth/logout/"): {None: 401, "admin": 204, "auditor": 204, "technician": 204},
        }
        users = {"admin": self.admin, "auditor": self.auditor, "technician": self.technician}
        for (method, path), by_caller in expected.items():
            for caller, status in by_caller.items():
                with self.subTest(method=method, path=path, caller=caller or "anonymous"):
                    LoginAttempt.objects.all().delete()
                    self.use_token(None)
                    if caller:
                        self.use_token_of(users[caller])
                    response = getattr(self.client, method)(path, {}, format="json")
                    self.assertEqual(response.status_code, status, response.content)


    SEED_ENV = {
        "EVAL_ADMIN_USERNAME": "demo_admin",
        "EVAL_ADMIN_PASSWORD": "admin-pass-123456",
        "EVAL_AUDITOR_USERNAME": "demo_auditor",
        "EVAL_AUDITOR_PASSWORD": "auditor-pass-123456",
        "EVAL_TECHNICIAN_USERNAME": "demo_technician",
        "EVAL_TECHNICIAN_PASSWORD": "technician-pass-123456",
    }

    def seed(self, **overrides) -> str:
        out = StringIO()
        with mock.patch.dict(os.environ, {**self.SEED_ENV, **overrides}):
            call_command("seed_demo", stdout=out)
        return out.getvalue()

    def test_seed_creates_the_three_demo_accounts_that_can_log_in(self):
        output = self.seed()
        demo_roles = dict(User.objects.filter(username__startswith="demo_").values_list("username", "role"))
        self.assertEqual(
            demo_roles, {"demo_admin": "ADMIN", "demo_auditor": "AUDITOR", "demo_technician": "TECHNICIAN"}
        )
        self.assertEqual(self.login("demo_auditor", "auditor-pass-123456").status_code, 200)
        self.assertNotIn("pass-123456", output)

    def test_seed_rerun_restores_demo_accounts_without_duplicates_or_touching_others(self):
        self.seed()
        User.objects.filter(username="demo_technician").update(status=AccountStatus.BLOCKED, role=Role.AUDITOR)

        self.seed(EVAL_TECHNICIAN_PASSWORD="a-new-password-7890")

        self.assertEqual(User.objects.count(), 6)
        demo = User.objects.get(username="demo_technician")
        self.assertEqual((demo.status, demo.role), ("ACTIVE", "TECHNICIAN"))
        self.assertEqual(self.login("demo_technician", "a-new-password-7890").status_code, 200)
        self.assertEqual(self.login("tech1").status_code, 200)

    def test_seed_rerun_ends_old_sessions_only_when_the_password_changes(self):
        self.seed()
        old_token = self.login("demo_technician", "technician-pass-123456").json()["token"]
        version = User.objects.get(username="demo_technician").version

        output = self.seed()
        self.assertIn("TECHNICIAN account 'demo_technician' already up to date.", output)
        self.use_token(old_token)
        self.assertEqual(self.client.get("/api/auth/me/").status_code, 200)

        self.seed(EVAL_TECHNICIAN_PASSWORD="a-new-password-7890")
        self.assertEqual(User.objects.get(username="demo_technician").version, version + 1)
        self.assertEqual(self.client.get("/api/auth/me/").status_code, 401)

    def test_seed_rejects_bad_demo_usernames_before_writing(self):
        for overrides, message in [
            ({"EVAL_ADMIN_USERNAME": "Demo", "EVAL_AUDITOR_USERNAME": "demo"}, "must be different (ignoring case)"),
            ({"EVAL_AUDITOR_USERNAME": "   "}, "EVAL_AUDITOR_USERNAME"),
            ({"EVAL_AUDITOR_USERNAME": "has space"}, "EVAL_AUDITOR_USERNAME: use 3-150"),
        ]:
            with self.subTest(overrides=overrides), self.assertRaisesMessage(CommandError, message):
                self.seed(**overrides)
        self.assertFalse(User.objects.filter(username__istartswith="demo").exists())

    def test_validation_errors_of_any_shape_become_a_400(self):
        details = [{"field": "plain string"}, {"field": {"nested": ["inner message"]}}, ["top level"], {"field": []}]
        for detail in details:
            with self.subTest(detail=detail):
                response = error_handler.handle(ValidationError(detail))
                self.assertEqual(response.status_code, 400)

    def test_chunked_request_body_is_refused(self):
        response = self.client.post("/api/auth/login/", "{}", content_type="application/json",
                                    HTTP_TRANSFER_ENCODING="chunked")
        self.assertEqual((response.status_code, response.json()["code"]), (411, "LENGTH_REQUIRED"))

    def test_daily_cleanup_deletes_expired_tokens_and_old_failed_logins(self):
        self.token_of(self.technician)
        expired = self.token_of(self.auditor)
        AuthToken.objects.filter(user=self.auditor).update(expires_at=timezone.now() - timedelta(seconds=1))
        self.login("tech1", "wrong-password-x")
        self.login("auditor1", "wrong-password-x")
        LoginAttempt.objects.filter(attempt_key__startswith="tech1").update(
            last_failure_at=timezone.now() - timedelta(minutes=16))

        output = StringIO()
        call_command("daily_cleanup", stdout=output)

        self.assertIn("Daily cleanup done.", output.getvalue())
        self.assertEqual([k.split("|")[0] for k in LoginAttempt.objects.values_list("attempt_key", flat=True)],
                         ["auditor1"])
        self.assertEqual(list(AuthToken.objects.values_list("user__username", flat=True)), ["tech1"])
        self.use_token(expired)
        self.assertEqual(self.client.get("/api/auth/me/").status_code, 401)

    def test_too_many_requests_are_refused_with_retry_after(self):
        self.use_token_of(self.auditor)
        with mock.patch.dict(UserRateThrottle.THROTTLE_RATES, {"user": "2/min"}):
            responses = [self.client.get("/api/auth/me/") for _ in range(3)]
        self.assertEqual([r.status_code for r in responses], [200, 200, 429])
        self.assertEqual(responses[2].json()["code"], "RATE_LIMITED")
        self.assertTrue(1 <= int(responses[2]["Retry-After"]) <= 60)

    def test_api_responses_are_not_cached(self):
        response = self.login("tech1")
        self.assertEqual(response["Cache-Control"], "no-store")

    def test_oversized_request_body_is_refused(self):
        body = '{"username": "tech1", "password": "' + "x" * 70_000 + '"}'
        response = self.client.post("/api/auth/login/", body, content_type="application/json")
        self.assertEqual((response.status_code, response.json()["code"]), (413, "PAYLOAD_TOO_LARGE"))
