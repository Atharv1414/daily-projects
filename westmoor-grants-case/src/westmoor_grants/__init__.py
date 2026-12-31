"""Westmoor Trust: grant pipeline triage and restricted fund allocation."""

from .allocation import compare, optimal_allocation
from .report import run

__all__ = ["compare", "optimal_allocation", "run"]
