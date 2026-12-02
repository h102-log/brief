from datetime import datetime, timedelta

from app.services.refund import refund_amount

NOW = datetime(2026, 3, 2, 9, 0)


def test_half_refund_three_hours_before():
    assert refund_amount(10000, NOW + timedelta(hours=3), NOW) == 5000


def test_no_refund_one_hour_before():
    assert refund_amount(10000, NOW + timedelta(hours=1), NOW) == 0
