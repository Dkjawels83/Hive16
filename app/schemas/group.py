import uuid
from datetime import datetime
from typing import Annotated

from pydantic import BaseModel, ConfigDict, StringConstraints


class GroupCreate(BaseModel):
    """Data required to create a household group."""

    name: Annotated[
        str,
        StringConstraints(
            strip_whitespace=True,
            min_length=1,
            max_length=100,
        ),
    ]

    description: Annotated[
        str,
        StringConstraints(
            strip_whitespace=True,
            max_length=1000,
        ),
    ] | None = None


class GroupResponse(BaseModel):
    """Group details returned by the API."""

    id: uuid.UUID
    name: str
    description: str | None
    owner_id: uuid.UUID
    created_at: datetime
    updated_at: datetime

    model_config = ConfigDict(from_attributes=True)

class GroupUpdate(GroupCreate):
    """Updated name and description for a group."""