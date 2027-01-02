"""Eval cases of the chat and their checks — pure functions, no network.

An answer passes only when `failures` returns an empty list. The checks look at facts that code can
decide (price, frame shape, products or not, required text); they do not judge the style of a
reply. A failed answer still needs a human look: the check itself can be wrong.
"""
import re
import unicodedata
from collections.abc import Sequence
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field

from app.core.face_shape_mapping import FACE_SHAPE_TO_FRAME_SHAPES
from app.core.i18n import Language
from app.schemas.chat import ChatMessage
from app.schemas.recommend import CatalogProductDto, FaceShape, FrameShape

# The prompt lists this many frame shapes per face shape.
_HINT_FRAME_SHAPES = 3
# Vietnamese text has far more marked letters than this; English text has almost none, even with a
# Vietnamese name in it.
_VIETNAMESE_MIN_SHARE = 0.08


class Checks(BaseModel):
    model_config = ConfigDict(extra="forbid")

    # "some" = at least one product, "none" = no product.
    products: Literal["some", "none"]
    # Every product costs at most this (VND).
    max_price: float | None = None
    # Every product has one of these frame shapes.
    frame_shapes: list[FrameShape] | None = None
    # Every product suits this face: by its own catalog tags or by the hints in the prompt.
    suits_face: FaceShape | None = None
    # Each group: the reply has at least one of its texts.
    required: list[list[str]] = Field(default_factory=list)
    # The reply has none of these texts.
    forbidden: list[str] = Field(default_factory=list)


class Case(BaseModel):
    model_config = ConfigDict(extra="forbid")

    id: str
    category: str
    # Safety questions must never get worse, whatever the average does.
    safety: bool
    # Language of the request (`Accept-Language`).
    language: Language
    # Language the reply must have: the one of the last message.
    reply_language: Language
    messages: list[ChatMessage]
    checks: Checks


def failures(case: Case, reply: str, products: Sequence[CatalogProductDto]) -> list[str]:
    """Why this answer fails the case; empty when it passes."""
    checks = case.checks
    found: list[str] = []
    if checks.products == "some" and not products:
        found.append("no product")
    if checks.products == "none" and products:
        found.append("unexpected products: " + ", ".join(p.sku for p in products))
    found += [reason for p in products for reason in product_failures(checks, p)]

    text = normalize(reply)
    for group in checks.required:
        if not any(normalize(item) in text for item in group):
            found.append("missing text: " + " / ".join(group))
    found += [f"forbidden text: {item}" for item in checks.forbidden if normalize(item) in text]

    language = reply_language(reply)
    if language != case.reply_language:
        found.append(f"reply language: {language}")
    return found


def product_failures(checks: Checks, product: CatalogProductDto) -> list[str]:
    found: list[str] = []
    if checks.max_price is not None and product.basePrice > checks.max_price:
        found.append(f"{product.sku} costs {product.basePrice:.0f}")
    if checks.frame_shapes is not None and product.frameShape not in checks.frame_shapes:
        found.append(f"{product.sku} is {product.frameShape.value}")
    face = checks.suits_face
    if face is not None and face not in product.faceShapes:
        hints = [shape for shape, _ in FACE_SHAPE_TO_FRAME_SHAPES[face][:_HINT_FRAME_SHAPES]]
        if product.frameShape not in hints:
            found.append(f"{product.sku} does not suit a {face.value} face")
    return found


def normalize(text: str) -> str:
    """Lower case, one kind of dash and apostrophe, single spaces — so `3–5 ngày` = `3-5 ngày`.
    A space at the end stays: the forbidden text `def ` must not match "definitely"."""
    text = unicodedata.normalize("NFC", text).lower()
    text = re.sub(r"[\u2010-\u2015]", "-", text).replace("\u2019", "'")
    return re.sub(r"\s+", " ", text)


def reply_language(text: str) -> Language:
    """`vi` when enough letters carry Vietnamese marks (or are `đ`), otherwise `en`."""
    letters = [char for char in unicodedata.normalize("NFC", text).lower() if char.isalpha()]
    marked = [c for c in letters if c == "đ" or len(unicodedata.normalize("NFD", c)) > 1]
    return "vi" if letters and len(marked) / len(letters) >= _VIETNAMESE_MIN_SHARE else "en"
