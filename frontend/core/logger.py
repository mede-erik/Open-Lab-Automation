# Copyright (C) 2025-2026 Erik Medeossi
# This file is part of Open Lab Automation.
# Licensed under the GNU General Public License v3.0; see the LICENSE file.

import logging
import os
from datetime import datetime
from typing import Optional, Tuple


def split_code(message: str) -> Tuple[str, str]:
    """``"[VISA-001] Connection failed"`` -> ``("VISA-001", "Connection failed")``; a message
    without a leading ``[CODE]`` gives ``("", message)``. A ``:`` or ``-`` after the code is
    dropped. The one place where the code of a record is found (log file, console, log panel)."""
    code = ""
    if message.startswith("[") and "]" in message:
        end = message.index("]")
        code, message = message[1:end], message[end + 1:].strip()
        if message[:1] in (":", "-"):
            message = message[1:].strip()
    return code, message


def structured_text(record: logging.LogRecord) -> str:
    """``LEVEL-CODE-message`` of a record (``LEVEL--message`` without a code)."""
    code, message = split_code(record.getMessage())
    return f"{record.levelname}-{code}-{message}"


class StructuredFormatter(logging.Formatter):
    """``[HH:MM:SS] LEVEL-CODE-message``: the lines of the console and of the log file."""

    def format(self, record):
        return f"[{self.formatTime(record, self.datefmt)}] {structured_text(record)}"


class Logger:
    """
    Class to handle application logging with structured format.
    
    Log Format: <Level>-<ErrorCode>-<Message>
    - Level: DEBUG, INFO, WARNING, ERROR, CRITICAL
    - ErrorCode: Optional error code for errors (e.g., VISA-001, FILE-002)
    - Message: The log message
    
    Examples:
        INFO--Application started
        ERROR-VISA-001-Connection failed to device
        WARNING--Configuration file not found
    """
    _instance = None
    
    def __new__(cls):
        if cls._instance is None:
            cls._instance = super(Logger, cls).__new__(cls)
            cls._instance._initialized = False
        return cls._instance
    
    def __init__(self):
        if self._initialized:
            return
            
        self._initialized = True
        self.logger = logging.getLogger('LabAutomation')
        self.logger.setLevel(logging.DEBUG)
        self.current_log_file = None
        self.project_dir = None
        
        formatter = StructuredFormatter(datefmt='%H:%M:%S')
        
        # Console handler
        console_handler = logging.StreamHandler()
        console_handler.setLevel(logging.INFO)
        console_handler.setFormatter(formatter)
        self.logger.addHandler(console_handler)
        
        self.file_handler = None
    
    def set_project_directory(self, project_dir: str):
        """
        Set the project directory and create/update the log file.
        
        Args:
            project_dir: The project directory path
        """
        self.project_dir = project_dir
        
        # Remove old file handler if present
        if self.file_handler:
            self.logger.removeHandler(self.file_handler)
            self.file_handler = None
            
        if project_dir:
            # Create logs folder if it doesn't exist
            logs_dir = os.path.join(project_dir, 'logs')
            os.makedirs(logs_dir, exist_ok=True)
            
            # File name with timestamp
            timestamp = datetime.now().strftime('%Y%m%d')
            log_file = os.path.join(logs_dir, f'lab_automation_{timestamp}.log')
            
            # Create file handler with structured formatter
            self.file_handler = logging.FileHandler(log_file, encoding='utf-8')
            self.file_handler.setLevel(logging.DEBUG)
            
            formatter = StructuredFormatter(datefmt='%H:%M:%S')
            self.file_handler.setFormatter(formatter)
            self.logger.addHandler(self.file_handler)
            self.current_log_file = log_file
            
            self.info(f"Log file created: {log_file}")

    def debug(self, message: str, error_code: str = "", **kwargs):
        """
        Log a debug message.
        
        Args:
            message: The log message
            error_code: Optional error code (e.g., 'VISA-001')
        """
        if error_code:
            message = f"[{error_code}] {message}"
        self.logger.debug(message, **kwargs)
        
    def info(self, message: str, error_code: str = "", **kwargs):
        """
        Log an informational message.
        
        Args:
            message: The log message
            error_code: Optional error code
        """
        if error_code:
            message = f"[{error_code}] {message}"
        self.logger.info(message, **kwargs)
        
    def warning(self, message: str, error_code: str = "", **kwargs):
        """
        Log a warning message.
        
        Args:
            message: The log message
            error_code: Optional error code
        """
        if error_code:
            message = f"[{error_code}] {message}"
        self.logger.warning(message, **kwargs)
        
    def error(self, message: str, error_code: str = "", **kwargs):
        """
        Log an error message.
        
        Args:
            message: The log message
            error_code: Optional error code (e.g., 'VISA-001')
        """
        if error_code:
            message = f"[{error_code}] {message}"
        self.logger.error(message, **kwargs)
        
    def critical(self, message: str, error_code: str = "", **kwargs):
        """
        Log a critical error message.
        
        Args:
            message: The log message
            error_code: Optional error code
        """
        if error_code:
            message = f"[{error_code}] {message}"
        self.logger.critical(message, **kwargs)
        
    def get_current_log_file(self) -> Optional[str]:
        """Returns the current log file path"""
        return self.current_log_file
