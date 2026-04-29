# Architecture

## Overview
High-level diagram of collision_detection (replace with your actual design).

```
┌──────────┐     ┌──────────┐     ┌──────────┐
│  Input   │ ──▶ │ Pipeline │ ──▶ │  Output  │
└──────────┘     └──────────┘     └──────────┘
```

## Modules
- `src/collision_detection/config.py` — pydantic-settings configuration
- `src/collision_detection/cli.py` — typer entry points

## Data flow
- `data/raw/` — read-only original inputs
- `data/processed/` — derived from raw via scripts in `src/`
- `data/external/` — third-party sources

## Decisions
See `docs/adr/` for Architecture Decision Records.
