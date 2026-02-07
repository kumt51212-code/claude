"""Alert system for kerosene delivery scheduling."""

from datetime import date
from app.database import get_connection
from app.prediction import estimate_remaining_and_empty_date


async def check_and_generate_alerts() -> list[dict]:
    """Check all customers and generate alerts for those needing refill soon."""
    conn = get_connection()
    try:
        customers = conn.execute(
            "SELECT id, name FROM customers ORDER BY name"
        ).fetchall()
    finally:
        conn.close()

    new_alerts = []

    for customer in customers:
        prediction = await estimate_remaining_and_empty_date(customer["id"])
        if prediction is None:
            continue

        days = prediction["days_until_empty"]
        remaining = prediction["remaining_liters"]

        # Determine alert type
        if days <= 3:
            alert_type = "critical"
            message = (
                f"【緊急】{customer['name']}様の灯油残量が約{remaining:.0f}Lです。"
                f"約{days}日後に空になる見込みです。至急配達を手配してください。"
            )
        elif days <= 7:
            alert_type = "warning"
            message = (
                f"【注意】{customer['name']}様の灯油残量が約{remaining:.0f}Lです。"
                f"約{days}日後に補充が必要です。配達の計画をしてください。"
            )
        else:
            continue

        # Check if similar alert already exists today
        conn2 = get_connection()
        try:
            existing = conn2.execute(
                """SELECT id FROM alerts
                   WHERE customer_id = ? AND alert_type = ?
                   AND date(created_at) = date('now', 'localtime')""",
                (customer["id"], alert_type),
            ).fetchone()

            if existing:
                continue

            conn2.execute(
                """INSERT INTO alerts (customer_id, alert_type, message, estimated_empty_date)
                   VALUES (?, ?, ?, ?)""",
                (customer["id"], alert_type, message,
                 prediction["estimated_empty_date"]),
            )
            conn2.commit()

            new_alerts.append({
                "customer_id": customer["id"],
                "customer_name": customer["name"],
                "alert_type": alert_type,
                "message": message,
                "estimated_empty_date": prediction["estimated_empty_date"],
                "days_until_empty": days,
            })
        finally:
            conn2.close()

    return new_alerts


def get_active_alerts() -> list[dict]:
    """Get all unread alerts."""
    conn = get_connection()
    try:
        rows = conn.execute(
            """SELECT a.id, a.customer_id, c.name as customer_name,
                      a.alert_type, a.message, a.estimated_empty_date,
                      a.is_read, a.created_at
               FROM alerts a
               JOIN customers c ON a.customer_id = c.id
               WHERE a.is_read = 0
               ORDER BY
                 CASE a.alert_type WHEN 'critical' THEN 0 ELSE 1 END,
                 a.created_at DESC""",
        ).fetchall()
        return [dict(row) for row in rows]
    finally:
        conn.close()


def mark_alert_read(alert_id: int) -> bool:
    conn = get_connection()
    try:
        cursor = conn.execute(
            "UPDATE alerts SET is_read = 1 WHERE id = ?", (alert_id,)
        )
        conn.commit()
        return cursor.rowcount > 0
    finally:
        conn.close()


def get_all_alerts(limit: int = 50) -> list[dict]:
    """Get recent alerts including read ones."""
    conn = get_connection()
    try:
        rows = conn.execute(
            """SELECT a.id, a.customer_id, c.name as customer_name,
                      a.alert_type, a.message, a.estimated_empty_date,
                      a.is_read, a.created_at
               FROM alerts a
               JOIN customers c ON a.customer_id = c.id
               ORDER BY a.created_at DESC
               LIMIT ?""",
            (limit,),
        ).fetchall()
        return [dict(row) for row in rows]
    finally:
        conn.close()
