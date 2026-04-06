from __future__ import annotations

from dataclasses import dataclass
from decimal import ROUND_HALF_UP, Decimal
from typing import Optional

from django.contrib.auth import get_user_model
from django.db import transaction
from django.utils import timezone

from .exceptions import (
    OrderValidationError,
    PromoCodeAlreadyUsedError,
    PromoCodeError,
    PromoCodeExhaustedError,
    PromoCodeExpiredError,
    PromoCodeNotFoundError,
)
from .models import Good, Order, OrderItem, PromoCode, PromoCodeUsage

User = get_user_model()

_ZERO = Decimal("0")
_TWO_PLACES = Decimal("0.01")


@dataclass(frozen=True)
class OrderItemInput:
    good_id: int
    quantity: int


@dataclass(frozen=True)
class CreateOrderInput:
    user_id: int
    items: list[OrderItemInput]
    promo_code: Optional[str] = None


def create_order(data: CreateOrderInput) -> Order:

    with transaction.atomic():
        user = _get_user(data.user_id)
        goods_map = _get_goods(data.items)
        promo = _resolve_promo_code(data.promo_code, data.user_id) if data.promo_code else None

        order_items_data = _build_order_items(data.items, goods_map, promo)
        order = _persist_order(user, promo, order_items_data)

        if promo is not None:
            _record_promo_usage(user, promo)

    return (
        Order.objects.select_related("user", "promo_code")
        .prefetch_related("items__good")
        .get(pk=order.pk)
    )



def _get_user(user_id: int) -> User:
    try:
        return User.objects.get(pk=user_id)
    except User.DoesNotExist:
        raise OrderValidationError(f"User with id={user_id} does not exist.")


def _get_goods(items: list[OrderItemInput]) -> dict[int, Good]:
    requested_ids = {item.good_id for item in items}
    goods = Good.objects.select_related("category").filter(pk__in=requested_ids)
    goods_map = {g.pk: g for g in goods}

    missing = requested_ids - goods_map.keys()
    if missing:
        raise OrderValidationError(
            f"The following good IDs do not exist: {sorted(missing)}."
        )

    return goods_map


def _resolve_promo_code(code: str, user_id: int) -> PromoCode:

    try:
        promo = PromoCode.objects.select_for_update().get(code=code)
    except PromoCode.DoesNotExist:
        raise PromoCodeNotFoundError()

    if promo.is_expired:
        raise PromoCodeExpiredError()

    if promo.is_exhausted:
        raise PromoCodeExhaustedError()

    already_used = PromoCodeUsage.objects.filter(
        user_id=user_id, promo_code=promo
    ).exists()
    if already_used:
        raise PromoCodeAlreadyUsedError()

    return promo


def _discount_for_item(good: Good, promo: PromoCode | None) -> Decimal:

    if promo is None:
        return _ZERO
    if good.is_promo_excluded:
        return _ZERO
    if promo.category_id is not None and good.category_id != promo.category_id:
        return _ZERO
    return promo.discount


@dataclass
class _OrderItemData:
    good: Good
    quantity: int
    price: Decimal
    discount: Decimal
    total: Decimal


def _build_order_items(
    items: list[OrderItemInput],
    goods_map: dict[int, Good],
    promo: PromoCode | None,
) -> list[_OrderItemData]:
    result = []
    for item in items:
        good = goods_map[item.good_id]
        discount = _discount_for_item(good, promo)
        line_price = good.price * item.quantity
        line_total = (line_price * (1 - discount)).quantize(_TWO_PLACES, rounding=ROUND_HALF_UP)

        result.append(
            _OrderItemData(
                good=good,
                quantity=item.quantity,
                price=good.price,
                discount=discount,
                total=line_total,
            )
        )
    return result


def _compute_order_totals(
    items: list[_OrderItemData],
) -> tuple[Decimal, Decimal, Decimal]:

    price = sum((i.price * i.quantity for i in items), _ZERO).quantize(
        _TWO_PLACES, rounding=ROUND_HALF_UP
    )
    total = sum((i.total for i in items), _ZERO).quantize(
        _TWO_PLACES, rounding=ROUND_HALF_UP
    )
    saved = price - total
    effective_discount = (saved / price).quantize(Decimal("0.001"), rounding=ROUND_HALF_UP) if price else _ZERO
    return price, effective_discount, total


def _persist_order(
    user: User,
    promo: PromoCode | None,
    items: list[_OrderItemData],
) -> Order:
    price, effective_discount, total = _compute_order_totals(items)

    order = Order.objects.create(
        user=user,
        promo_code=promo,
        price=price,
        discount=effective_discount,
        total=total,
    )

    OrderItem.objects.bulk_create(
        [
            OrderItem(
                order=order,
                good=item.good,
                quantity=item.quantity,
                price=item.price,
                discount=item.discount,
                total=item.total,
            )
            for item in items
        ]
    )

    return order


def _record_promo_usage(user: User, promo: PromoCode) -> None:
    PromoCodeUsage.objects.create(user=user, promo_code=promo)
    PromoCode.objects.filter(pk=promo.pk).update(usage_count=promo.usage_count + 1)
