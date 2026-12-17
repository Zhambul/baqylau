# Copyright (c) 2026 Zhambyl Yermagambet
"""Read-only subscriptions on one browser connection."""

from typing import Annotated, Literal

from baqylau_extension_api.models.scopes import ExtensionScope
from pydantic import BaseModel, Field, TypeAdapter

from api.common.models.fields import SQLITE_INTEGER_LIMIT
from api.config import SESSION_ID_PATTERN

Cursor = Annotated[int, Field(ge=0, le=SQLITE_INTEGER_LIMIT)]


class Subscription(BaseModel, extra="forbid", strict=True):
    """Give each subscription an ID that the tab does not reuse."""

    id: Cursor


class GlobalSubscription(Subscription):
    """Follow changes after the session list."""

    kind: Literal["global"]
    cursor: Cursor
    view_revision: Cursor | None = None


class SessionSubscription(Subscription):
    """Follow the feed after the first page, including late entries."""

    kind: Literal["session"]
    session_id: str = Field(pattern=SESSION_ID_PATTERN.pattern, max_length=1024)
    cursor: Cursor
    view_revision: Cursor | None = None
    after_entry: Cursor | None = None
    reset_on_backlog: bool = False


class ExtensionSubscription(Subscription):
    """Watch the records of one extension in one scope."""

    kind: Literal["extension"]
    extension_id: str = Field(min_length=1, max_length=1024)
    scope: ExtensionScope


class Unsubscribe(Subscription):
    """Stop one subscription without interrupting other readers."""

    kind: Literal["close"]


type Watch = GlobalSubscription | SessionSubscription | ExtensionSubscription
Command = Annotated[Watch | Unsubscribe, Field(discriminator="kind")]
COMMAND: TypeAdapter[Command] = TypeAdapter(Command)
