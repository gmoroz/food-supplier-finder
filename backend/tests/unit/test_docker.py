"""Регрессия HEALTHCHECK и entrypoint по пустому PORT."""

from pathlib import Path


def test_healthcheck_empty_port_matches_entrypoint() -> None:
    """Пустой PORT в HEALTHCHECK трактуется так же, как ${PORT:-8000} в entrypoint.sh."""
    root = Path(__file__).resolve().parents[2]
    dockerfile = (root / "Dockerfile").read_text(encoding="utf-8")
    entrypoint = (root / "entrypoint.sh").read_text(encoding="utf-8")

    assert "${PORT:-8000}" in entrypoint
    assert '(os.environ.get(\\"PORT\\") or \\"8000\\")' in dockerfile
    assert 'os.environ.get(\\"PORT\\", \\"8000\\")' not in dockerfile
