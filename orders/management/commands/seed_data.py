from datetime import timedelta
from decimal import Decimal

from django.contrib.auth import get_user_model
from django.core.management.base import BaseCommand
from django.utils import timezone

from orders.models import Category, Good, PromoCode

User = get_user_model()


class Command(BaseCommand):
    help = "Populate the database with sample data for local development."

    def handle(self, *args, **options) -> None:
        self._create_users()
        self._create_categories_and_goods()
        self._create_promo_codes()
        self.stdout.write(self.style.SUCCESS("Sample data created successfully."))

    def _create_users(self) -> None:
        for username in ("alice", "bob", "charlie"):
            user, created = User.objects.get_or_create(username=username)
            if created:
                user.set_password("password")
                user.save()
                self.stdout.write(f"  Created user: {username}")

    def _create_categories_and_goods(self) -> None:
        electronics, _ = Category.objects.get_or_create(name="Electronics")
        clothing, _ = Category.objects.get_or_create(name="Clothing")
        food, _ = Category.objects.get_or_create(name="Food")

        goods = [
            ("Laptop", Decimal("1200.00"), electronics, False),
            ("Smartphone", Decimal("800.00"), electronics, False),
            ("Headphones", Decimal("150.00"), electronics, False),
            ("T-Shirt", Decimal("25.00"), clothing, False),
            ("Jeans", Decimal("60.00"), clothing, False),
            ("Luxury Watch", Decimal("5000.00"), electronics, True),
            ("Organic Coffee", Decimal("15.00"), food, False),
            ("Limited-Edition Sneakers", Decimal("300.00"), clothing, True),
        ]

        for name, price, category, excluded in goods:
            good, created = Good.objects.get_or_create(
                name=name,
                defaults={"price": price, "category": category, "is_promo_excluded": excluded},
            )
            if created:
                self.stdout.write(f"  Created good: {name}")

    def _create_promo_codes(self) -> None:
        electronics = Category.objects.get(name="Electronics")

        promos = [
            {
                "code": "SUMMER2025",
                "discount": Decimal("0.10"),
                "expires_at": timezone.now() + timedelta(days=30),
                "max_usages": 100,
                "category": None,
            },
            {
                "code": "TECH20",
                "discount": Decimal("0.20"),
                "expires_at": timezone.now() + timedelta(days=15),
                "max_usages": 50,
                "category": electronics,
            },
            {
                "code": "EXPIRED",
                "discount": Decimal("0.05"),
                "expires_at": timezone.now() - timedelta(days=1),
                "max_usages": 100,
                "category": None,
            },
            {
                "code": "MAXEDOUT",
                "discount": Decimal("0.15"),
                "expires_at": timezone.now() + timedelta(days=30),
                "max_usages": 1,
                "usage_count": 1,
                "category": None,
            },
        ]

        for data in promos:
            usage_count = data.pop("usage_count", 0)
            promo, created = PromoCode.objects.get_or_create(
                code=data["code"],
                defaults={**data, "usage_count": usage_count},
            )
            if created:
                self.stdout.write(f"  Created promo: {promo.code}")
