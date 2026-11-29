"""Shared, Django-free allocation engine used by the website and model experiments."""

from .engine import (  # noqa: F401
    AllocationError,
    Candidate,
    Resource,
    Result,
    allocate,
)
