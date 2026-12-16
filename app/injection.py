# Copyright (c) 2026 Zhambyl Yermagambet
"""Resolve one singleton dependency graph for each application.

Provider signatures declare the graph for FastAPI and background services.
The application owns the instance registry, so tests and applications do not
share service objects.
"""

import functools
import inspect
from collections.abc import Callable
from typing import (
    Any,
    Protocol,
    cast,
    get_type_hints,
)

from fastapi.concurrency import run_in_threadpool
from starlette.requests import HTTPConnection

from app.injection_types import provider_from_hint

Instances = dict[Any, Any]
# A registry can keep None as the instance of a build.
NOT_BUILT = object()
REQUEST_SIGNATURE = inspect.Signature((
    inspect.Parameter("request", inspect.Parameter.POSITIONAL_OR_KEYWORD, annotation=HTTPConnection),
))


class SingletonProvider[Instance](Protocol):
    """A route dependency that gives the one instance of its build in the application."""

    async def __call__(self, request: HTTPConnection) -> Instance:
        """Return the instance; build it and its graph on a worker thread the first time."""
        ...

    @property
    def build(self) -> Callable[..., Instance]:
        """The build of the instance, which `resolve` calls with the graph of its parameters."""
        ...


def registry() -> Instances:
    """Return a fresh singleton scope.

    Returns:
        A fresh singleton scope.

    """
    instances: Instances = {}
    return instances


def seed[Instance](
    instances: Instances,
    provider: SingletonProvider[Instance],
    instance: Instance,
) -> None:
    """Set one startup value before graph resolution."""
    instances[provider.build] = instance


def singleton[Instance](build: Callable[..., Instance]) -> SingletonProvider[Instance]:
    """Return a provider that builds one instance per application.

    The provider is a coroutine with only the request as its parameter. Thus
    FastAPI calls it on the event loop, and it does not resolve the graph of
    the build for each request. FastAPI runs each synchronous dependency on a
    worker thread, and a route used to make one thread hop for each node of
    its graph: about ten for a terminal section read. The build parameters
    declare the graph, and `resolve` builds it the first time.

    Returns:
        A provider that builds one instance per application.

    """
    provider = functools.partial(_provide_singleton, build)
    functools.update_wrapper(provider, build)
    provider.__dict__.update(__signature__=REQUEST_SIGNATURE, build=build)
    return cast("SingletonProvider[Instance]", provider)


def resolve[Instance](instances: Instances, provider: SingletonProvider[Instance]) -> Instance:
    """Build one provider outside a request from the declared graph.

    Returns:
        The instance.

    """
    return _built(instances, provider.build)


def _built[Instance](instances: Instances, provider: Callable[..., Instance]) -> Instance:
    # A parameter can name a singleton provider or a plain build function.
    build: Callable[..., Instance] = getattr(provider, "build", provider)
    existing_instance = instances.get(build)
    if existing_instance is not None:
        return cast("Instance", existing_instance)
    hints = get_type_hints(build, include_extras=True)
    dependencies = {
        name: _built(instances, provider_from_hint(name, hints.get(name)))
        for name in inspect.signature(build).parameters
    }
    built_instance = build(**dependencies)
    instances[build] = built_instance
    return built_instance


async def _provide_singleton[Instance](singleton_build: Callable[..., Instance], request: HTTPConnection) -> Instance:
    instances: Instances = request.app.state.instances
    instance = instances.get(singleton_build, NOT_BUILT)
    if instance is not NOT_BUILT:
        return cast("Instance", instance)
    # A build can open a store or read files, so it does not run on the event loop.
    return await run_in_threadpool(_built, instances, singleton_build)
