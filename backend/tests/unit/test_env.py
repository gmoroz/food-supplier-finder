"""Проверка аллокатора портов."""

import asyncio
import socket
import sys
from pathlib import Path

import pytest
from scripts.env import PORT_MAX, PORT_MIN, allocate_ports


def bindable_port(excluded: set[int]) -> int:
    """Вернуть свободный порт диапазона, которого нет в excluded."""
    for port in range(PORT_MIN, PORT_MAX + 1):
        if port in excluded:
            continue
        with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as connection:
            try:
                connection.bind(("127.0.0.1", port))
            except OSError:
                continue
            return port
    raise RuntimeError("нет свободного порта для теста")


def test_allocate_ports_with_existing_env_returns_requested_distinct_ports(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Аллокатор не выдаёт порт из чужого .env, даже если генератор предлагает его первым."""
    reserved_port = bindable_port(set())
    first_free = bindable_port({reserved_port})
    second_free = bindable_port({reserved_port, first_free})
    other_directory = tmp_path / "other"
    other_directory.mkdir()
    (other_directory / ".env").write_text(
        f"PORT={reserved_port}\nDATABASE_URL=postgres://app:app@127.0.0.1:{reserved_port}/app\n",
        encoding="utf-8",
    )
    proposed = iter((reserved_port, first_free, second_free))

    def randint(_self: object, _start: int, _stop: int) -> int:
        return next(proposed)

    monkeypatch.setattr("scripts.env.SystemRandom.randint", randint)

    ports = allocate_ports(tmp_path, 2)

    assert ports == [first_free, second_free]
    assert all(PORT_MIN <= port <= PORT_MAX for port in ports)


async def test_init_env_appends_missing_keys_without_changing_existing_values(tmp_path: Path) -> None:
    root = Path(__file__).resolve().parents[2]
    original = "DEBUG=false\nPORT=21001\nPOSTGRES_PORT=21002\nDB_URL=postgresql://existing/db\nSECRET_KEY=keep\n"
    env_file = tmp_path / ".env"
    env_file.write_text(original, encoding="utf-8")
    (tmp_path / ".env.example").write_text((root.parent / ".env.example").read_text(encoding="utf-8"), encoding="utf-8")

    process = await asyncio.create_subprocess_exec(
        sys.executable,
        str(root / "scripts/init_env.py"),
        "--project-root",
        str(tmp_path),
        "--directory",
        str(tmp_path),
        stdout=asyncio.subprocess.PIPE,
        stderr=asyncio.subprocess.PIPE,
    )
    stdout, stderr = await process.communicate()

    assert process.returncode == 0, (stdout + stderr).decode()
    updated = env_file.read_text(encoding="utf-8")
    assert updated.startswith(original)
    values = dict(line.split("=", 1) for line in updated.splitlines() if line and not line.startswith("#"))
    test_port = int(values["POSTGRES_TEST_PORT"])
    assert PORT_MIN <= test_port <= PORT_MAX
    assert test_port not in {21001, 21002}
    assert values["TEST_DB_URL"] == f"postgresql://app:localdev@127.0.0.1:{test_port}/app_test"


@pytest.mark.parametrize("parallel", [False, True])
async def test_init_targets_preserve_values_and_fill_template(tmp_path: Path, parallel: bool) -> None:
    project_root = Path(__file__).resolve().parents[3]
    template = (project_root / ".env.example").read_text(encoding="utf-8")
    (tmp_path / ".env.example").write_text(template, encoding="utf-8")
    env_file = tmp_path / ".env"
    env_file.write_text("LLM_API_KEY=preserved\n", encoding="utf-8")
    targets = ["python-api-init-env", "react-spa-init-env", "deploy-init-env"]
    commands = [["make", "-j3", *targets]] if parallel else [["make", target] for target in targets]

    for command in commands:
        process = await asyncio.create_subprocess_exec(
            *command,
            f"ENV_ROOT={tmp_path}",
            cwd=project_root,
            stdout=asyncio.subprocess.PIPE,
            stderr=asyncio.subprocess.PIPE,
        )
        stdout, stderr = await process.communicate()
        assert process.returncode == 0, (stdout + stderr).decode()

    assignments = [line.split("=", 1) for line in env_file.read_text(encoding="utf-8").splitlines() if "=" in line]
    values = dict(assignments)
    expected = {line.split("=", 1)[0] for line in template.splitlines() if line and not line.startswith("#")}
    assert expected <= values.keys()
    assert len(assignments) == len(values)
    assert values["LLM_API_KEY"] == "preserved"
    assert values["DEPLOY_DB_URL"] == (
        f"postgresql://{values['POSTGRES_USER']}:{values['POSTGRES_PASSWORD']}@postgres:5432/{values['POSTGRES_DB']}"
    )
    assert values["DB_URL"] != values["DEPLOY_DB_URL"]
    for key in ("PORT", "SPA_PORT", "POSTGRES_PORT", "POSTGRES_TEST_PORT", "APP_HOST_PORT", "POSTGRES_HOST_PORT"):
        assert PORT_MIN <= int(values[key]) <= PORT_MAX
    previous = env_file.read_text(encoding="utf-8")
    process = await asyncio.create_subprocess_exec(
        "make",
        "-j3",
        *targets,
        f"ENV_ROOT={tmp_path}",
        cwd=project_root,
        stdout=asyncio.subprocess.PIPE,
        stderr=asyncio.subprocess.PIPE,
    )
    stdout, stderr = await process.communicate()
    assert process.returncode == 0, (stdout + stderr).decode()
    assert env_file.read_text(encoding="utf-8") == previous
