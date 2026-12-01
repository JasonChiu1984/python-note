from __future__ import annotations

from collections.abc import Sequence

from .domain import IdempotencyConflictError, Order, OrderLine, OrderValidationError
from .repository import InMemoryOrderRepository


def _is_positive_int(value: object) -> bool:
    # bool 是 int 的子類別：True 會被當成數量 1，必須另外排除。
    return isinstance(value, int) and not isinstance(value, bool) and value > 0


class OrderService:
    def __init__(self, repository: InMemoryOrderRepository) -> None:
        self._repository = repository

    def place_order(
        self,
        customer_id: str,
        lines: Sequence[OrderLine],
        idempotency_key: str,
    ) -> Order:
        normalized_customer = customer_id.strip()
        normalized_key = idempotency_key.strip()
        if not normalized_customer:
            raise OrderValidationError("customer_id must not be blank")
        if not normalized_key:
            raise OrderValidationError("idempotency_key must not be blank")

        order_lines = tuple(lines)
        self._validate_lines(order_lines)

        existing = self._repository.find_by_idempotency_key(normalized_key)
        if existing is not None:
            # 只有「同一個請求」的重送才回傳先前結果；同一個 key 換了客戶或品項，
            # 若照樣回傳舊訂單，新的訂單會悄悄消失，別的客戶還會看到不屬於他的資料。
            if existing.customer_id != normalized_customer or existing.lines != order_lines:
                raise IdempotencyConflictError(
                    f"idempotency_key {normalized_key!r} was already used for a different request"
                )
            return existing

        order = Order(
            id=self._repository.next_id(),
            customer_id=normalized_customer,
            lines=order_lines,
            idempotency_key=normalized_key,
        )
        self._repository.save(order)
        return order

    @staticmethod
    def _validate_lines(lines: tuple[OrderLine, ...]) -> None:
        if not lines:
            raise OrderValidationError("order must contain at least one line")
        for line in lines:
            if not isinstance(line.sku, str) or not line.sku.strip():
                raise OrderValidationError("sku must be a non-blank string")
            if not _is_positive_int(line.quantity):
                raise OrderValidationError("quantity must be a positive integer")
            if not _is_positive_int(line.unit_price_cents):
                raise OrderValidationError("unit_price_cents must be a positive integer")
