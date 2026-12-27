"""App controllers for Gmail, WhatsApp, Instagram, and other social/web apps."""

from .gmail import GmailController
from .social import SocialAppController

__all__ = ["GmailController", "SocialAppController"]
