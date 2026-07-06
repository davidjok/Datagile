"""Excepciones del scraper."""

class ScraperError(Exception):
    """Base."""

class AuthError(ScraperError):
    """Fallo de login."""

class ReportError(ScraperError):
    """Fallo al obtener un reporte."""
