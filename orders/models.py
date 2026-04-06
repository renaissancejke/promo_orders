from decimal import Decimal

from django.contrib.auth import get_user_model
from django.core.validators import MaxValueValidator, MinValueValidator
from django.db import models
from django.utils import timezone

User = get_user_model()


class Category(models.Model):

    name = models.CharField(max_length=100, unique=True)

    class Meta:
        verbose_name = "Category"
        verbose_name_plural = "Categories"
        ordering = ["name"]

    def __str__(self) -> str:
        return self.name


class Good(models.Model):

    name = models.CharField(max_length=200)
    price = models.DecimalField(
        max_digits=12,
        decimal_places=2,
        validators=[MinValueValidator(Decimal("0.01"))],
    )
    category = models.ForeignKey(
        Category,
        on_delete=models.PROTECT,
        related_name="goods",
    )
    is_promo_excluded = models.BooleanField(
        default=False,
        help_text="When True this item is excluded from all promotional discounts.",
    )

    class Meta:
        verbose_name = "Good"
        verbose_name_plural = "Goods"
        ordering = ["name"]

    def __str__(self) -> str:
        return f"{self.name} ({self.price})"


class PromoCode(models.Model):

    code = models.CharField(max_length=50, unique=True, db_index=True)
    discount = models.DecimalField(
        max_digits=4,
        decimal_places=3,
        validators=[
            MinValueValidator(Decimal("0.001")),
            MaxValueValidator(Decimal("1.000")),
        ],
        help_text="Fractional discount: 0.1 means 10 %.",
    )
    expires_at = models.DateTimeField()
    max_usages = models.PositiveIntegerField()
    usage_count = models.PositiveIntegerField(default=0)
    category = models.ForeignKey(
        Category,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="promo_codes",
        help_text="Leave blank to allow the code for all categories.",
    )

    class Meta:
        verbose_name = "Promo Code"
        verbose_name_plural = "Promo Codes"

    def __str__(self) -> str:
        return self.code


    @property
    def is_expired(self) -> bool:
        return timezone.now() > self.expires_at

    @property
    def is_exhausted(self) -> bool:
        return self.usage_count >= self.max_usages


class PromoCodeUsage(models.Model):

    user = models.ForeignKey(
        User,
        on_delete=models.CASCADE,
        related_name="promo_code_usages",
    )
    promo_code = models.ForeignKey(
        PromoCode,
        on_delete=models.CASCADE,
        related_name="usages",
    )
    used_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        verbose_name = "Promo Code Usage"
        verbose_name_plural = "Promo Code Usages"
        constraints = [
            models.UniqueConstraint(
                fields=["user", "promo_code"],
                name="unique_promo_usage_per_user",
            )
        ]

    def __str__(self) -> str:
        return f"{self.user} used {self.promo_code} at {self.used_at}"


class Order(models.Model):

    user = models.ForeignKey(
        User,
        on_delete=models.PROTECT,
        related_name="orders",
    )
    promo_code = models.ForeignKey(
        PromoCode,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="orders",
    )
    price = models.DecimalField(
        max_digits=14,
        decimal_places=2,
        help_text="Total price before any discount.",
    )
    discount = models.DecimalField(
        max_digits=4,
        decimal_places=3,
        default=Decimal("0"),
        help_text="Effective discount fraction applied to the whole order.",
    )
    total = models.DecimalField(
        max_digits=14,
        decimal_places=2,
        help_text="Amount payable after discount.",
    )
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        verbose_name = "Order"
        verbose_name_plural = "Orders"
        ordering = ["-created_at"]

    def __str__(self) -> str:
        return f"Order #{self.pk} by {self.user}"


class OrderItem(models.Model):

    order = models.ForeignKey(
        Order,
        on_delete=models.CASCADE,
        related_name="items",
    )
    good = models.ForeignKey(
        Good,
        on_delete=models.PROTECT,
        related_name="order_items",
    )
    quantity = models.PositiveIntegerField(
        validators=[MinValueValidator(1)],
    )
    price = models.DecimalField(
        max_digits=12,
        decimal_places=2,
        help_text="Unit price at order creation time.",
    )
    discount = models.DecimalField(
        max_digits=4,
        decimal_places=3,
        default=Decimal("0"),
        help_text="Discount fraction applied to this line.",
    )
    total = models.DecimalField(
        max_digits=14,
        decimal_places=2,
        help_text="Line total after discount.",
    )

    class Meta:
        verbose_name = "Order Item"
        verbose_name_plural = "Order Items"

    def __str__(self) -> str:
        return f"{self.quantity}× {self.good} in Order #{self.order_id}"
