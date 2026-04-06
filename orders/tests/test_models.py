from datetime import timedelta
from decimal import Decimal

from django.contrib.auth import get_user_model
from django.db import IntegrityError
from django.test import TestCase
from django.utils import timezone

from orders.models import Category, Good, Order, PromoCode, PromoCodeUsage

User = get_user_model()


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
    code: str = "TEST10",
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


def make_user(username: str = "alice") -> User:
    return User.objects.create_user(username=username, password="pass")


class PromCodeHelperPropertyTests(TestCase):
    def test_is_expired_false_for_future_expiry(self):
        promo = make_promo(days=1)
        self.assertFalse(promo.is_expired)

    def test_is_expired_true_for_past_expiry(self):
        promo = make_promo(days=-1)
        self.assertTrue(promo.is_expired)

    def test_is_exhausted_false_when_under_limit(self):
        promo = make_promo(max_usages=5, usage_count=4)
        self.assertFalse(promo.is_exhausted)

    def test_is_exhausted_true_when_at_limit(self):
        promo = make_promo(max_usages=5, usage_count=5)
        self.assertTrue(promo.is_exhausted)

    def test_is_exhausted_true_when_over_limit(self):
        promo = make_promo(max_usages=5, usage_count=6)
        self.assertTrue(promo.is_exhausted)


class PromoCodeUsageUniqueConstraintTests(TestCase):
    def setUp(self):
        self.user = make_user()
        self.promo = make_promo()

    def test_second_usage_for_same_user_raises_integrity_error(self):
        PromoCodeUsage.objects.create(user=self.user, promo_code=self.promo)
        with self.assertRaises(IntegrityError):
            PromoCodeUsage.objects.create(user=self.user, promo_code=self.promo)

    def test_different_users_can_use_same_promo(self):
        user2 = make_user("bob")
        PromoCodeUsage.objects.create(user=self.user, promo_code=self.promo)
        PromoCodeUsage.objects.create(user=user2, promo_code=self.promo)
        self.assertEqual(PromoCodeUsage.objects.count(), 2)
