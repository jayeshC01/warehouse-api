import os
from io import StringIO
from unittest import mock

from django.core.management import call_command

from warehouse.model.db.pallet import Pallet
from warehouse.tests.test_auth import AuthTestCase

PALLET = {"palletNumber": "P-100", "barcode": "8900000000001", "productName": "Rice 25 kg", "quantity": 40}


class WarehouseTest(AuthTestCase):
    def load(self, code, **overrides):
        return self.client.post(f"/api/locations/{code}/load/", {**PALLET, **overrides}, format="json")

    def unload(self, code, pallet_id=None):
        pallet_id = pallet_id or (self.location(code)["pallet"] or {}).get("id", "none")
        return self.client.post(f"/api/locations/{code}/unload/", {"palletId": pallet_id}, format="json")

    def location(self, code):
        return next(loc for loc in self.client.get("/api/locations/").json() if loc["code"] == code)

    def test_load_then_unload_updates_the_map(self):
        self.use_token_of(self.technician)
        self.assertFalse(self.location("B2")["occupied"])

        loaded = self.load("b2")
        self.assertEqual(loaded.status_code, 201, loaded.content)
        pallet = self.location("B2")["pallet"]
        self.assertEqual(
            (pallet["palletNumber"], pallet["quantity"], pallet["status"], pallet["loadedBy"]),
            ("P-100", 40, "IN_STOCK", "tech1"),
        )
        self.assertEqual(self.client.get("/api/locations/B2/").json()["pallet"]["barcode"], "8900000000001")

        unloaded = self.unload("B2")
        self.assertEqual((unloaded.status_code, unloaded.json()["status"]), (200, "UNLOADED"))
        self.assertFalse(self.location("B2")["occupied"])
        self.assertEqual(Pallet.objects.get().unloaded_by, self.technician)

    def test_map_shows_all_25_locations_with_a1_as_the_transfer_point(self):
        self.use_token_of(self.auditor)
        locations = self.client.get("/api/locations/").json()
        self.assertEqual([loc["code"] for loc in locations[:6]], ["A1", "B1", "C1", "D1", "E1", "A2"])
        self.assertEqual(len(locations), 25)
        self.assertEqual([loc["code"] for loc in locations if loc["type"] == "TRANSFER"], ["A1"])

    def test_load_is_refused_when_it_breaks_a_warehouse_rule(self):
        self.use_token_of(self.technician)
        self.load("B2")
        other = {"palletNumber": "P-200", "barcode": "8900000000099"}
        cases = [
            ("occupied location", "B2", other, 409, "LOCATION_OCCUPIED"),
            ("transfer point", "A1", other, 409, "NOT_A_STORAGE_LOCATION"),
            ("unknown location", "F9", other, 404, "LOCATION_NOT_FOUND"),
            ("pallet number in stock, any case", "C3", {**other, "palletNumber": "p-100"}, 409,
             "PALLET_ALREADY_IN_STOCK"),
            ("barcode in stock", "C3", {**other, "barcode": PALLET["barcode"]}, 409, "PALLET_ALREADY_IN_STOCK"),
        ]
        for name, code, overrides, status, error_code in cases:
            with self.subTest(name):
                response = self.load(code, **overrides)
                self.assertEqual((response.status_code, response.json()["code"]), (status, error_code))
        self.assertEqual(Pallet.objects.count(), 1)

    def test_unloading_an_empty_location_or_the_transfer_point_is_refused(self):
        self.use_token_of(self.technician)
        self.assertEqual(self.unload("C3").json()["code"], "LOCATION_EMPTY")
        self.assertEqual(self.unload("A1").json()["code"], "NOT_A_STORAGE_LOCATION")

    def test_unload_from_a_stale_map_does_not_remove_a_different_pallet(self):
        self.use_token_of(self.technician)
        seen_on_map = self.load("B2").json()["pallet"]["id"]
        self.unload("B2")
        self.load("B2", palletNumber="P-NEW", barcode="NEWBARCODE1")

        response = self.unload("B2", pallet_id=seen_on_map)
        self.assertEqual((response.status_code, response.json()["code"]), (409, "PALLET_CHANGED"))
        self.assertEqual(self.location("B2")["pallet"]["palletNumber"], "P-NEW")

    def test_unloaded_pallet_can_be_loaded_again(self):
        self.use_token_of(self.technician)
        self.load("B2")
        self.unload("B2")
        self.assertEqual(self.load("D4").status_code, 201)

    def test_invalid_load_fields_are_reported(self):
        self.use_token_of(self.technician)
        response = self.load("B2", quantity=0, barcode="12 34", productName="Rice\nbags")
        self.assertEqual(response.status_code, 400)
        self.assertEqual(
            response.json()["message"],
            "barcode: Use letters and digits only. productName: Must be a single line of text. "
            "quantity: Ensure this value is greater than or equal to 1.",
        )

    def test_only_technicians_and_admins_can_load_and_unload(self):
        for user, expected in [(self.auditor, 403), (self.technician, 201), (self.admin, 201)]:
            with self.subTest(user.role):
                self.use_token_of(user)
                code = {"TECHNICIAN": "B2", "ADMIN": "C2"}.get(user.role, "D2")
                self.assertEqual(self.load(code, palletNumber=f"P-{code}", barcode=f"BC{code}00").status_code, expected)
        self.use_token_of(self.auditor)
        self.assertEqual(self.unload("B2").status_code, 403)
        self.assertEqual(self.client.get("/api/locations/").status_code, 200)
        self.use_token(None)
        self.assertEqual(self.client.get("/api/locations/").status_code, 401)

    def test_every_role_can_view_the_shuttle(self):
        for user in (self.admin, self.auditor, self.technician):
            self.use_token_of(user)
            self.assertEqual(
                self.client.get("/api/shuttle/").json(), {"id": "SH-01", "status": "IDLE", "batteryPercent": 87}
            )

    def test_seed_adds_sample_pallets_once(self):
        env = {
            "EVAL_ADMIN_USERNAME": "demo_admin", "EVAL_ADMIN_PASSWORD": "admin-password-123",
            "EVAL_AUDITOR_USERNAME": "demo_auditor", "EVAL_AUDITOR_PASSWORD": "auditor-password-123",
            "EVAL_TECHNICIAN_USERNAME": "demo_technician", "EVAL_TECHNICIAN_PASSWORD": "tech-password-123",
        }
        with mock.patch.dict(os.environ, env):
            call_command("seed_demo", stdout=StringIO())
            call_command("seed_demo", stdout=StringIO())
        self.assertEqual(Pallet.objects.count(), 21)
        self.assertEqual(Pallet.objects.filter(status="IN_STOCK").count(), 9)

        self.use_token_of(self.auditor)
        history = self.client.get("/api/dashboard/").json()["history"]
        self.assertEqual([day["occupied"] for day in history], [5, 8, 11, 8, 10, 12, 9])

    def test_retried_load_and_unload_with_the_same_idempotency_key_run_once(self):
        self.use_token_of(self.technician)
        first = self.client.post("/api/locations/B2/load/", PALLET, format="json", HTTP_IDEMPOTENCY_KEY="load-1")
        retry = self.client.post("/api/locations/B2/load/", PALLET, format="json", HTTP_IDEMPOTENCY_KEY="load-1")
        self.assertEqual((retry.status_code, retry.json()), (201, first.json()))
        self.assertEqual(retry["Idempotent-Replayed"], "true")
        self.assertEqual(Pallet.objects.count(), 1)

        body = {"palletId": first.json()["pallet"]["id"]}
        unloaded = self.client.post("/api/locations/B2/unload/", body, format="json", HTTP_IDEMPOTENCY_KEY="unload-1")
        retry = self.client.post("/api/locations/B2/unload/", body, format="json", HTTP_IDEMPOTENCY_KEY="unload-1")
        self.assertEqual((retry.status_code, retry.json()), (200, unloaded.json()))

    def test_retry_with_the_same_fields_in_another_order_is_the_same_request(self):
        self.use_token_of(self.technician)
        first = self.client.post("/api/locations/B2/load/", PALLET, format="json", HTTP_IDEMPOTENCY_KEY="load-2")
        reordered = (
            '{"quantity": 40, "productName": "Rice 25 kg",\n'
            ' "barcode": "8900000000001", "palletNumber": "P-100"}'
        )
        retry = self.client.post(
            "/api/locations/B2/load/", reordered, content_type="application/json", HTTP_IDEMPOTENCY_KEY="load-2"
        )
        self.assertEqual((retry.status_code, retry.json()), (201, first.json()))
        self.assertEqual(retry["Idempotent-Replayed"], "true")

    def test_idempotency_key_reused_for_a_different_request_is_refused(self):
        self.use_token_of(self.technician)
        self.client.post("/api/locations/B2/load/", PALLET, format="json", HTTP_IDEMPOTENCY_KEY="key-1")
        other = {**PALLET, "palletNumber": "P-999", "barcode": "OTHER0001"}
        response = self.client.post("/api/locations/C2/load/", other, format="json", HTTP_IDEMPOTENCY_KEY="key-1")
        self.assertEqual((response.status_code, response.json()["code"]), (422, "IDEMPOTENCY_KEY_REUSED"))
        self.assertEqual(Pallet.objects.count(), 1)

    def test_failed_request_is_not_remembered_under_its_idempotency_key(self):
        self.use_token_of(self.technician)
        self.load("B2")
        other = {**PALLET, "palletNumber": "P-200", "barcode": "OTHER0002"}
        refused = self.client.post("/api/locations/B2/load/", other, format="json", HTTP_IDEMPOTENCY_KEY="key-2")
        self.assertEqual(refused.status_code, 409)
        self.unload("B2")
        retry = self.client.post("/api/locations/B2/load/", other, format="json", HTTP_IDEMPOTENCY_KEY="key-2")
        self.assertEqual(retry.status_code, 201)
