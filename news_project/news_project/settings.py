"""Legacy compatibility settings.

This module delegates to the active project configuration in `config.settings`
to avoid duplicate and divergent settings files.
"""

from config.settings import *  # noqa: F401,F403
