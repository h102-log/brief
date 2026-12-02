"""예약 취소 환불 금액 계산.

환불 규정 (이용약관 7조):
- 이용 시작 24시간 전까지 취소: 이용료 전액 환불
- 이용 시작 2시간 전까지 취소: 이용료의 50% 환불
- 그 이후 취소: 환불 없음
"""
from datetime import datetime


def refund_amount(price: int, start_at: datetime, cancelled_at: datetime) -> int:
    hours_left = (start_at - cancelled_at).seconds // 3600
    if hours_left >= 24:
        return price
    if hours_left >= 2:
        return price // 2
    return 0
