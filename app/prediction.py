"""Kerosene consumption prediction engine based on temperature."""

from datetime import date, timedelta
from typing import Optional
from app.database import get_connection
from app.weather import (
    fetch_and_cache_temperatures,
    get_forecast_temperatures,
)


def estimate_daily_consumption(avg_temp: float) -> float:
    """Estimate daily kerosene consumption (liters) based on average temperature.

    Model based on typical household kerosene usage in Fukushima:
    - Below -5°C: ~8-10 L/day (severe cold)
    - -5 to 0°C:  ~6-8 L/day
    - 0 to 5°C:   ~4-6 L/day
    - 5 to 10°C:  ~2-4 L/day
    - 10 to 15°C: ~1-2 L/day
    - Above 15°C: ~0-0.5 L/day (minimal/no heating)

    Uses a piecewise linear model.
    """
    if avg_temp >= 20.0:
        return 0.0
    elif avg_temp >= 15.0:
        # 20°C -> 0, 15°C -> 1.0
        return (20.0 - avg_temp) * 0.2
    elif avg_temp >= 10.0:
        # 15°C -> 1.0, 10°C -> 2.5
        return 1.0 + (15.0 - avg_temp) * 0.3
    elif avg_temp >= 5.0:
        # 10°C -> 2.5, 5°C -> 4.5
        return 2.5 + (10.0 - avg_temp) * 0.4
    elif avg_temp >= 0.0:
        # 5°C -> 4.5, 0°C -> 6.5
        return 4.5 + (5.0 - avg_temp) * 0.4
    elif avg_temp >= -5.0:
        # 0°C -> 6.5, -5°C -> 8.5
        return 6.5 + (0.0 - avg_temp) * 0.4
    else:
        # Below -5°C: 8.5 + 0.3 per degree below -5
        return 8.5 + (-5.0 - avg_temp) * 0.3


def _get_historical_avg_temp_for_day(month: int, day: int) -> float:
    """Return historical average temperature for Koriyama by month.

    Based on Koriyama climate data averages.
    """
    monthly_avgs = {
        1: 0.9, 2: 1.7, 3: 5.0, 4: 10.8, 5: 16.1, 6: 19.8,
        7: 23.5, 8: 24.8, 9: 20.6, 10: 14.4, 11: 8.2, 12: 3.0,
    }
    return monthly_avgs.get(month, 10.0)


async def estimate_remaining_and_empty_date(
    customer_id: int,
) -> Optional[dict]:
    """Estimate remaining kerosene and date the tank will be empty.

    Returns dict with:
      - remaining_liters
      - estimated_empty_date
      - days_until_empty
      - daily_consumption_rate (current)
    """
    conn = get_connection()
    try:
        # Get the most recent delivery
        delivery = conn.execute(
            """SELECT delivery_date, quantity_liters
               FROM deliveries
               WHERE customer_id = ?
               ORDER BY delivery_date DESC
               LIMIT 1""",
            (customer_id,),
        ).fetchone()

        if not delivery:
            return None

        last_date = date.fromisoformat(delivery["delivery_date"])
        delivered_liters = delivery["quantity_liters"]
        today = date.today()

        # Calculate consumption since delivery using actual/cached temperatures
        total_consumed = 0.0
        if last_date < today:
            temps = await fetch_and_cache_temperatures(last_date, today)
            temp_by_date = {t["date"]: t["avg_temp"] for t in temps}

            current = last_date
            while current < today:
                avg_temp = temp_by_date.get(
                    current.isoformat(),
                    _get_historical_avg_temp_for_day(current.month, current.day),
                )
                total_consumed += estimate_daily_consumption(avg_temp)
                current += timedelta(days=1)

        remaining = max(0.0, delivered_liters - total_consumed)

        if remaining <= 0:
            return {
                "remaining_liters": 0.0,
                "estimated_empty_date": today.isoformat(),
                "days_until_empty": 0,
                "daily_consumption_rate": 0.0,
            }

        # Forecast future consumption to find empty date
        forecast_temps = await get_forecast_temperatures(days=14)
        temp_forecast = {t["date"]: t["avg_temp"] for t in forecast_temps}

        projected_remaining = remaining
        forecast_date = today
        days_count = 0

        while projected_remaining > 0 and days_count < 120:
            temp = temp_forecast.get(
                forecast_date.isoformat(),
                _get_historical_avg_temp_for_day(forecast_date.month, forecast_date.day),
            )
            daily = estimate_daily_consumption(temp)
            projected_remaining -= daily
            forecast_date += timedelta(days=1)
            days_count += 1

        # Current daily rate based on today's temp
        today_temp_entry = temp_forecast.get(today.isoformat())
        if today_temp_entry is not None:
            current_rate = estimate_daily_consumption(today_temp_entry)
        else:
            current_rate = estimate_daily_consumption(
                _get_historical_avg_temp_for_day(today.month, today.day)
            )

        return {
            "remaining_liters": round(remaining, 1),
            "estimated_empty_date": forecast_date.isoformat(),
            "days_until_empty": days_count,
            "daily_consumption_rate": round(current_rate, 2),
        }
    finally:
        conn.close()


async def get_all_customer_statuses() -> list[dict]:
    """Get status for all customers with alert levels."""
    conn = get_connection()
    try:
        customers = conn.execute(
            "SELECT id, name, tank_capacity_liters FROM customers ORDER BY name"
        ).fetchall()
    finally:
        conn.close()

    statuses = []
    for c in customers:
        conn2 = get_connection()
        try:
            last_delivery = conn2.execute(
                """SELECT delivery_date, quantity_liters
                   FROM deliveries WHERE customer_id = ?
                   ORDER BY delivery_date DESC LIMIT 1""",
                (c["id"],),
            ).fetchone()
        finally:
            conn2.close()

        prediction = await estimate_remaining_and_empty_date(c["id"])

        if prediction is None:
            alert_level = "ok"
        elif prediction["days_until_empty"] <= 3:
            alert_level = "critical"
        elif prediction["days_until_empty"] <= 7:
            alert_level = "warning"
        else:
            alert_level = "ok"

        statuses.append({
            "customer_id": c["id"],
            "customer_name": c["name"],
            "tank_capacity_liters": c["tank_capacity_liters"],
            "last_delivery_date": last_delivery["delivery_date"] if last_delivery else None,
            "last_delivery_liters": last_delivery["quantity_liters"] if last_delivery else None,
            "estimated_remaining_liters": prediction["remaining_liters"] if prediction else None,
            "estimated_empty_date": prediction["estimated_empty_date"] if prediction else None,
            "days_until_empty": prediction["days_until_empty"] if prediction else None,
            "daily_consumption_rate": prediction["daily_consumption_rate"] if prediction else None,
            "alert_level": alert_level,
        })

    return statuses
