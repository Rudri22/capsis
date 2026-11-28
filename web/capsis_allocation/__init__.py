"""Shared, Django-free allocation engine used by the website and model experiments."""

from .engine import (  # noqa: F401
    AllocationError,
    AllocationTimeout,
    Candidate,
    Resource,
    Result,
    SeniorSeatPreference,
    allocate,
)
