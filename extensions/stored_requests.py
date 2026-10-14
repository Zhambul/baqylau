# Copyright (c) 2026 Zhambyl Yermagambet
"""Read the capability request that a job stored when the host accepted it."""

from baqylau_extension_api.models.documents import Diagnostic
from pydantic import BaseModel, ValidationError

from repository.contract.extension_jobs import ExtensionJob

INVALID_REQUEST = Diagnostic(
    code="host.request_not_valid",
    message="The stored request is not valid for this host version, so the job did not run.",
)


def stored_request[Request: BaseModel](model: type[Request], job: ExtensionJob) -> Request | None:
    """Read the stored request of an accepted job.

    A host update can change the request model, so an old request can be not
    valid. Such a job can never run, so it fails with `INVALID_REQUEST`.
    Otherwise it stays accepted, and the executor tries it after each batch.

    Returns:
        The request, or None when it is not valid.

    """
    try:
        return model.model_validate_json(job.request)
    except ValidationError:
        return None
