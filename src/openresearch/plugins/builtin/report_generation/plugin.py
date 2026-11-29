"""Built-in report-generation plugin router factory."""

from fastapi import APIRouter

from .config import ReportGenerationPluginConfig
from .routes import router

PLUGIN_ID = "openresearch.report_generation"
PLUGIN_CONFIG_SCHEMA = ReportGenerationPluginConfig
CAPABILITIES = ("report.generate", "report.artifacts.read")


def create_router() -> APIRouter:
    """Return report generation routes for core registration."""
    return router
