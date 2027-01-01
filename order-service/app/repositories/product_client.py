"""REST client of product-service."""
import asyncio
from collections.abc import Iterable
from uuid import UUID

import httpx
from pydantic import ValidationError

from app.core.errors import ExternalServiceError, NotFoundError
from app.core.request_context import outgoing_headers
from app.schemas.product import Product, ProductEnvelope


class ProductClient:
    def __init__(self, http: httpx.AsyncClient) -> None:
        self._http = http

    async def get(self, product_id: UUID) -> Product:
        """The current product. Raises `NotFoundError`, or `ExternalServiceError` for every other
        failure."""
        try:
            response = await self._http.get(f"/products/{product_id}", headers=outgoing_headers())
        except httpx.HTTPError as exc:
            raise ExternalServiceError("productService.unreachable") from exc
        if response.status_code == 404:
            raise NotFoundError("product.notFound", productId=str(product_id))
        if response.status_code >= 500:
            raise ExternalServiceError("productService.failed")
        if response.status_code >= 400:
            raise ExternalServiceError("productService.rejected", status=response.status_code)
        try:
            product = ProductEnvelope.model_validate_json(response.content).data
        except ValidationError as exc:
            raise ExternalServiceError("productService.empty") from exc
        if product is None:
            raise ExternalServiceError("productService.empty")
        return product

    async def get_all(self, product_ids: Iterable[UUID]) -> dict[UUID, Product | None]:
        """Each distinct product once; None when product-service does not know it."""
        ids = list(dict.fromkeys(product_ids))
        results = await asyncio.gather(
            *(self.get(product_id) for product_id in ids), return_exceptions=True
        )
        products: dict[UUID, Product | None] = {}
        for product_id, result in zip(ids, results, strict=True):
            if isinstance(result, NotFoundError):
                products[product_id] = None
            elif isinstance(result, BaseException):
                raise result
            else:
                products[product_id] = result
        return products
