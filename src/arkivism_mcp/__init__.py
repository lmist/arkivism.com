"""Arkivism MCP server: search 4M+ public-domain images and videos."""

from importlib.metadata import PackageNotFoundError, version

from .server import main

__all__ = ["main", "package_version"]


def package_version() -> str:
    try:
        return version("arkivism-mcp")
    except PackageNotFoundError:
        return "0.1.0"
