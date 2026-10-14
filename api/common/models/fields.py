# Copyright (c) 2026 Zhambyl Yermagambet
"""Provide the fields module."""

# Shared field vocabulary for the request models — one owner, no re-encoding.
from typing import Annotated

from fastapi import Path
from pydantic import Field, StringConstraints

from api.config import SESSION_ID_PATTERN

RequiredText = Annotated[str, Field(min_length=1)]
Scalar = str | int | float | bool | None

# A draft sequence orders two writes. JSON can carry 1e400, which Python reads
# as infinity: that draft won every later order check, and the frame sent it
# as null. So a sequence must be a finite number.
FiniteNumber = Annotated[float, Field(allow_inf_nan=False)]

# A directory that the daemon resolves on disk. `Path.resolve()` raises for a
# NUL byte, so the request refuses that byte here. These constraints are not a
# FastAPI parameter, so the same type works in a body and in a query.
_WITHOUT_NUL = r"^[^\x00]*$"
PathText = Annotated[str, StringConstraints(pattern=_WITHOUT_NUL)]
RequiredPathText = Annotated[str, StringConstraints(min_length=1, pattern=_WITHOUT_NUL)]

# SQLite keeps a signed 64-bit integer (2**63 - 1 at most). A larger cursor
# fails in the query.
SQLITE_INTEGER_LIMIT = 9223372036854775807

# The two identifiers that arrive in a URL, constrained where they arrive.
#
# Both used to be a bare `str`, so anything at all reached the store, the
# harness registry and — truncated to 200 characters, which is not the same as
# validated — the audit rows a stream writes about itself. Declaring the shape
# here turns that into the 400 the validation handler already renders, and puts
# the constraint in /openapi.yaml where a client can read it.
#
# NOT applied to `actor_id`, deliberately: an actor id is `<session>:lead` or
# whatever a translator read off a subagent, so it has no pattern to pin.
SessionIdPath = Annotated[str, Path(pattern=SESSION_ID_PATTERN.pattern)]

# Harness names are a closed vocabulary, registered at boot from the installed
# plugins; one that fits the shape but is not registered still gets the registry's
# own 404, so this only rejects what could never be a name at all.
HarnessNamePath = Annotated[str, Path(pattern=r"^[a-z][a-z0-9_]*$")]
