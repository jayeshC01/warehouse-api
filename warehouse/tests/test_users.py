import logging

from django.db import IntegrityError, transaction

from warehouse.model.constants.user_constants import Role
from warehouse.model.db.user import User

from .test_auth import PASSWORD, AuthTestCase

NEW_PASSWORD = "a-brand-new-password-9"


class UserAdminTest(AuthTestCase):
    def setUp(self):
        super().setUp()
        self.use_token_of(self.admin)

    def test_admin_creates_a_technician_who_can_log_in(self):
        response = self.client.post(
            "/api/users/", {"username": "tech2", "password": NEW_PASSWORD, "role": "TECHNICIAN"}, format="json"
        )
        self.assertEqual(response.status_code, 201)
        self.assertEqual((response.json()["role"], response.json()["status"]), ("TECHNICIAN", "ACTIVE"))
        self.assertEqual(self.login("tech2", NEW_PASSWORD).status_code, 200)

    def test_admin_creates_another_admin_who_is_protected_from_changes(self):
        response = self.client.post(
            "/api/users/", {"username": "admin2", "password": PASSWORD, "role": "ADMIN"}, format="json"
        )
        self.assertEqual((response.status_code, response.json()["role"]), (201, "ADMIN"))
        second_admin = User.objects.get(username="admin2")

        self.use_token_of(second_admin)
        self.assertEqual(self.client.get("/api/users/").status_code, 200)
        # Neither admin can block or demote the other
        block = self.client.post(f"/api/users/{self.admin.id}/block/", {"version": 0}, format="json")
        self.assertEqual(block.json()["code"], "ADMIN_ACCOUNT_PROTECTED")
        promote = self.client.patch(f"/api/users/{self.technician.id}/role/", {"role": "ADMIN", "version": 0},
                                    format="json")
        self.assertEqual(promote.status_code, 400)

    def test_two_admins_changing_the_same_user_cannot_overwrite_each_other(self):
        self.client.post("/api/users/", {"username": "admin2", "password": PASSWORD, "role": "ADMIN"},
                         format="json")
        version = self.version(self.technician)

        first = self.client.post(f"/api/users/{self.technician.id}/block/", {"version": version}, format="json")
        self.use_token_of(User.objects.get(username="admin2"))
        second = self.client.patch(f"/api/users/{self.technician.id}/role/", {"role": "AUDITOR", "version": version},
                                   format="json")

        self.assertEqual(first.status_code, 200)
        self.assertEqual((second.status_code, second.json()["code"]), (409, "USER_CHANGED"))
        self.technician.refresh_from_db()
        self.assertEqual((self.technician.role, self.technician.status), ("TECHNICIAN", "BLOCKED"))

    def test_user_list_is_paginated(self):
        for i in range(5):
            self.client.post("/api/users/", {"username": f"worker{i}", "password": NEW_PASSWORD, "role": "AUDITOR"},
                             format="json")
        page = self.client.get("/api/users/?page=2&size=3").json()
        self.assertEqual(
            {k: page[k] for k in ("page", "size", "totalElements", "totalPages", "first", "last")},
            {"page": 2, "size": 3, "totalElements": 8, "totalPages": 3, "first": False, "last": True},
        )
        self.assertEqual([u["username"] for u in page["content"]], ["worker3", "worker4"])
        self.assertEqual(self.client.get("/api/users/?size=0").status_code, 400)
        self.assertEqual(self.client.get(f"/api/users/?page={10**19}").status_code, 400)

    def version(self, user) -> int:
        return User.objects.get(pk=user.pk).version

    def test_only_admins_can_use_user_endpoints(self):
        target = self.technician.id
        calls = [
            ("get", "/api/users/"),
            ("post", "/api/users/"),
            ("patch", f"/api/users/{target}/role/"),
            ("put", f"/api/users/{target}/password/"),
            ("post", f"/api/users/{target}/block/"),
            ("post", f"/api/users/{target}/unblock/"),
        ]
        for caller, status in [(None, 401), (self.auditor, 403), (self.technician, 403)]:
            self.use_token(None)
            if caller:
                self.use_token_of(caller)
            for method, path in calls:
                with self.subTest(caller=caller.username if caller else "anonymous", method=method, path=path):
                    self.assertEqual(getattr(self.client, method)(path, {}, format="json").status_code, status)

    def test_invalid_new_users_are_rejected(self):
        self.assertEqual(
            self.client.post("/api/users/", {"username": "TECH1", "password": NEW_PASSWORD, "role": "AUDITOR"},
                             format="json").json()["code"],
            "USERNAME_TAKEN",
        )
        for body in [
            {"username": "new1", "password": "short", "role": "AUDITOR"},
            {"username": "a b", "password": NEW_PASSWORD, "role": "AUDITOR"},
        ]:
            with self.subTest(body=body):
                self.assertEqual(self.client.post("/api/users/", body, format="json").status_code, 400)
        self.assertEqual(User.objects.count(), 3)

    def test_password_errors_say_exactly_what_is_wrong(self):
        cases = {
            "short": "password: Must be at least 12 characters long (it has 5).",
            "x" * 129: "password: Must be at most 128 characters long (it has 129).",
            "has a space 12345": "password: Must not contain spaces.",
            "a b": "password: Must be at least 12 characters long (it has 3). Must not contain spaces.",
        }
        for password, message in cases.items():
            with self.subTest(password=password[:20]):
                response = self.client.put(
                    f"/api/users/{self.technician.id}/password/", {"password": password, "version": 0}, format="json"
                )
                self.assertEqual((response.status_code, response.json()["message"]), (400, message))

    def test_database_rejects_usernames_that_differ_only_in_case(self):
        with self.assertRaises(IntegrityError), transaction.atomic():
            User.objects.create(username="TECH1", password_hash="x", role=Role.AUDITOR, status="ACTIVE")

    def test_change_role_applies_to_the_users_next_request(self):
        response = self.client.patch(
            f"/api/users/{self.technician.id}/role/", {"role": "AUDITOR", "version": 0}, format="json"
        )
        self.assertEqual(response.json()["role"], "AUDITOR")

        self.use_token_of(self.technician)
        self.assertEqual(self.client.get("/api/auth/me/").json()["role"], "AUDITOR")

    def test_block_ends_sessions_and_unblock_restores_access(self):
        technician_token = self.token_of(self.technician)
        blocked = self.client.post(f"/api/users/{self.technician.id}/block/", {"version": 0}, format="json")
        self.assertEqual(blocked.json()["status"], "BLOCKED")

        self.use_token(technician_token)
        self.assertEqual(self.client.get("/api/auth/me/").status_code, 401)
        self.assertEqual(self.login("tech1").json()["code"], "ACCOUNT_BLOCKED")

        self.use_token_of(self.admin)
        unblocked = self.client.post(
            f"/api/users/{self.technician.id}/unblock/", {"version": self.version(self.technician)}, format="json"
        )
        self.assertEqual(unblocked.json()["status"], "ACTIVE")
        self.assertEqual(self.login("tech1").status_code, 200)

    def test_password_reset_ends_sessions_and_the_new_password_works(self):
        technician_token = self.token_of(self.technician)
        response = self.client.put(
            f"/api/users/{self.technician.id}/password/", {"password": NEW_PASSWORD, "version": 0}, format="json"
        )
        self.assertEqual(response.status_code, 204)

        self.use_token(technician_token)
        self.assertEqual(self.client.get("/api/auth/me/").status_code, 401)
        self.assertEqual(self.login("tech1", PASSWORD).status_code, 401)
        self.assertEqual(self.login("tech1", NEW_PASSWORD).status_code, 200)

    def test_admin_accounts_cannot_be_changed(self):
        for method, path in [("post", "block/"), ("post", "unblock/"), ("patch", "role/"), ("put", "password/")]:
            with self.subTest(path=path):
                response = getattr(self.client, method)(
                    f"/api/users/{self.admin.id}/{path}",
                    {"role": "AUDITOR", "password": NEW_PASSWORD, "version": 0},
                    format="json",
                )
                self.assertEqual(response.json()["code"], "ADMIN_ACCOUNT_PROTECTED")

    def test_unknown_user_is_not_found(self):
        response = self.client.post("/api/users/no-such-id/block/", {"version": 0}, format="json")
        self.assertEqual((response.status_code, response.json()["code"]), (404, "USER_NOT_FOUND"))

    def test_admin_actions_are_written_to_the_audit_log(self):
        logging.disable(logging.NOTSET)
        self.addCleanup(logging.disable, logging.WARNING)
        with self.assertLogs("warehouse.audit", "INFO") as logs, self.captureOnCommitCallbacks(execute=True):
            self.client.post(f"/api/users/{self.technician.id}/block/", {"version": 0}, format="json")
            self.client.put(f"/api/users/{self.technician.id}/password/", {"password": NEW_PASSWORD, "version": 1},
                            format="json")
        self.assertEqual(logs.output, [
            "INFO:warehouse.audit:admin1 blocked 'tech1'",
            "INFO:warehouse.audit:admin1 reset the password of 'tech1'",
        ])

    def test_retried_create_with_the_same_idempotency_key_returns_the_original_user(self):
        body = {"username": "ravi", "password": NEW_PASSWORD, "role": "TECHNICIAN"}
        first = self.client.post("/api/users/", body, format="json", HTTP_IDEMPOTENCY_KEY="create-ravi-1")
        retry = self.client.post("/api/users/", body, format="json", HTTP_IDEMPOTENCY_KEY="create-ravi-1")

        self.assertEqual((retry.status_code, retry.json()), (201, first.json()))
        self.assertEqual(retry["Idempotent-Replayed"], "true")
        self.assertEqual(User.objects.filter(username="ravi").count(), 1)

    def test_update_from_an_out_of_date_screen_does_not_overwrite_another_admins_change(self):
        seen = self.client.get("/api/users/").json()["content"]
        seen_version = next(u["version"] for u in seen if u["username"] == "tech1")

        first = self.client.patch(f"/api/users/{self.technician.id}/role/",
                                  {"role": "AUDITOR", "version": seen_version}, format="json")
        self.assertEqual((first.status_code, first.json()["version"]), (200, seen_version + 1))

        stale = self.client.post(f"/api/users/{self.technician.id}/block/", {"version": seen_version}, format="json")
        self.assertEqual((stale.status_code, stale.json()["code"]), (409, "USER_CHANGED"))
        self.technician.refresh_from_db()
        self.assertEqual((self.technician.role, self.technician.status), ("AUDITOR", "ACTIVE"))

        self.assertEqual(self.client.post(f"/api/users/{self.technician.id}/block/", {"version": seen_version + 1},
                                          format="json").status_code, 200)

    def test_version_is_returned_and_goes_up_by_one_per_change(self):
        created = self.client.post("/api/users/", {"username": "ravi", "password": NEW_PASSWORD, "role": "TECHNICIAN"},
                                   format="json").json()
        self.assertEqual(created["version"], 0)
        user_id = created["id"]

        blocked = self.client.post(f"/api/users/{user_id}/block/", {"version": 0}, format="json").json()
        unblocked = self.client.post(f"/api/users/{user_id}/unblock/", {"version": 1}, format="json").json()
        changed = self.client.patch(f"/api/users/{user_id}/role/", {"role": "AUDITOR", "version": 2},
                                    format="json").json()
        self.assertEqual([blocked["version"], unblocked["version"], changed["version"]], [1, 2, 3])
        self.client.put(f"/api/users/{user_id}/password/", {"password": NEW_PASSWORD, "version": 3}, format="json")

        login = self.login("ravi", NEW_PASSWORD).json()
        self.assertEqual(login["user"]["version"], 4)
        self.use_token(login["token"])
        self.assertEqual(self.client.get("/api/auth/me/").json()["version"], 4)

    def test_every_user_change_requires_the_current_version(self):
        changes = [
            ("patch", "role/", {"role": "AUDITOR"}),
            ("put", "password/", {"password": NEW_PASSWORD}),
            ("post", "block/", {}),
            ("post", "unblock/", {}),
        ]
        User.objects.filter(pk=self.technician.pk).update(version=5)
        for method, path, body in changes:
            url = f"/api/users/{self.technician.id}/{path}"
            send = getattr(self.client, method)
            for name, version, status, code in [
                ("missing", None, 400, "VALIDATION_FAILED"),
                ("negative", -1, 400, "VALIDATION_FAILED"),
                ("not a number", "five", 400, "VALIDATION_FAILED"),
                ("stale", 4, 409, "USER_CHANGED"),
            ]:
                with self.subTest(path=path, version=name):
                    payload = body if version is None else {**body, "version": version}
                    response = send(url, payload, format="json")
                    self.assertEqual((response.status_code, response.json()["code"]), (status, code))
        self.technician.refresh_from_db()
        self.assertEqual((self.technician.version, self.technician.role, self.technician.status),
                         (5, "TECHNICIAN", "ACTIVE"))
