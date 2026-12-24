# Copyright (C) 2025-2026 Erik Medeossi
# This file is part of Open Lab Automation.
# Licensed under the GNU General Public License v3.0; see the LICENSE file.

"""Errors of the call layer (CALL-001..005).

MINIMAL version written by the transport/executor session so both sessions can build on a
common base; the library/planner session owns this file from now on and may extend or
reshape it. The step executor depends only on ``StepFailedError(call, step_index, cause)``
with ``.code == "CALL-004"``.
"""

from typing import Optional


class CallError(Exception):
    """Base class. ``code`` is the stable ``CALL-xxx`` identifier; ``instrument`` is the name of
    the instrument in the project, once it is known (``name_instrument``)."""

    code = "CALL-000"
    instrument: Optional[str] = None

    def __init__(
        self,
        message: str,
        call: Optional[str] = None,
        step_index: Optional[int] = None,
        cause: Optional[BaseException] = None,
    ):
        self.call = call
        self.step_index = step_index
        self.cause = cause
        self.message = message
        super().__init__(f"[{self.code}] {message}")

    def name_instrument(self, name: str, model: str = "") -> None:
        """Write which instrument it was before the message: ``[CALL-004] LOAD1 (model): call...``.
        The call layer knows the call and not who it was for, and two instruments of a bench often
        have the same call. Only the first name is kept."""
        if self.instrument is not None:
            return
        self.instrument = name
        self.message = f"{name} ({model}): {self.message}" if model else f"{name}: {self.message}"
        self.args = (f"[{self.code}] {self.message}",)


class CallNotSupportedError(CallError):
    """CALL-001: the call is not defined for this model."""

    code = "CALL-001"


class ValueNotHandledError(CallError):
    """CALL-002: the value is not handled by this model (missing map entry)."""

    code = "CALL-002"


class InvalidArgumentError(CallError):
    """CALL-003: invalid argument (type, enum, range, capability limit)."""

    code = "CALL-003"


class StepFailedError(CallError):
    """CALL-004: a step of the call failed (transport error, bad answer)."""

    code = "CALL-004"

    def __init__(self, call: str, step_index: int, cause: BaseException):
        detail = f"{type(cause).__name__}: {cause}"
        super().__init__(
            f"call '{call}' failed at step {step_index}: {detail}",
            call=call,
            step_index=step_index,
            cause=cause,
        )


class InstrumentNotConnectedError(CallError):
    """INST-006: the instrument cannot be reached, so the command is not sent. ``code`` is
    replaced by the reason when it is known (VISA-002: the address does not answer, VISA-005:
    VISA is not installed, INST-005: the instrument has no address)."""

    code = "INST-006"

    def __init__(self, message, call=None, code=None, cause=None):
        if code is not None:
            self.code = code
        super().__init__(message, call=call, cause=cause)


class ResponseNotRecognisedError(CallError):
    """CALL-005: the answer could not be interpreted."""

    code = "CALL-005"


class ManualActionCancelledError(CallError):
    """CALL-006: the operator cancelled a manual action (a manual instrument was not set)."""

    code = "CALL-006"
