# Copyright (c) 2026 Zhambyl Yermagambet
"""The initial browser view of a session."""

from pydantic import BaseModel

from api.sessiondata.models.entry import EntryPageResponse
from api.sessiondata.models.session_data import SessionDataResponse


class SessionViewResponse(BaseModel):
    """A session snapshot and the first page at its cursor."""

    snapshot: SessionDataResponse
    page: EntryPageResponse
