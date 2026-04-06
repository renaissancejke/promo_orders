class PromoCodeError(Exception):
    
    default_message: str = "Invalid promo code."

    def __init__(self, message: str | None = None) -> None:
        self.message = message or self.default_message
        super().__init__(self.message)


class PromoCodeNotFoundError(PromoCodeError):
    default_message = "Promo code does not exist."


class PromoCodeExpiredError(PromoCodeError):
    default_message = "Promo code has expired."


class PromoCodeExhaustedError(PromoCodeError):
    default_message = "Promo code has reached its maximum number of usages."


class PromoCodeAlreadyUsedError(PromoCodeError):
    default_message = "You have already used this promo code."


class OrderValidationError(Exception):

    def __init__(self, message: str) -> None:
        self.message = message
        super().__init__(message)
