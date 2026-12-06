import unittest

from api.app import app

from unittest.mock import patch

class TestRoutes(unittest.TestCase):
    def setUp(self):
        self.client = app.test_client()

    def test_health(self):
        response = self.client.get("/health")
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.get_json(), {"status": "healthy"})

    def test_root(self):
        response = self.client.get("/")
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.get_json(), { "service" : "MyaPay API", "status" : "running" })

    def test_metrics(self):
        response = self.client.get("/metrics")
        self.assertEqual(response.status_code, 200)
        body = response.get_data(as_text=True)
        self.assertIn("myapay_database_up", body)

    @patch("api.app.get_db_connection", side_effect=Exception("boom"))
    def test_db_health_failure(self, mock_conn):
        response = self.client.get("/db-health")
        self.assertEqual(response.status_code, 500)
        body = response.get_json()
        self.assertEqual(body["database"], "error")
        self.assertEqual(body["message"], "boom")

    @patch("api.app.get_db_connection", side_effect=Exception("boom"))
    def test_customers_get_failure(self, mock_conn):
        response = self.client.get("/customers")
        self.assertEqual(response.status_code, 500)
        self.assertEqual(response.get_json(), {"error": "boom"})

    def test_customers_post_missing_name(self):
        response = self.client.post("/customers", json={"email": "mustafa@example.com"})
        self.assertEqual(response.status_code, 400)
        self.assertEqual(response.get_json(), {"error": "name and email are required"})
