"""Tests for the FastAPI endpoints."""

import os

# Use a test database - must be set before importing app modules
os.environ["KEROSENE_DB_PATH"] = ":memory:"

import pytest
from fastapi.testclient import TestClient

import app.database as db_module
from app.database import init_db, reset_shared_connection
from app.main import app


@pytest.fixture(autouse=True)
def setup_db():
    """Reset database for each test."""
    # Reload DB_PATH from env
    db_module.DB_PATH = ":memory:"
    reset_shared_connection()
    init_db()
    yield
    reset_shared_connection()


client = TestClient(app)


class TestCustomerAPI:
    def test_list_empty(self):
        resp = client.get("/api/customers")
        assert resp.status_code == 200
        assert resp.json() == []

    def test_create_customer(self):
        resp = client.post("/api/customers", json={
            "name": "田中太郎",
            "address": "郡山市開成1-1-1",
            "phone": "024-123-4567",
            "tank_capacity_liters": 90,
        })
        assert resp.status_code == 201
        data = resp.json()
        assert data["name"] == "田中太郎"
        assert data["address"] == "郡山市開成1-1-1"
        assert data["tank_capacity_liters"] == 90

    def test_create_customer_minimal(self):
        resp = client.post("/api/customers", json={
            "name": "佐藤花子",
            "address": "郡山市朝日2-2-2",
        })
        assert resp.status_code == 201
        data = resp.json()
        assert data["name"] == "佐藤花子"
        assert data["tank_capacity_liters"] == 90.0  # default

    def test_create_customer_validation_error(self):
        resp = client.post("/api/customers", json={
            "name": "",
            "address": "test",
        })
        assert resp.status_code == 422

    def test_get_customer(self):
        create_resp = client.post("/api/customers", json={
            "name": "鈴木一郎",
            "address": "郡山市桑野3-3-3",
        })
        cid = create_resp.json()["id"]
        resp = client.get(f"/api/customers/{cid}")
        assert resp.status_code == 200
        assert resp.json()["name"] == "鈴木一郎"

    def test_get_customer_not_found(self):
        resp = client.get("/api/customers/999")
        assert resp.status_code == 404

    def test_delete_customer(self):
        create_resp = client.post("/api/customers", json={
            "name": "山田次郎",
            "address": "郡山市安積町",
        })
        cid = create_resp.json()["id"]
        resp = client.delete(f"/api/customers/{cid}")
        assert resp.status_code == 200

        resp = client.get(f"/api/customers/{cid}")
        assert resp.status_code == 404


class TestDeliveryAPI:
    def _create_customer(self):
        resp = client.post("/api/customers", json={
            "name": "テスト顧客",
            "address": "郡山市テスト町",
        })
        return resp.json()["id"]

    def test_create_delivery(self):
        cid = self._create_customer()
        resp = client.post("/api/deliveries", json={
            "customer_id": cid,
            "delivery_date": "2025-01-15",
            "quantity_liters": 80,
        })
        assert resp.status_code == 201
        data = resp.json()
        assert data["quantity_liters"] == 80
        assert data["delivery_date"] == "2025-01-15"

    def test_create_delivery_invalid_customer(self):
        resp = client.post("/api/deliveries", json={
            "customer_id": 999,
            "delivery_date": "2025-01-15",
            "quantity_liters": 80,
        })
        assert resp.status_code == 404

    def test_list_deliveries(self):
        cid = self._create_customer()
        client.post("/api/deliveries", json={
            "customer_id": cid,
            "delivery_date": "2025-01-15",
            "quantity_liters": 80,
        })
        resp = client.get("/api/deliveries")
        assert resp.status_code == 200
        assert len(resp.json()) == 1

    def test_list_deliveries_by_customer(self):
        cid = self._create_customer()
        client.post("/api/deliveries", json={
            "customer_id": cid,
            "delivery_date": "2025-01-15",
            "quantity_liters": 80,
        })
        resp = client.get(f"/api/deliveries?customer_id={cid}")
        assert resp.status_code == 200
        assert len(resp.json()) == 1

    def test_delete_delivery(self):
        cid = self._create_customer()
        create_resp = client.post("/api/deliveries", json={
            "customer_id": cid,
            "delivery_date": "2025-01-15",
            "quantity_liters": 80,
        })
        did = create_resp.json()["id"]
        resp = client.delete(f"/api/deliveries/{did}")
        assert resp.status_code == 200


class TestFrontend:
    def test_index_page(self):
        resp = client.get("/")
        assert resp.status_code == 200
        assert "灯油配達管理システム" in resp.text


class TestConsumptionModel:
    def test_consumption_model_endpoint(self):
        resp = client.get("/api/weather/consumption-model")
        assert resp.status_code == 200
        data = resp.json()
        assert len(data) > 0
        assert "temperature" in data[0]
        assert "consumption_liters" in data[0]
