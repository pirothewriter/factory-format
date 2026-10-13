"""주문 이벤트를 처리하는 백그라운드 워커."""


def handle_order(event: dict) -> int:
    """주문 금액(정수 센트)을 돌려준다."""
    return int(event["amountCents"])
