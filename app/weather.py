"""Weather data integration using Open-Meteo API for Koriyama, Fukushima."""

import httpx
from datetime import date, timedelta
from typing import Optional
from app.database import get_connection

# Koriyama, Fukushima coordinates
KORIYAMA_LAT = 37.4006
KORIYAMA_LON = 140.3597


async def fetch_temperature_range(
    start_date: date, end_date: date
) -> list[dict]:
    """Fetch daily temperature data from Open-Meteo API."""
    url = "https://api.open-meteo.com/v1/forecast"
    params = {
        "latitude": KORIYAMA_LAT,
        "longitude": KORIYAMA_LON,
        "daily": "temperature_2m_max,temperature_2m_min,temperature_2m_mean",
        "timezone": "Asia/Tokyo",
        "start_date": start_date.isoformat(),
        "end_date": end_date.isoformat(),
    }

    async with httpx.AsyncClient(timeout=10.0) as client:
        resp = await client.get(url, params=params)
        resp.raise_for_status()
        data = resp.json()

    daily = data.get("daily", {})
    dates = daily.get("time", [])
    maxs = daily.get("temperature_2m_max", [])
    mins = daily.get("temperature_2m_min", [])
    means = daily.get("temperature_2m_mean", [])

    results = []
    for i, d in enumerate(dates):
        results.append({
            "date": d,
            "avg_temp": means[i] if means[i] is not None else (maxs[i] + mins[i]) / 2,
            "min_temp": mins[i] if mins[i] is not None else 0.0,
            "max_temp": maxs[i] if maxs[i] is not None else 0.0,
        })
    return results


async def fetch_and_cache_temperatures(
    start_date: date, end_date: date
) -> list[dict]:
    """Fetch temperatures and cache them in the database."""
    conn = get_connection()
    try:
        # Check what's already cached
        cached = conn.execute(
            "SELECT date FROM temperature_cache WHERE date BETWEEN ? AND ?",
            (start_date.isoformat(), end_date.isoformat()),
        ).fetchall()
        cached_dates = {row["date"] for row in cached}

        all_dates = set()
        current = start_date
        while current <= end_date:
            all_dates.add(current.isoformat())
            current += timedelta(days=1)

        missing = all_dates - cached_dates

        if missing:
            # Fetch from API
            fetched = await fetch_temperature_range(start_date, end_date)
            for entry in fetched:
                if entry["date"] in missing:
                    conn.execute(
                        """INSERT OR REPLACE INTO temperature_cache
                           (date, avg_temp, min_temp, max_temp)
                           VALUES (?, ?, ?, ?)""",
                        (entry["date"], entry["avg_temp"],
                         entry["min_temp"], entry["max_temp"]),
                    )
            conn.commit()

        # Return all data for the range
        rows = conn.execute(
            """SELECT date, avg_temp, min_temp, max_temp
               FROM temperature_cache
               WHERE date BETWEEN ? AND ?
               ORDER BY date""",
            (start_date.isoformat(), end_date.isoformat()),
        ).fetchall()
        return [dict(row) for row in rows]
    finally:
        conn.close()


def get_cached_temperature(target_date: date) -> Optional[dict]:
    """Get a single day's temperature from cache."""
    conn = get_connection()
    try:
        row = conn.execute(
            "SELECT date, avg_temp, min_temp, max_temp FROM temperature_cache WHERE date = ?",
            (target_date.isoformat(),),
        ).fetchone()
        return dict(row) if row else None
    finally:
        conn.close()


async def get_forecast_temperatures(days: int = 7) -> list[dict]:
    """Get temperature forecast for the next N days."""
    today = date.today()
    end = today + timedelta(days=days)
    return await fetch_and_cache_temperatures(today, end)


async def get_recent_temperatures(days: int = 14) -> list[dict]:
    """Get recent past temperature data."""
    today = date.today()
    start = today - timedelta(days=days)
    return await fetch_and_cache_temperatures(start, today)
