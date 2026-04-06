from rest_framework import status
from rest_framework.request import Request
from rest_framework.response import Response
from rest_framework.views import APIView

from .exceptions import OrderValidationError, PromoCodeError
from .serializers import CreateOrderInputSerializer, OrderOutputSerializer
from .services import create_order


class CreateOrderView(APIView):

    def post(self, request: Request) -> Response:
        input_serializer = CreateOrderInputSerializer(data=request.data)
        if not input_serializer.is_valid():
            return Response(
                {"errors": input_serializer.errors},
                status=status.HTTP_400_BAD_REQUEST,
            )

        try:
            order = create_order(input_serializer.to_service_input())
        except PromoCodeError as exc:
            return Response(
                {"error": exc.message},
                status=status.HTTP_400_BAD_REQUEST,
            )
        except OrderValidationError as exc:
            return Response(
                {"error": exc.message},
                status=status.HTTP_400_BAD_REQUEST,
            )

        return Response(
            OrderOutputSerializer(order).data,
            status=status.HTTP_201_CREATED,
        )
