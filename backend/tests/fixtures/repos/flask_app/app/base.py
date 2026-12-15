"""Shared service base class."""
import logging


class BaseService:
    """Gives every service a logger."""

    def __init__(self):
        self.logger = logging.getLogger(type(self).__name__)

    def log(self, message):
        self.logger.info(message)
