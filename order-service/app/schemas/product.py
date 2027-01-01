"""The part of product-service's product that the cart and checkout need."""
from decimal import Decimal
from uuid import UUID

from app.schemas.common import CamelModel

PUBLISHED = "PUBLISHED"


class ProductVariant(CamelModel):
    id: UUID
    color: str | None = None
    color_hex: str | None = None
    size: str | None = None
    extra_price: Decimal | None = None
    sku_variant: str | None = None
    stock: int | None = None


class ProductImage(CamelModel):
    variant_id: UUID | None = None
    image_url: str | None = None
    is_thumbnail: bool | None = None
    sort_order: int | None = None


class Product(CamelModel):
    id: UUID | None = None
    name: str | None = None
    base_price: Decimal | None = None
    status: str | None = None
    variants: list[ProductVariant] | None = None
    images: list[ProductImage] | None = None

    def variant(self, variant_id: UUID) -> ProductVariant | None:
        return next((item for item in self.variants or [] if item.id == variant_id), None)

    def unit_price(self, variant: ProductVariant) -> Decimal:
        return (self.base_price or Decimal(0)) + (variant.extra_price or Decimal(0))

    def image_url(self, variant_id: UUID) -> str | None:
        images = self.images or []
        of_variant = [image for image in images if image.variant_id == variant_id]
        best = (
            _thumbnail(of_variant)
            or min(of_variant, key=_sort_key, default=None)
            or _thumbnail(images)
            or next(iter(images), None)
        )
        return best.image_url if best else None


def _thumbnail(images: list[ProductImage]) -> ProductImage | None:
    return next((image for image in images if image.is_thumbnail), None)


def _sort_key(image: ProductImage) -> tuple[bool, int]:
    # Images without a sort order come last.
    return image.sort_order is None, image.sort_order or 0


class ProductEnvelope(CamelModel):
    data: Product | None = None
