"""Kerosene Delivery Cycle Management System - Main FastAPI Application."""

from contextlib import asynccontextmanager
from datetime import date, timedelta
from fastapi import FastAPI, HTTPException, Request
from fastapi.responses import HTMLResponse
from fastapi.staticfiles import StaticFiles
from fastapi.templating import Jinja2Templates

from app.database import init_db, get_connection
from app.schemas import CustomerCreate, CustomerUpdate, DeliveryCreate
from app.weather import get_recent_temperatures, get_forecast_temperatures
from app.prediction import (
    estimate_remaining_and_empty_date,
    get_all_customer_statuses,
    estimate_daily_consumption,
)
from app.alerts import (
    check_and_generate_alerts,
    get_active_alerts,
    mark_alert_read,
    get_all_alerts,
)


@asynccontextmanager
async def lifespan(app: FastAPI):
    init_db()
    yield


app = FastAPI(
    title="灯油配達管理システム",
    description="福島県郡山市向け灯油配達サイクル管理",
    version="1.0.0",
    lifespan=lifespan,
)

templates = Jinja2Templates(directory="templates")


# ── Frontend ──────────────────────────────────────────────

@app.get("/", response_class=HTMLResponse)
async def index(request: Request):
    return templates.TemplateResponse("index.html", {"request": request})


# ── Customer API ──────────────────────────────────────────

@app.get("/api/customers")
def list_customers():
    conn = get_connection()
    try:
        rows = conn.execute(
            "SELECT * FROM customers ORDER BY name"
        ).fetchall()
        return [dict(row) for row in rows]
    finally:
        conn.close()


@app.post("/api/customers", status_code=201)
def create_customer(data: CustomerCreate):
    conn = get_connection()
    try:
        cursor = conn.execute(
            """INSERT INTO customers (name, address, phone, tank_capacity_liters)
               VALUES (?, ?, ?, ?)""",
            (data.name, data.address, data.phone, data.tank_capacity_liters),
        )
        conn.commit()
        row = conn.execute(
            "SELECT * FROM customers WHERE id = ?", (cursor.lastrowid,)
        ).fetchone()
        return dict(row)
    finally:
        conn.close()


@app.get("/api/customers/{customer_id}")
def get_customer(customer_id: int):
    conn = get_connection()
    try:
        row = conn.execute(
            "SELECT * FROM customers WHERE id = ?", (customer_id,)
        ).fetchone()
        if not row:
            raise HTTPException(status_code=404, detail="顧客が見つかりません")
        return dict(row)
    finally:
        conn.close()


@app.put("/api/customers/{customer_id}")
def update_customer(customer_id: int, data: CustomerUpdate):
    conn = get_connection()
    try:
        existing = conn.execute(
            "SELECT * FROM customers WHERE id = ?", (customer_id,)
        ).fetchone()
        if not existing:
            raise HTTPException(status_code=404, detail="顧客が見つかりません")

        updates = {}
        if data.name is not None:
            updates["name"] = data.name
        if data.address is not None:
            updates["address"] = data.address
        if data.phone is not None:
            updates["phone"] = data.phone
        if data.tank_capacity_liters is not None:
            updates["tank_capacity_liters"] = data.tank_capacity_liters

        if updates:
            set_clause = ", ".join(f"{k} = ?" for k in updates)
            values = list(updates.values()) + [customer_id]
            conn.execute(
                f"UPDATE customers SET {set_clause}, updated_at = datetime('now', 'localtime') WHERE id = ?",
                values,
            )
            conn.commit()

        row = conn.execute(
            "SELECT * FROM customers WHERE id = ?", (customer_id,)
        ).fetchone()
        return dict(row)
    finally:
        conn.close()


@app.delete("/api/customers/{customer_id}")
def delete_customer(customer_id: int):
    conn = get_connection()
    try:
        cursor = conn.execute(
            "DELETE FROM customers WHERE id = ?", (customer_id,)
        )
        conn.commit()
        if cursor.rowcount == 0:
            raise HTTPException(status_code=404, detail="顧客が見つかりません")
        return {"message": "削除しました"}
    finally:
        conn.close()


# ── Delivery API ──────────────────────────────────────────

@app.get("/api/deliveries")
def list_deliveries(customer_id: int | None = None):
    conn = get_connection()
    try:
        if customer_id:
            rows = conn.execute(
                """SELECT d.*, c.name as customer_name
                   FROM deliveries d
                   JOIN customers c ON d.customer_id = c.id
                   WHERE d.customer_id = ?
                   ORDER BY d.delivery_date DESC""",
                (customer_id,),
            ).fetchall()
        else:
            rows = conn.execute(
                """SELECT d.*, c.name as customer_name
                   FROM deliveries d
                   JOIN customers c ON d.customer_id = c.id
                   ORDER BY d.delivery_date DESC
                   LIMIT 100""",
            ).fetchall()
        return [dict(row) for row in rows]
    finally:
        conn.close()


@app.post("/api/deliveries", status_code=201)
def create_delivery(data: DeliveryCreate):
    conn = get_connection()
    try:
        # Verify customer exists
        customer = conn.execute(
            "SELECT id FROM customers WHERE id = ?", (data.customer_id,)
        ).fetchone()
        if not customer:
            raise HTTPException(status_code=404, detail="顧客が見つかりません")

        cursor = conn.execute(
            """INSERT INTO deliveries (customer_id, delivery_date, quantity_liters, notes)
               VALUES (?, ?, ?, ?)""",
            (data.customer_id, data.delivery_date.isoformat(),
             data.quantity_liters, data.notes),
        )
        conn.commit()
        row = conn.execute(
            """SELECT d.*, c.name as customer_name
               FROM deliveries d
               JOIN customers c ON d.customer_id = c.id
               WHERE d.id = ?""",
            (cursor.lastrowid,),
        ).fetchone()
        return dict(row)
    finally:
        conn.close()


@app.delete("/api/deliveries/{delivery_id}")
def delete_delivery(delivery_id: int):
    conn = get_connection()
    try:
        cursor = conn.execute(
            "DELETE FROM deliveries WHERE id = ?", (delivery_id,)
        )
        conn.commit()
        if cursor.rowcount == 0:
            raise HTTPException(status_code=404, detail="配達記録が見つかりません")
        return {"message": "削除しました"}
    finally:
        conn.close()


# ── Status & Prediction API ──────────────────────────────

@app.get("/api/status")
async def get_all_statuses():
    return await get_all_customer_statuses()


@app.get("/api/status/{customer_id}")
async def get_customer_status(customer_id: int):
    conn = get_connection()
    try:
        customer = conn.execute(
            "SELECT * FROM customers WHERE id = ?", (customer_id,)
        ).fetchone()
        if not customer:
            raise HTTPException(status_code=404, detail="顧客が見つかりません")
    finally:
        conn.close()

    prediction = await estimate_remaining_and_empty_date(customer_id)
    return {
        "customer_id": customer_id,
        "customer_name": customer["name"],
        "prediction": prediction,
    }


# ── Weather API ───────────────────────────────────────────

@app.get("/api/weather/recent")
async def weather_recent():
    return await get_recent_temperatures(days=14)


@app.get("/api/weather/forecast")
async def weather_forecast():
    return await get_forecast_temperatures(days=7)


@app.get("/api/weather/consumption-model")
def consumption_model():
    """Return consumption rate vs temperature chart data."""
    data = []
    temp = -10.0
    while temp <= 25.0:
        data.append({
            "temperature": temp,
            "consumption_liters": round(estimate_daily_consumption(temp), 2),
        })
        temp += 1.0
    return data


# ── Alert API ─────────────────────────────────────────────

@app.post("/api/alerts/check")
async def run_alert_check():
    new_alerts = await check_and_generate_alerts()
    return {"new_alerts": new_alerts, "count": len(new_alerts)}


@app.get("/api/alerts")
def list_alerts(active_only: bool = False):
    if active_only:
        return get_active_alerts()
    return get_all_alerts()


@app.put("/api/alerts/{alert_id}/read")
def read_alert(alert_id: int):
    if not mark_alert_read(alert_id):
        raise HTTPException(status_code=404, detail="アラートが見つかりません")
    return {"message": "既読にしました"}
