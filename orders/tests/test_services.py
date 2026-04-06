from datetime import timedelta
from decimal import Decimal

from django.contrib.auth import get_user_model
from django.test import TestCase
from django.utils import timezone

from orders.exceptions import (
    OrderValidationError,
    PromoCodeAlreadyUsedError,
    PromoCodeExhaustedError,
    PromoCodeExpiredError,
    PromoCodeNotFoundError,
)
from orders.models import Category, Good, Order, OrderItem, PromoCode, PromoCodeUsage
from orders.services import CreateOrderInput, OrderItemInput, create_order

User = get_user_model()


def make_user(username: str = "alice") -> User:
    return User.objects.create_user(username=username, password="pass")


def make_category(name: str = "Electronics") -> Category:
    return Category.objects.create(name=name)


def make_good(
    category: Category,
    name: str = "Laptop",
    price: Decimal = Decimal("1000.00"),
    is_promo_excluded: bool = False,
) -> Good:
    return Good.objects.create(
        name=name,
        price=price,
        category=category,
        is_promo_excluded=is_promo_excluded,
    )


def make_promo(
    code: str = "PROMO10",
    discount: Decimal = Decimal("0.10"),
    days: int = 30,
    max_usages: int = 100,
    usage_count: int = 0,
    category: Category | None = None,
) -> PromoCode:
    return PromoCode.objects.create(
        code=code,
        discount=discount,
        expires_at=timezone.now() + timedelta(days=days),
        max_usages=max_usages,
        usage_count=usage_count,
        category=category,
    )


def make_input(
    user: User,
    goods: list[Good],
    quantities: list[int] | None = None,
    promo_code: str | None = None,
) -> CreateOrderInput:
    if quantities is None:
        quantities = [1] * len(goods)
    return CreateOrderInput(
        user_id=user.pk,
        items=[
            OrderItemInput(good_id=g.pk, quantity=q)
            for g, q in zip(goods, quantities)
        ],
        promo_code=promo_code,
    )



class CreateOrderWithoutPromoTests(TestCase):
    def setUp(self):
        self.user = make_user()
        self.cat = make_category()
        self.good = make_good(self.cat, price=Decimal("200.00"))

    def test_order_created_with_correct_totals(self):
        order = create_order(make_input(self.user, [self.good], quantities=[3]))
        self.assertEqual(order.price, Decimal("600.00"))
        self.assertEqual(order.discount, Decimal("0.000"))
        self.assertEqual(order.total, Decimal("600.00"))

    def test_order_item_has_correct_snapshot_price(self):
        create_order(make_input(self.user, [self.good]))
        item = OrderItem.objects.get()
        self.assertEqual(item.price, Decimal("200.00"))
        self.assertEqual(item.discount, Decimal("0"))
        self.assertEqual(item.total, Decimal("200.00"))

    def test_order_linked_to_correct_user(self):
        order = create_order(make_input(self.user, [self.good]))
        self.assertEqual(order.user_id, self.user.pk)

    def test_no_promo_usage_record_created(self):
        create_order(make_input(self.user, [self.good]))
        self.assertEqual(PromoCodeUsage.objects.count(), 0)


class CreateOrderWithPromoTests(TestCase):
    def setUp(self):
        self.user = make_user()
        self.cat = make_category()
        self.good = make_good(self.cat, price=Decimal("100.00"))
        self.promo = make_promo(discount=Decimal("0.10"))

    def test_discount_applied_to_eligible_item(self):
        order = create_order(make_input(self.user, [self.good], promo_code=self.promo.code))
        self.assertEqual(order.total, Decimal("90.00"))

    def test_order_discount_field_reflects_effective_rate(self):
        order = create_order(make_input(self.user, [self.good], promo_code=self.promo.code))
        self.assertEqual(order.discount, Decimal("0.100"))

    def test_promo_usage_record_created(self):
        create_order(make_input(self.user, [self.good], promo_code=self.promo.code))
        self.assertEqual(PromoCodeUsage.objects.count(), 1)

    def test_promo_usage_count_incremented(self):
        create_order(make_input(self.user, [self.good], promo_code=self.promo.code))
        self.promo.refresh_from_db()
        self.assertEqual(self.promo.usage_count, 1)

    def test_multiple_items_correct_blended_discount(self):
        """Order has one eligible and one excluded item; blended discount < promo rate."""
        excluded = make_good(self.cat, name="Excluded", price=Decimal("100.00"), is_promo_excluded=True)
        order = create_order(
            make_input(self.user, [self.good, excluded], promo_code=self.promo.code)
        )
        self.assertEqual(order.price, Decimal("200.00"))
        self.assertEqual(order.total, Decimal("190.00"))
        self.assertEqual(order.discount, Decimal("0.050"))


class PromoCodeNotFoundTests(TestCase):
    def setUp(self):
        self.user = make_user()
        self.good = make_good(make_category())

    def test_raises_when_code_does_not_exist(self):
        with self.assertRaises(PromoCodeNotFoundError):
            create_order(make_input(self.user, [self.good], promo_code="NONEXISTENT"))


class PromoCodeExpiredTests(TestCase):
    def setUp(self):
        self.user = make_user()
        self.good = make_good(make_category())
        self.promo = make_promo(days=-1)

    def test_raises_when_code_is_expired(self):
        with self.assertRaises(PromoCodeExpiredError):
            create_order(make_input(self.user, [self.good], promo_code=self.promo.code))

    def test_no_order_persisted_after_expired_code(self):
        try:
            create_order(make_input(self.user, [self.good], promo_code=self.promo.code))
        except PromoCodeExpiredError:
            pass
        self.assertEqual(Order.objects.count(), 0)


class PromoCodeExhaustedTests(TestCase):
    def setUp(self):
        self.user = make_user()
        self.good = make_good(make_category())
        self.promo = make_promo(max_usages=5, usage_count=5)

    def test_raises_when_usage_limit_reached(self):
        with self.assertRaises(PromoCodeExhaustedError):
            create_order(make_input(self.user, [self.good], promo_code=self.promo.code))


class PromoCodeAlreadyUsedTests(TestCase):
    def setUp(self):
        self.user = make_user()
        self.good = make_good(make_category())
        self.promo = make_promo()
        PromoCodeUsage.objects.create(user=self.user, promo_code=self.promo)

    def test_raises_when_user_already_used_code(self):
        with self.assertRaises(PromoCodeAlreadyUsedError):
            create_order(make_input(self.user, [self.good], promo_code=self.promo.code))

    def test_different_user_can_still_use_same_code(self):
        other = make_user("bob")
        order = create_order(make_input(other, [self.good], promo_code=self.promo.code))
        self.assertIsNotNone(order.pk)


class PromoCodeCategoryRestrictionTests(TestCase):
    def setUp(self):
        self.user = make_user()
        self.electronics = make_category("Electronics")
        self.clothing = make_category("Clothing")
        self.laptop = make_good(self.electronics, name="Laptop", price=Decimal("1000.00"))
        self.shirt = make_good(self.clothing, name="Shirt", price=Decimal("50.00"))
        self.promo = make_promo(category=self.electronics, discount=Decimal("0.20"))

    def test_discount_applied_to_matching_category_item(self):
        order = create_order(make_input(self.user, [self.laptop], promo_code=self.promo.code))
        self.assertEqual(order.total, Decimal("800.00"))

    def test_no_discount_for_non_matching_category_item(self):
        order = create_order(make_input(self.user, [self.shirt], promo_code=self.promo.code))
        self.assertEqual(order.total, Decimal("50.00"))
        self.assertEqual(order.discount, Decimal("0.000"))

    def test_mixed_cart_partial_discount(self):
        order = create_order(
            make_input(self.user, [self.laptop, self.shirt], promo_code=self.promo.code)
        )
        self.assertEqual(order.price, Decimal("1050.00"))
        self.assertEqual(order.total, Decimal("850.00"))


class PromoExcludedGoodTests(TestCase):
    def setUp(self):
        self.user = make_user()
        self.cat = make_category()
        self.excluded_good = make_good(self.cat, price=Decimal("500.00"), is_promo_excluded=True)
        self.promo = make_promo(discount=Decimal("0.15"))

    def test_no_discount_applied_to_excluded_good(self):
        order = create_order(
            make_input(self.user, [self.excluded_good], promo_code=self.promo.code)
        )
        self.assertEqual(order.total, Decimal("500.00"))
        self.assertEqual(order.discount, Decimal("0.000"))

    def test_item_discount_field_is_zero_for_excluded_good(self):
        create_order(make_input(self.user, [self.excluded_good], promo_code=self.promo.code))
        item = OrderItem.objects.get()
        self.assertEqual(item.discount, Decimal("0"))



class OrderValidationTests(TestCase):
    def setUp(self):
        self.user = make_user()
        self.cat = make_category()
        self.good = make_good(self.cat)

    def test_raises_when_user_does_not_exist(self):
        data = CreateOrderInput(
            user_id=99999,
            items=[OrderItemInput(good_id=self.good.pk, quantity=1)],
        )
        with self.assertRaises(OrderValidationError):
            create_order(data)

    def test_raises_when_good_does_not_exist(self):
        data = CreateOrderInput(
            user_id=self.user.pk,
            items=[OrderItemInput(good_id=99999, quantity=1)],
        )
        with self.assertRaises(OrderValidationError):
            create_order(data)
