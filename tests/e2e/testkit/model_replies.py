# Copyright (c) 2026 Zhambyl Yermagambet
"""Make a stored model reply fit the next run of the same conversation.

A stored reply has a place for each run value of its request (`model_requests`).
A hit puts in the values of the new request, and gives the reply new ids.
"""

from __future__ import annotations

import functools
import re
import secrets
import string

from tests.e2e.testkit import model_streams

# A reply has its own message id and tool call ids. Two sessions that get one
# stored reply must not share them, because the application uses them as ids.
REPLY_ID = re.compile(rb"\b(msg|(?:srv)?toolu)_[A-Za-z0-9]+")
PLACE = re.compile(rb"\{\{V(\d+)\}\}")
ID_LENGTH = 24
ID_ALPHABET = string.ascii_letters + string.digits


def reply_template(reply: bytes, run_values: tuple[bytes, ...]) -> bytes:
    """Replace the run values of the request in a reply with their places.

    A longer value comes first, because a shorter value can be a part of it.

    Returns:
        The reply with a place for each run value of the request.

    """
    template = model_streams.joined_stream(reply)
    for place, run_value in sorted(enumerate(run_values), key=_negative_length):
        template = template.replace(run_value, b"{{V%d}}" % place)
    return template


def filled_reply(template: bytes, run_values: tuple[bytes, ...]) -> bytes:
    """Give a stored reply new ids, and put in the run values of a new request.

    Returns:
        The reply for the new request.

    """
    with_new_ids = REPLY_ID.sub(functools.partial(_new_id, {}), template)
    return PLACE.sub(functools.partial(_run_value, run_values), with_new_ids)


def _negative_length(placed: tuple[int, bytes]) -> int:
    return -len(placed[1])


def _run_value(run_values: tuple[bytes, ...], found: re.Match[bytes]) -> bytes:
    place = int(found.group(1))
    return run_values[place] if place < len(run_values) else found.group(0)


def _new_id(new_ids: dict[bytes, bytes], found: re.Match[bytes]) -> bytes:
    suffix = "".join(secrets.choice(ID_ALPHABET) for _ in range(ID_LENGTH))
    new_id = b"%s_%s" % (found.group(1), suffix.encode())
    return new_ids.setdefault(found.group(0), new_id)
