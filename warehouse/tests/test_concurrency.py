import threading

from django.core.cache import cache
from django.db import connection
from django.test import TransactionTestCase
from rest_framework.test import APIClient

from warehouse.model.constants.user_constants import Role
from warehouse.model.db.auth_token import AuthToken
from warehouse.model.db.idempotency_key import IdempotencyKey
from warehouse.model.db.login_attempt import LoginAttempt
from warehouse.model.db.pallet import Pallet
from warehouse.model.db.user import User
from warehouse.tests.test_auth import PASSWORD, create_user

NEW_PASSWORD = "another-password-123"


class ConcurrencyTest(TransactionTestCase):
    """Two requests started at the same moment, each on its own thread and database connection."""

    def setUp(self):
        cache.clear()
        self.admin = create_user("admin1", Role.ADMIN)
        self.technician = create_user("tech1", Role.TECHNICIAN)

    def tearDown(self):
        # The tables are unmanaged, so Django doesn't empty them between these tests
        IdempotencyKey.objects.all().delete()
        LoginAttempt.objects.all().delete()
        Pallet.objects.all().delete()
        AuthToken.objects.all().delete()
        User.objects.all().delete()

    def client_for(self, user) -> APIClient:
        client = APIClient()
        token = client.post("/api/auth/login/", {"username": user.username, "password": PASSWORD},
                            format="json").json()["token"]
        client.credentials(HTTP_AUTHORIZATION=f"Token {token}")
        return client

    def at_once(self, *calls):
        barrier = threading.Barrier(len(calls))
        responses = [None] * len(calls)

        def run(i, call):
            try:
                barrier.wait()
                responses[i] = call()
            finally:
                connection.close()

        threads = [threading.Thread(target=run, args=(i, call)) for i, call in enumerate(calls)]
        for thread in threads:
            thread.start()
        for thread in threads:
            thread.join()
        return responses

    def outcomes(self, responses):
        return sorted((r.status_code, r.json().get("code") if r.status_code >= 400 else None) for r in responses)

    def load(self, client, location, number, key=None):
        body = {"palletNumber": number, "barcode": "BC" + number.replace("-", ""), "productName": "Rice", "quantity": 5}
        headers = {"HTTP_IDEMPOTENCY_KEY": key} if key else {}
        return lambda: client.post(f"/api/locations/{location}/load/", body, format="json", **headers)

    def test_two_admins_changing_the_same_user_apply_only_one_change(self):
        first, second = self.client_for(self.admin), self.client_for(self.admin)
        url = f"/api/users/{self.technician.id}/role/"
        responses = self.at_once(
            lambda: first.patch(url, {"role": "AUDITOR", "version": 0}, format="json"),
            lambda: second.put(f"/api/users/{self.technician.id}/password/",
                               {"password": NEW_PASSWORD, "version": 0}, format="json"),
        )
        self.assertEqual(len([r for r in responses if r.status_code in (200, 204)]), 1)
        self.assertEqual([r.json()["code"] for r in responses if r.status_code == 409], ["USER_CHANGED"])
        self.assertEqual(User.objects.get(pk=self.technician.pk).version, 1)

    def test_two_users_with_names_differing_only_in_case_cannot_both_be_created(self):
        first, second = self.client_for(self.admin), self.client_for(self.admin)
        responses = self.at_once(*[
            lambda c=client, name=name: c.post("/api/users/", {"username": name, "password": NEW_PASSWORD,
                                                               "role": "AUDITOR"}, format="json")
            for client, name in [(first, "ravi"), (second, "RAVI")]
        ])
        self.assertEqual(self.outcomes(responses), [(201, None), (409, "USERNAME_TAKEN")])
        self.assertEqual(User.objects.filter(username__iexact="ravi").count(), 1)

    def test_two_loads_into_one_location_store_one_pallet(self):
        first, second = self.client_for(self.technician), self.client_for(self.admin)
        responses = self.at_once(self.load(first, "B2", "P-1"), self.load(second, "B2", "P-2"))
        self.assertEqual(self.outcomes(responses), [(201, None), (409, "LOCATION_OCCUPIED")])
        self.assertEqual(Pallet.objects.filter(location_id="B2").count(), 1)

    def test_double_clicked_load_with_one_idempotency_key_runs_once(self):
        client = self.client_for(self.technician)
        responses = self.at_once(self.load(client, "C3", "P-9", key="click-1"),
                                 self.load(client, "C3", "P-9", key="click-1"))
        self.assertEqual([r.status_code for r in responses], [201, 201])
        self.assertEqual(responses[0].json()["pallet"]["id"], responses[1].json()["pallet"]["id"])
        self.assertEqual(Pallet.objects.count(), 1)

    def test_two_unloads_of_one_pallet_remove_it_once(self):
        first, second = self.client_for(self.technician), self.client_for(self.admin)
        pallet_id = self.load(first, "D4", "P-5")().json()["pallet"]["id"]
        def unload(client):
            return lambda: client.post("/api/locations/D4/unload/", {"palletId": pallet_id}, format="json")

        responses = self.at_once(unload(first), unload(second))
        self.assertEqual(sorted(r.status_code for r in responses), [200, 409])
        self.assertEqual(Pallet.objects.get(pk=pallet_id).status, "UNLOADED")

    def test_parallel_wrong_passwords_are_all_counted_towards_the_lockout(self):
        def attempt():
            return APIClient().post("/api/auth/login/", {"username": "tech1", "password": "wrong-password-x"},
                                    format="json")

        self.assertEqual([r.status_code for r in self.at_once(attempt, attempt, attempt)], [401, 401, 401])
        response = APIClient().post("/api/auth/login/", {"username": "tech1", "password": PASSWORD}, format="json")
        self.assertEqual((response.status_code, response.json()["code"]), (429, "LOGIN_LOCKED"))

    def test_login_racing_a_password_reset_never_leaves_a_working_session(self):
        admin = self.client_for(self.admin)

        def login():
            return APIClient().post("/api/auth/login/", {"username": "tech1", "password": PASSWORD}, format="json")

        def reset():
            return admin.put(f"/api/users/{self.technician.id}/password/", {"password": NEW_PASSWORD, "version": 0},
                             format="json")

        login_response, reset_response = self.at_once(login, reset)
        self.assertEqual(reset_response.status_code, 204)
        if login_response.status_code == 200:
            # The login won the race; the reset must have revoked its token
            client = APIClient()
            client.credentials(HTTP_AUTHORIZATION=f"Token {login_response.json()['token']}")
            self.assertEqual(client.get("/api/auth/me/").status_code, 401)
        else:
            self.assertEqual(login_response.json()["code"], "INVALID_CREDENTIALS")
