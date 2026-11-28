"""Shared deadlines for accepting and completing a controller command."""

from datetime import timedelta

COMMAND_LIFETIME = timedelta(seconds=10)
# Full calibrated cycle: 3 s open + 10 s hold + 3 s close, plus delivery margin.
ANSWER_GRACE = timedelta(seconds=20)
