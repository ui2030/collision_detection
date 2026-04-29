"""Command-line interface for collision_detection."""

import typer
from loguru import logger

from collision_detection.config import settings

app = typer.Typer(help="collision_detection CLI")


@app.command()
def info() -> None:
    """Print runtime configuration."""
    logger.info(f"Project: {settings.project_name}")
    logger.info(f"Data path: {settings.data_path}")
    logger.info(f"Model path: {settings.model_path}")


@app.command()
def hello(name: str = "world") -> None:
    """Sanity-check entry point."""
    logger.info(f"Hello, {name}!")


if __name__ == "__main__":
    app()
