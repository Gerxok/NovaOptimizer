# Contributing

Thanks for helping with NovaOptimizer.

## Reporting a bug

Open an issue and include your Windows version, the app version (shown at the bottom of the sidebar), what you did, what you expected and what happened. If a tweak failed, copy the error text from the dialog. The action log is in `C:\ProgramData\NovaOptimizer\actions.log`.

## Suggesting a tweak

Describe what it changes (registry key, service or setting), what the effect is, how to undo it, and which Windows versions it applies to.

## Pull requests

1. Fork the repository and create a branch from `main`.
2. Keep changes small and focused. One topic per pull request.
3. Format Python with `black -l 120`. Keep comments to a minimum.
4. New tweaks need a working revert and must be checkable with `check()`.
5. Describe what changed and how you tested it. Add an entry to `CHANGELOG.md` for user-visible changes.

Run from source with `py main.py` (Windows, administrator rights).
