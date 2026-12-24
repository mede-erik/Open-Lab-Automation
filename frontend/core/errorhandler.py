# Copyright (C) 2025-2026 Erik Medeossi
# This file is part of Open Lab Automation.
# Licensed under the GNU General Public License v3.0; see the LICENSE file.

"""
Centralized error handling module for Lab Automation.

This module provides a unified error handling system with standardized error codes
and consistent error reporting across the application.

Error Code Format: [RESOURCE-XXX]
- RESOURCE: 3-4 letter abbreviation identifying the resource/component (e.g., VISA, FILE, DB, NET, VALID)
- XXX: Three-digit progressive number uniquely identifying the error within that resource

Examples:
- [VISA-001]: VISA connection failed
- [FILE-002]: Configuration file not found
- [VALID-005]: Invalid email format
"""
import logging
import re
from enum import Enum
from PyQt6.QtWidgets import QMessageBox
from PyQt6.QtCore import QObject, pyqtSignal


def settings_language() -> str:
    """The language chosen in the settings (English if none)."""
    from PyQt6.QtCore import QSettings

    return QSettings('LabAutomation', 'App').value('language', 'en', type=str) or 'en'


def settings_translator():
    """The translations of the language chosen in the settings (English if none)."""
    from frontend.core.Translator import Translator

    return Translator(default_lang=settings_language())


def shown_text(text) -> str:
    """A message of the engine (or an exception) as the user reads it, in the language of the
    program. A window that has a translator uses that one."""
    from frontend.core.engine_texts import engine_text

    return engine_text(text, settings_language())


_translator = settings_translator  # the name used before


class ErrorCode(Enum):
    """Standardized error codes for the application"""
    
    # VISA related errors (VISA-XXX)
    VISA_CONNECTION_FAILED = "[VISA-001]"
    VISA_RESOURCE_NOT_FOUND = "[VISA-002]"
    VISA_COMMUNICATION_ERROR = "[VISA-003]"
    VISA_TIMEOUT_ERROR = "[VISA-004]"
    VISA_NOT_AVAILABLE = "[VISA-005]"
    
    # File related errors (FILE-XXX)
    FILE_NOT_FOUND = "[FILE-001]"
    FILE_ACCESS_DENIED = "[FILE-002]"
    FILE_CORRUPT = "[FILE-003]"
    FILE_INVALID_FORMAT = "[FILE-004]"
    FILE_ALREADY_EXISTS = "[FILE-005]"
    FILE_WRITE_FAILED = "[FILE-006]"
    
    # Validation related errors (VALID-XXX)
    VALID_INVALID_EMAIL = "[VALID-001]"
    VALID_INVALID_IP = "[VALID-002]"
    VALID_INVALID_PORT = "[VALID-003]"
    VALID_EMPTY_FIELD = "[VALID-004]"
    VALID_OUT_OF_RANGE = "[VALID-005]"
    VALID_INVALID_FORMAT = "[VALID-006]"
    
    
    # Network related errors (NET-XXX)
    NET_CONNECTION_TIMEOUT = "[NET-001]"
    NET_HOST_UNREACHABLE = "[NET-002]"
    NET_DNS_ERROR = "[NET-003]"
    
    # UI related errors (UI-XXX)
    UI_WIDGET_DELETED = "[UI-001]"
    UI_INVALID_STATE = "[UI-002]"
    UI_TIMER_ERROR = "[UI-003]"
    
    # Datalogger related errors (DL-XXX)
    DL_NO_SLOTS = "[DL-001]"
    DL_INVALID_MODULE = "[DL-002]"
    DL_INCOMPATIBLE_MODULE = "[DL-003]"
    DL_MODULE_NOT_FOUND = "[DL-004]"
    DL_SLOT_EMPTY = "[DL-005]"
    DL_MODULE_DISABLED = "[DL-006]"
    DL_INVALID_SLOT_NUMBER = "[DL-007]"
    DL_CONFIGURATION_ERROR = "[DL-008]"
    
    # Tool related errors (TOOL-XXX)
    TOOL_NO_INSTRUMENT_SELECTED = "[TOOL-001]"
    TOOL_INSTRUMENT_NOT_FOUND = "[TOOL-002]"
    TOOL_MISSING_COMMANDS = "[TOOL-003]"
    TOOL_PARAMETER_EXCEEDS_LIMIT = "[TOOL-004]"
    TOOL_COMMAND_FAILED = "[TOOL-005]"
    TOOL_PULSE_ALREADY_RUNNING = "[TOOL-006]"
    TOOL_MISSING_CAPABILITIES = "[TOOL-007]"
    TOOL_POWER_EXCEEDS_LIMIT = "[TOOL-008]"
    
    # Project related errors (PROJ-XXX)
    PROJ_NOT_FOUND = "[PROJ-001]"
    PROJ_CORRUPT = "[PROJ-002]"
    PROJ_INVALID_FORMAT = "[PROJ-003]"
    PROJ_SAVE_FAILED = "[PROJ-004]"
    PROJ_LOAD_FAILED = "[PROJ-005]"
    PROJ_INCOMPATIBLE_VERSION = "[PROJ-006]"
    PROJ_MISSING_FILES = "[PROJ-007]"
    PROJ_ALREADY_EXISTS = "[PROJ-008]"
    PROJ_NOT_OPEN = "[PROJ-009]"
    PROJ_INSTRUMENT_FILE = "[PROJ-010]"
    
    # Instrument configuration errors (INST-XXX)
    INST_NOT_SUPPORTED = "[INST-001]"
    INST_INVALID_CONFIG = "[INST-002]"
    INST_DUPLICATE = "[INST-003]"
    INST_INVALID_TYPE = "[INST-004]"
    INST_MISSING_PARAMETERS = "[INST-005]"
    INST_CONNECTION_REQUIRED = "[INST-006]"
    INST_NOT_INITIALIZED = "[INST-007]"
    INST_INCOMPATIBLE_FIRMWARE = "[INST-008]"
    INST_FILE_SAVE_FAILED = "[INST-009]"
    INST_RENAME_FAILED = "[INST-010]"
    INST_SCAN_FAILED = "[INST-011]"
    
    # Application configuration errors (CFG-XXX)
    CFG_FILE_MISSING = "[CFG-001]"
    CFG_INVALID_VALUE = "[CFG-002]"
    CFG_INCOMPATIBLE_SETTINGS = "[CFG-003]"
    CFG_PARSE_ERROR = "[CFG-004]"
    CFG_SAVE_FAILED = "[CFG-005]"
    CFG_LOAD_FAILED = "[CFG-006]"
    CFG_RESET_REQUIRED = "[CFG-007]"
    
    # Instrument library errors (LIB-XXX)
    LIB_NOT_FOUND = "[LIB-001]"
    LIB_CORRUPT = "[LIB-002]"
    LIB_MODEL_NOT_FOUND = "[LIB-003]"
    LIB_SERIES_NOT_FOUND = "[LIB-004]"
    LIB_INVALID_STRUCTURE = "[LIB-005]"
    LIB_MISSING_COMMANDS = "[LIB-006]"
    LIB_INCOMPATIBLE_VERSION = "[LIB-007]"
    LIB_UPDATE_FAILED = "[LIB-008]"
    
    # Instrument call errors (CALL-XXX): planner/executor, raised by ola.call_errors
    CALL_NOT_SUPPORTED = "[CALL-001]"
    CALL_VALUE_NOT_HANDLED = "[CALL-002]"
    CALL_INVALID_ARGUMENT = "[CALL-003]"
    CALL_STEP_FAILED = "[CALL-004]"
    CALL_RESPONSE_NOT_RECOGNISED = "[CALL-005]"
    CALL_MANUAL_ACTION_CANCELLED = "[CALL-006]"

    # SCPI command specific errors (SCPI-XXX)
    SCPI_COMMAND_NOT_SUPPORTED = "[SCPI-001]"
    SCPI_SYNTAX_ERROR = "[SCPI-002]"
    SCPI_INVALID_RESPONSE = "[SCPI-003]"
    SCPI_PARAMETER_ERROR = "[SCPI-004]"
    SCPI_EXECUTION_ERROR = "[SCPI-005]"
    SCPI_QUERY_INTERRUPTED = "[SCPI-006]"
    SCPI_DEVICE_ERROR = "[SCPI-007]"
    
    # Data acquisition errors (DATA-XXX)
    DATA_CORRUPT = "[DATA-001]"
    DATA_INVALID_FORMAT = "[DATA-002]"
    DATA_ACQUISITION_FAILED = "[DATA-003]"
    DATA_BUFFER_OVERFLOW = "[DATA-004]"
    DATA_SAVE_FAILED = "[DATA-005]"
    DATA_LOAD_FAILED = "[DATA-006]"
    DATA_OUT_OF_RANGE = "[DATA-007]"
    DATA_INCOMPLETE = "[DATA-008]"
    
    
    # Measurement errors (MEAS-XXX): files, runs and results of the Measurements tab
    MEAS_OPEN_FAILED = "[MEAS-001]"
    MEAS_SAVE_FAILED = "[MEAS-002]"
    MEAS_CANNOT_START = "[MEAS-003]"
    MEAS_EXPORT_FAILED = "[MEAS-004]"
    MEAS_WIRING_FAILED = "[MEAS-005]"
    MEAS_RUN_FAILED = "[MEAS-006]"
    MEAS_RUNS_UNREADABLE = "[MEAS-007]"
    MEAS_ROLES_FAILED = "[MEAS-008]"
    MEAS_CREATE_FAILED = "[MEAS-009]"
    MEAS_ADOPT_FAILED = "[MEAS-010]"
    MEAS_EFFICIENCY_IMPOSSIBLE = "[MEAS-011]"
    # Registries of cables, devices and DUTs, and their labels (AST-XXX)
    AST_OPERATION_FAILED = "[AST-001]"
    AST_LABEL_FAILED = "[AST-002]"
    AST_REGISTRY_UNREADABLE = "[AST-003]"
    # System errors (SYS-XXX)
    SYS_RESOURCE_UNAVAILABLE = "[SYS-001]"
    SYS_INSUFFICIENT_MEMORY = "[SYS-002]"
    SYS_THREAD_ERROR = "[SYS-003]"
    SYS_PERMISSION_DENIED = "[SYS-004]"
    SYS_DEPENDENCY_MISSING = "[SYS-005]"
    SYS_INITIALIZATION_FAILED = "[SYS-006]"
    SYS_UNEXPECTED_ERROR = "[SYS-007]"



def code_text(code) -> str:
    """``"PROJ-005"`` from ``ErrorCode.PROJ_LOAD_FAILED``, ``"[PROJ-005]"`` or ``"PROJ-005"``
    (empty for None)."""
    if code is None:
        return ""
    value = code.value if isinstance(code, ErrorCode) else str(code)
    return value.strip().strip("[]")


def exception_code(exception) -> str:
    """The code an exception carries (``error_code`` of the application's exceptions, ``code``
    of the engine's: CALL-xxx, TRN-xxx, GPIB-xxx), or an empty string."""
    if exception is None:
        return ""
    if isinstance(getattr(exception, "error_code", None), ErrorCode):
        return code_text(exception.error_code)
    code = getattr(exception, "code", None)
    return code_text(code) if isinstance(code, str) and code.strip("[]") else ""


def with_code(text: str, code) -> str:
    """The text of a message with its code on the last line, ``[PROJ-005]`` (once)."""
    code = code_text(code)
    if not code or f"[{code}]" in text:
        return text
    return f"{text}\n\n[{code}]"


def _code_in_text(text: str) -> str:
    """The first ``[XXX-nnn]`` code written in a text, or an empty string."""
    match = re.search(r"\[([A-Z]{2,5}-\d{3})\]", str(text))
    return match.group(1) if match else ""


def show_problem(parent, title, text, code=None, exception=None, level="warning"):
    """Show a problem to the user in a message box, with its code (see ERROR_CODES.md), and log
    it. ``code`` is an ``ErrorCode`` or ``"XXX-nnn"``; without one, the code of ``exception``,
    else SYS-007. Every warning and error box of the application goes through here, so every
    message has a code the user can look up. What the engine says in English is shown in the
    language of the program; the log keeps it as it is. ``level``: ``"warning"`` or
    ``"critical"``."""
    code = (code_text(code) or exception_code(exception) or _code_in_text(text)
            or code_text(ErrorCode.SYS_UNEXPECTED_ERROR))
    message = with_code(shown_text(text), code)
    logging.getLogger("frontend.errors").log(
        logging.ERROR if level == "critical" else logging.WARNING,
        "[%s] %s", code, str(text).replace("\n", " "),
        exc_info=exception if isinstance(exception, BaseException) else None,
    )
    box = QMessageBox.critical if level == "critical" else QMessageBox.warning
    return box(parent, title, message)

class ValidationError(Exception):
    """Custom exception for validation errors"""
    def __init__(self, error_code: ErrorCode, message: str = ""):
        self.error_code = error_code
        self.message = message
        super().__init__(f"{error_code.value}: {message}")


class VISAError(Exception):
    """Custom exception for VISA-related errors"""
    def __init__(self, error_code: ErrorCode, message: str = ""):
        self.error_code = error_code
        self.message = message
        super().__init__(f"{error_code.value}: {message}")


class FileError(Exception):
    """Custom exception for file-related errors"""
    def __init__(self, error_code: ErrorCode, message: str = ""):
        self.error_code = error_code
        self.message = message
        super().__init__(f"{error_code.value}: {message}")


class UIError(Exception):
    """Custom exception for UI-related errors"""
    def __init__(self, error_code: ErrorCode, message: str = ""):
        self.error_code = error_code
        self.message = message
        super().__init__(f"{error_code.value}: {message}")


class DataloggerError(Exception):
    """Custom exception for datalogger-related errors"""
    def __init__(self, error_code: ErrorCode, message: str = ""):
        self.error_code = error_code
        self.message = message
        super().__init__(f"{error_code.value}: {message}")


class ToolError(Exception):
    """Custom exception for tool-related errors"""
    def __init__(self, error_code: ErrorCode, message: str = ""):
        self.error_code = error_code
        self.message = message
        super().__init__(f"{error_code.value}: {message}")


class ProjectError(Exception):
    """Custom exception for project-related errors"""
    def __init__(self, error_code: ErrorCode, message: str = ""):
        self.error_code = error_code
        self.message = message
        super().__init__(f"{error_code.value}: {message}")


class InstrumentError(Exception):
    """Custom exception for instrument configuration errors"""
    def __init__(self, error_code: ErrorCode, message: str = ""):
        self.error_code = error_code
        self.message = message
        super().__init__(f"{error_code.value}: {message}")


class ConfigError(Exception):
    """Custom exception for configuration-related errors"""
    def __init__(self, error_code: ErrorCode, message: str = ""):
        self.error_code = error_code
        self.message = message
        super().__init__(f"{error_code.value}: {message}")


class LibraryError(Exception):
    """Custom exception for instrument library errors"""
    def __init__(self, error_code: ErrorCode, message: str = ""):
        self.error_code = error_code
        self.message = message
        super().__init__(f"{error_code.value}: {message}")


class SCPIError(Exception):
    """Custom exception for SCPI command errors"""
    def __init__(self, error_code: ErrorCode, message: str = ""):
        self.error_code = error_code
        self.message = message
        super().__init__(f"{error_code.value}: {message}")


class DataError(Exception):
    """Custom exception for data acquisition/processing errors"""
    def __init__(self, error_code: ErrorCode, message: str = ""):
        self.error_code = error_code
        self.message = message
        super().__init__(f"{error_code.value}: {message}")


class SystemError(Exception):
    """Custom exception for system-level errors"""
    def __init__(self, error_code: ErrorCode, message: str = ""):
        self.error_code = error_code
        self.message = message
        super().__init__(f"{error_code.value}: {message}")


class ErrorHandler(QObject):
    """
    Centralized error handler for the application.
    
    Provides methods to handle, log, and display errors consistently.
    """
    
    # Signal emitted when an error occurs
    error_occurred = pyqtSignal(str, str)  # (error_code, message)
    
    def __init__(self, logger=None):
        super().__init__()
        self.logger = logger or logging.getLogger(__name__)
    
    def handle_error(self, exception, user_message="An error occurred", show_dialog=True, code=None):
        """
        Handle an exception with consistent logging and user notification.
        Uses structured logging format: LEVEL-CODE-Message
        
        Args:
            exception: The exception that occurred
            user_message: User-friendly message to display
            show_dialog: Whether to show a dialog to the user
            code: the code (ErrorCode or "XXX-nnn") when the exception carries none; without
                it such an exception is SYS-007 (unexpected error)
        """
        error_code = ""
        technical_message = str(exception)
        
        # Extract error code if it's one of our custom exceptions
        if hasattr(exception, 'error_code'):
            error_code_enum = exception.error_code
            # Remove brackets from error code for structured format
            error_code = error_code_enum.value.strip('[]')
            if hasattr(exception, 'message') and exception.message:
                technical_message = exception.message
        elif isinstance(getattr(exception, 'code', None), str):
            # ola.* exceptions (CALL-XXX, TRN-XXX) carry the code as a plain string
            error_code = exception.code.strip('[]')
            if getattr(exception, 'message', None):
                technical_message = exception.message
        
        if not error_code:  # every message the user sees has a code (ERROR_CODES.md)
            error_code = code_text(code) or code_text(ErrorCode.SYS_UNEXPECTED_ERROR)

        # Log with structured format
        if error_code:
            log_message = f"[{error_code}] {technical_message}"
        else:
            log_message = technical_message
        self.logger.error(log_message, exc_info=True)
        
        # Emit signal
        self.error_occurred.emit(error_code, technical_message)
        
        # Show dialog if requested
        if show_dialog:
            self.show_error_dialog(error_code, user_message, technical_message)
    
    def show_error_dialog(self, error_code="", user_message="An error occurred", technical_message=""):
        """
        Show a standardized error dialog to the user.
        
        Args:
            error_code: Standardized error code
            user_message: User-friendly message
            technical_message: Technical details for support
        """
        try:
            t = settings_translator().t
            msg_box = QMessageBox()
            msg_box.setIcon(QMessageBox.Icon.Critical)
            msg_box.setWindowTitle(t("error"))

            # Construct the message
            full_message = user_message
            if error_code:
                full_message += f"\n\n{t('err_code')}: {error_code}"
            if technical_message:
                full_message += f"\n{t('err_details')}: {shown_text(technical_message)}"
            msg_box.setText(full_message)

            if error_code:
                msg_box.setInformativeText(t("err_contact_support"))

            msg_box.exec()
        except Exception as e:
            logging.getLogger('frontend.core.errorhandler').error(
                f"Error displaying dialog: {e} | Original: {error_code} {user_message} - {technical_message}"
            )
    
    def handle_visa_error(self, exception, context="VISA operation", show_dialog=True):
        """
        Handle VISA-specific errors with appropriate error codes.
        
        Args:
            exception: The VISA exception
            context: Context where the error occurred
            show_dialog: Whether to show an error dialog (default True)
        """
        if "VI_ERROR_RSRC_NFOUND" in str(exception):
            visa_error = VISAError(
                ErrorCode.VISA_RESOURCE_NOT_FOUND,
                f"{context}: Resource not found or not available"
            )
        elif "can't connect to server" in str(exception).lower():
            visa_error = VISAError(
                ErrorCode.VISA_CONNECTION_FAILED,
                f"{context}: Unable to connect to instrument server"
            )
        elif "timeout" in str(exception).lower():
            visa_error = VISAError(
                ErrorCode.VISA_TIMEOUT_ERROR,
                f"{context}: Communication timeout"
            )
        else:
            visa_error = VISAError(
                ErrorCode.VISA_COMMUNICATION_ERROR,
                f"{context}: {str(exception)}"
            )
        
        self.handle_error(
            visa_error, settings_translator().t("err_instrument_failed"), show_dialog=show_dialog)
    
    def handle_ui_error(self, exception, context="UI operation"):
        """
        Handle UI-specific errors, particularly widget lifecycle issues.
        
        Args:
            exception: The UI exception
            context: Context where the error occurred
        """
        if "wrapped C/C++ object" in str(exception) and "has been deleted" in str(exception):
            ui_error = UIError(
                ErrorCode.UI_WIDGET_DELETED,
                f"{context}: Widget was deleted while still being accessed"
            )
        else:
            ui_error = UIError(
                ErrorCode.UI_INVALID_STATE,
                f"{context}: {str(exception)}"
            )
        
        self.handle_error(ui_error, settings_translator().t("err_ui_failed"))


# Global error handler instance
_global_error_handler = None


def get_error_handler(logger=None):
    """
    Get the global error handler instance.
    
    Args:
        logger: Optional logger to use (only used on first call)
    
    Returns:
        ErrorHandler: The global error handler instance
    """
    global _global_error_handler
    if _global_error_handler is None:
        _global_error_handler = ErrorHandler(logger)
    return _global_error_handler


def handle_error(exception, user_message="An error occurred", show_dialog=True, code=None):
    """
    Convenience function to handle errors using the global error handler.
    
    Args:
        exception: The exception that occurred
        user_message: User-friendly message to display
        show_dialog: Whether to show a dialog to the user
    """
    handler = get_error_handler()
    handler.handle_error(exception, user_message, show_dialog, code)