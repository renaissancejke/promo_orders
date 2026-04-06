from rest_framework import serializers

from .models import Good, Order, OrderItem
from .services import CreateOrderInput, OrderItemInput


class OrderItemInputSerializer(serializers.Serializer):
    good_id = serializers.IntegerField(min_value=1)
    quantity = serializers.IntegerField(min_value=1)


class CreateOrderInputSerializer(serializers.Serializer):
    user_id = serializers.IntegerField(min_value=1)
    goods = OrderItemInputSerializer(many=True, allow_empty=False)
    promo_code = serializers.CharField(
        required=False,
        allow_blank=False,
        allow_null=False,
        max_length=50,
    )

    def validate_goods(self, value: list) -> list:
        good_ids = [item["good_id"] for item in value]
        if len(good_ids) != len(set(good_ids)):
            raise serializers.ValidationError(
                "Each good_id must appear at most once in the goods list."
            )
        return value

    def to_service_input(self) -> CreateOrderInput:
        data = self.validated_data
        return CreateOrderInput(
            user_id=data["user_id"],
            items=[
                OrderItemInput(good_id=g["good_id"], quantity=g["quantity"])
                for g in data["goods"]
            ],
            promo_code=data.get("promo_code"),
        )


class OrderItemOutputSerializer(serializers.ModelSerializer):
    good_id = serializers.IntegerField(source="good.id")

    class Meta:
        model = OrderItem
        fields = ["good_id", "quantity", "price", "discount", "total"]


class OrderOutputSerializer(serializers.ModelSerializer):
    goods = OrderItemOutputSerializer(source="items", many=True)

    class Meta:
        model = Order
        fields = ["user_id", "order_id", "goods", "price", "discount", "total"]

    order_id = serializers.IntegerField(source="id")
