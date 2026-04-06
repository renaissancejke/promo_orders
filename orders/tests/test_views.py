from datetime import timedelta
from decimal import Decimal

from django.contrib.auth import get_user_model
from django.test import TestCase
from django.urls import reverse
from django.utils import timezone
from rest_framework import status
from rest_framework.test import APIClient

from orders.models import Category, Good, Order, PromoCode, PromoCodeUsage

User = get_user_model()

CREATE_ORDER_URL = reverse("orders:create-order")


def make_user(username: str = "alice") -> User:
    return User.objects.create_user(username=username, password="pass")


def make_category(name: str = "Electronics") -> Category:
    return Category.objects.create(name=name)


def make_good(
    category: Category,
    name: str = "Laptop",
    price: Decimal = Decimal("100.00"),
    is_promo_excluded: bool = False,
) -> Good:
    return Good.objects.create(
        name=name, price=price, category=category, is_promo_excluded=is_promo_excluded
    )


def make_promo(
    code: str = "SAVE10",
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


class CreateOrderHappyPathTests(TestCase):
    def setUp(self):
        self.client = APIClient()
        self.user = make_user()
        self.cat = make_category()
        self.good = make_good(self.cat, price=Decimal("100.00"))

    def test_returns_201_without_promo(self):
        payload = {
            "user_id": self.user.pk,
            "goods": [{"good_id": self.good.pk, "quantity": 2}],
        }
        response = self.client.post(CREATE_ORDER_URL, payload, format="json")
        self.assertEqual(response.status_code, status.HTTP_201_CREATED)

    def test_response_shape_without_promo(self):
        payload = {
            "user_id": self.user.pk,
            "goods": [{"good_id": self.good.pk, "quantity": 2}],
        }
        data = self.client.post(CREATE_ORDER_URL, payload, format="json").data
        self.assertIn("order_id", data)
        self.assertIn("user_id", data)
        self.assertIn("goods", data)
        self.assertIn("price", data)
        self.assertIn("discount", data)
        self.assertIn("total", data)

    def test_totals_correct_without_promo(self):
        payload = {
            "user_id": self.user.pk,
            "goods": [{"good_id": self.good.pk, "quantity": 2}],
        }
        data = self.client.post(CREATE_ORDER_URL, payload, format="json").data
        self.assertEqual(Decimal(data["price"]), Decimal("200.00"))
        self.assertEqual(Decimal(data["total"]), Decimal("200.00"))
        self.assertEqual(Decimal(data["discount"]), Decimal("0.000"))

    def test_returns_201_with_valid_promo(self):
        promo = make_promo(discount=Decimal("0.10"))
        payload = {
            "user_id": self.user.pk,
            "goods": [{"good_id": self.good.pk, "quantity": 1}],
            "promo_code": promo.code,
        }
        response = self.client.post(CREATE_ORDER_URL, payload, format="json")
        self.assertEqual(response.status_code, status.HTTP_201_CREATED)

    def test_totals_correct_with_promo(self):
        promo = make_promo(discount=Decimal("0.10"))
        payload = {
            "user_id": self.user.pk,
            "goods": [{"good_id": self.good.pk, "quantity": 1}],
            "promo_code": promo.code,
        }
        data = self.client.post(CREATE_ORDER_URL, payload, format="json").data
        self.assertEqual(Decimal(data["price"]), Decimal("100.00"))
        self.assertEqual(Decimal(data["total"]), Decimal("90.00"))
        self.assertEqual(Decimal(data["discount"]), Decimal("0.100"))

    def test_order_persisted_to_db(self):
        payload = {
            "user_id": self.user.pk,
            "goods": [{"good_id": self.good.pk, "quantity": 1}],
        }
        self.client.post(CREATE_ORDER_URL, payload, format="json")
        self.assertEqual(Order.objects.count(), 1)

    def test_good_item_fields_present_in_response(self):
        payload = {
            "user_id": self.user.pk,
            "goods": [{"good_id": self.good.pk, "quantity": 2}],
        }
        data = self.client.post(CREATE_ORDER_URL, payload, format="json").data
        item = data["goods"][0]
        for field in ("good_id", "quantity", "price", "discount", "total"):
            self.assertIn(field, item)


class CreateOrderPromoValidationTests(TestCase):
    def setUp(self):
        self.client = APIClient()
        self.user = make_user()
        self.cat = make_category()
        self.good = make_good(self.cat)

    def _post(self, promo_code: str) -> dict:
        payload = {
            "user_id": self.user.pk,
            "goods": [{"good_id": self.good.pk, "quantity": 1}],
            "promo_code": promo_code,
        }
        return self.client.post(CREATE_ORDER_URL, payload, format="json")

    def test_400_for_nonexistent_promo(self):
        response = self._post("DOESNOTEXIST")
        self.assertEqual(response.status_code, status.HTTP_400_BAD_REQUEST)
        self.assertIn("error", response.data)

    def test_400_for_expired_promo(self):
        promo = make_promo(code="EXPIRED", days=-1)
        response = self._post(promo.code)
        self.assertEqual(response.status_code, status.HTTP_400_BAD_REQUEST)

    def test_400_for_exhausted_promo(self):
        promo = make_promo(code="MAXED", max_usages=1, usage_count=1)
        response = self._post(promo.code)
        self.assertEqual(response.status_code, status.HTTP_400_BAD_REQUEST)

    def test_400_for_already_used_promo(self):
        promo = make_promo()
        PromoCodeUsage.objects.create(user=self.user, promo_code=promo)
        response = self._post(promo.code)
        self.assertEqual(response.status_code, status.HTTP_400_BAD_REQUEST)

    def test_no_order_created_on_promo_error(self):
        self._post("GHOST")
        self.assertEqual(Order.objects.count(), 0)


class CreateOrderSerializerValidationTests(TestCase):
    def setUp(self):
        self.client = APIClient()
        self.user = make_user()
        self.cat = make_category()
        self.good = make_good(self.cat)

    def test_400_when_goods_list_is_empty(self):
        payload = {"user_id": self.user.pk, "goods": []}
        response = self.client.post(CREATE_ORDER_URL, payload, format="json")
        self.assertEqual(response.status_code, status.HTTP_400_BAD_REQUEST)

    def test_400_when_quantity_is_zero(self):
        payload = {
            "user_id": self.user.pk,
            "goods": [{"good_id": self.good.pk, "quantity": 0}],
        }
        response = self.client.post(CREATE_ORDER_URL, payload, format="json")
        self.assertEqual(response.status_code, status.HTTP_400_BAD_REQUEST)

    def test_400_when_user_id_missing(self):
        payload = {"goods": [{"good_id": self.good.pk, "quantity": 1}]}
        response = self.client.post(CREATE_ORDER_URL, payload, format="json")
        self.assertEqual(response.status_code, status.HTTP_400_BAD_REQUEST)

    def test_400_when_duplicate_good_ids(self):
        payload = {
            "user_id": self.user.pk,
            "goods": [
                {"good_id": self.good.pk, "quantity": 1},
                {"good_id": self.good.pk, "quantity": 2},
            ],
        }
        response = self.client.post(CREATE_ORDER_URL, payload, format="json")
        self.assertEqual(response.status_code, status.HTTP_400_BAD_REQUEST)

    def test_400_when_user_does_not_exist(self):
        payload = {
            "user_id": 99999,
            "goods": [{"good_id": self.good.pk, "quantity": 1}],
        }
        response = self.client.post(CREATE_ORDER_URL, payload, format="json")
        self.assertEqual(response.status_code, status.HTTP_400_BAD_REQUEST)

    def test_400_when_good_does_not_exist(self):
        payload = {
            "user_id": self.user.pk,
            "goods": [{"good_id": 99999, "quantity": 1}],
        }
        response = self.client.post(CREATE_ORDER_URL, payload, format="json")
        self.assertEqual(response.status_code, status.HTTP_400_BAD_REQUEST)

    def test_400_when_promo_code_is_blank(self):
        payload = {
            "user_id": self.user.pk,
            "goods": [{"good_id": self.good.pk, "quantity": 1}],
            "promo_code": "",
        }
        response = self.client.post(CREATE_ORDER_URL, payload, format="json")
        self.assertEqual(response.status_code, status.HTTP_400_BAD_REQUEST)

    def test_405_on_get_request(self):
        response = self.client.get(CREATE_ORDER_URL)
        self.assertEqual(response.status_code, status.HTTP_405_METHOD_NOT_ALLOWED)
