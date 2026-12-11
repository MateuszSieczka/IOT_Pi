"""Gizmo Windows PC daemon."""

from pc_daemon.version import APP_NAME, get_app_version

__version__ = get_app_version()

__all__ = ["APP_NAME", "__version__", "get_app_version"]
