import uuid
from datetime import datetime

from app.schemas.common import RequestModel, ResponseModel
from app.schemas.rules import Flag, ReceiverName, ReceiverPhone, StreetAddress


class AddressRequest(RequestModel):
    receiver_name: ReceiverName
    receiver_phone: ReceiverPhone
    address: StreetAddress
    is_default: Flag = False


class AddressDto(ResponseModel):
    id: uuid.UUID
    receiver_name: str
    receiver_phone: str
    address: str
    is_default: bool
    # UTC, without an offset.
    created_at: datetime
