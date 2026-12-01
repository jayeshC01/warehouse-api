from datetime import datetime, time, timedelta

from django.utils import timezone

from warehouse.model.db.pallet import Pallet
from warehouse.tests.test_auth import AuthTestCase


def local_time(days_ago: int, hour: int) -> datetime:
    day = timezone.localdate() - timedelta(days=days_ago)
    return timezone.make_aware(datetime.combine(day, time(hour)))


class DashboardTest(AuthTestCase):
    def add_pallet(self, number, location, loaded_at, unloaded_at=None, product="Rice 25 kg"):
        return Pallet.objects.create(
            pallet_number=number, barcode=f"BC{number}", product_name=product, quantity=10, location_id=location,
            status="UNLOADED" if unloaded_at else "IN_STOCK", loaded_at=loaded_at, loaded_by=self.technician,
            unloaded_at=unloaded_at, unloaded_by=self.technician if unloaded_at else None,
        )

    def test_history_counts_pallets_in_stock_at_the_end_of_each_day(self):
        self.add_pallet("P1", "B2", loaded_at=local_time(3, 10))
        self.add_pallet("P2", "C2", loaded_at=local_time(5, 9), unloaded_at=local_time(2, 15))
        self.add_pallet("P3", "D2", loaded_at=local_time(1, 8), unloaded_at=local_time(1, 18))
        self.use_token_of(self.auditor)

        history = self.client.get("/api/dashboard/").json()["history"]

        self.assertEqual([day["date"] for day in history],
                         [str(timezone.localdate() - timedelta(days=n)) for n in range(6, -1, -1)])
        self.assertEqual([day["occupied"] for day in history], [0, 1, 1, 2, 1, 1, 1])
        self.assertEqual(history[0]["free"], 24)

    def test_current_counts_and_activity_follow_operations(self):
        self.add_pallet("P1", "B2", loaded_at=local_time(2, 10))
        self.use_token_of(self.technician)
        self.client.post("/api/locations/C3/load/",
                         {"palletNumber": "P-NEW", "barcode": "NEW00001", "productName": "Tea", "quantity": 5},
                         format="json")

        self.use_token_of(self.auditor)
        dashboard = self.client.get("/api/dashboard/").json()
        occupied_on_map = sum(loc["occupied"] for loc in self.client.get("/api/locations/").json())

        self.assertEqual((dashboard["capacity"], dashboard["occupied"], dashboard["free"]), (24, 2, 22))
        self.assertEqual(dashboard["occupied"], occupied_on_map)
        self.assertEqual(dashboard["occupancyPercent"], 8.3)
        self.assertEqual(dashboard["history"][-1]["occupied"], 2)
        latest = dashboard["recentActivity"][0]
        self.assertEqual((latest["type"], latest["palletNumber"], latest["locationCode"], latest["by"]),
                         ("LOAD", "P-NEW", "C3", "tech1"))

    def test_pallet_list_filters_searches_and_paginates(self):
        self.add_pallet("P1", "B2", loaded_at=local_time(3, 10), product="Basmati rice")
        self.add_pallet("P2", "C2", loaded_at=local_time(2, 10), unloaded_at=local_time(1, 10), product="Sugar")
        self.add_pallet("P3", "D2", loaded_at=local_time(1, 10), product="Brown rice")
        self.use_token_of(self.auditor)

        def numbers(query):
            return [p["palletNumber"] for p in self.client.get(f"/api/pallets/{query}").json()["content"]]

        self.assertEqual(numbers(""), ["P3", "P2", "P1"])
        self.assertEqual(numbers("?status=IN_STOCK"), ["P3", "P1"])
        self.assertEqual(numbers("?search=RICE"), ["P3", "P1"])
        self.assertEqual(numbers("?status=UNLOADED&search=sugar"), ["P2"])
        self.assertEqual(numbers("?size=2&page=1"), ["P1"])
        self.assertEqual(self.client.get("/api/pallets/?status=LOST").status_code, 400)

    def test_only_auditors_and_admins_can_see_the_dashboard(self):
        for user, expected in [(self.technician, 403), (self.auditor, 200), (self.admin, 200)]:
            with self.subTest(user.role):
                self.use_token_of(user)
                self.assertEqual(self.client.get("/api/dashboard/").status_code, expected)
                self.assertEqual(self.client.get("/api/pallets/").status_code, expected)
