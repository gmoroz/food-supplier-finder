"""Load-aware таймауты pytest: бюджет без ожидания CPU (PSI some и throttled_usec)."""

from __future__ import annotations

import os
import re
import signal
import threading
import time
from collections.abc import Callable
from dataclasses import dataclass
from pathlib import Path

import pytest
from pytest_timeout import PYTEST_FAILURE_MESSAGE, Settings, is_debugging

CGROUP_ROOT = Path("/sys/fs/cgroup")
POLL_INTERVAL_SEC = 0.25
_SOME_TOTAL = re.compile(r"^some .*\btotal=(\d+)$", re.MULTILINE)
_THROTTLED_USEC = re.compile(r"^throttled_usec\s+(\d+)$", re.MULTILINE)
_USAGE_USEC = re.compile(r"^usage_usec\s+(\d+)$", re.MULTILINE)

_tracked_cgroup_directories: set[Path] = set()
_tracked_cgroup_processes: set[int] = set()


@dataclass(frozen=True, slots=True)
class _CounterValues:
    pressure_usec: int
    throttled_usec: int
    usage_usec: int


@dataclass(frozen=True, slots=True)
class LoadCounters:
    """Снимок wall-времени и счётчиков ожидания CPU."""

    wall_ns: int
    pressure_usec: int
    throttled_usec: int
    own_pressure_usec: int
    own_throttled_usec: int
    own_usage_usec: int
    foreign_groups: dict[str, _CounterValues]


def read_cgroup_directory(pid: int | None = None) -> Path:
    """Возвращает каталог cgroup v2 процесса.

    Параметры:
        pid: PID процесса; по умолчанию текущий.
    Возврат:
        Абсолютный путь каталога cgroup.
    """
    target_pid = os.getpid() if pid is None else pid
    return _parse_cgroup_directory(
        _read_required_file(Path(f"/proc/{target_pid}/cgroup"), "cgroup v2"),
        str(target_pid),
    )


def track_cgroup_directory(directory: Path) -> Callable[[], None]:
    """Добавляет чужой каталог cgroup в учёт дедлайна.

    Параметры:
        directory: Каталог cgroup v2.
    Возврат:
        Функция снятия с учёта.
    """
    _tracked_cgroup_directories.add(directory)

    def untrack() -> None:
        _tracked_cgroup_directories.discard(directory)

    return untrack


def track_cgroup_process(pid: int) -> Callable[[], None]:
    """Добавляет cgroup процесса в учёт дедлайна.

    Параметры:
        pid: PID чужого процесса.
    Возврат:
        Функция снятия с учёта.
    """
    read_cgroup_directory(pid)
    _tracked_cgroup_processes.add(pid)

    def untrack() -> None:
        _tracked_cgroup_processes.discard(pid)

    return untrack


def read_load_counters() -> LoadCounters:
    """Читает wall и сумму ожидания CPU своей и учтённых чужих cgroup.

    Возврат:
        Снимок счётчиков.
    """
    # Путь текущего процесса перечитывается: collect scope может перенести его в другую cgroup.
    current_directory = read_cgroup_directory()
    current = _sum_counter_groups(
        _read_counter_groups([current_directory], allow_unthrottled=False)
    )
    foreign_directories = [
        directory
        for directory in _foreign_cgroup_directories()
        if directory != current_directory
    ]
    foreign_groups = _read_counter_groups(foreign_directories, allow_unthrottled=True)
    foreign = _sum_counter_groups(foreign_groups)
    return LoadCounters(
        wall_ns=time.perf_counter_ns(),
        pressure_usec=current.pressure_usec + foreign.pressure_usec,
        throttled_usec=current.throttled_usec + foreign.throttled_usec,
        own_pressure_usec=current.pressure_usec,
        own_throttled_usec=current.throttled_usec,
        own_usage_usec=current.usage_usec,
        foreign_groups=foreign_groups,
    )


def elapsed_milliseconds(start: LoadCounters, end: LoadCounters) -> float:
    """Считает живые миллисекунды между снимками: wall минус ожидание CPU.

    Параметры:
        start: Снимок на старте бюджета.
        end: Снимок на проверке.
    Возврат:
        Неотрицательное живое время в миллисекундах.
    """
    wall_elapsed_usec = (end.wall_ns - start.wall_ns) // 1000
    cpu_wait_usec = _group_cpu_wait_usec(
        wall_elapsed_usec,
        end.own_pressure_usec - start.own_pressure_usec,
        end.own_throttled_usec - start.own_throttled_usec,
        end.own_usage_usec - start.own_usage_usec,
    )
    # Сумма usage параллельных чужих cgroup может превысить wall: общий idle обнуляет
    # throttle. Ожидание — по каждой cgroup своим usage и throttled.
    for directory, end_group in end.foreign_groups.items():
        start_group = start.foreign_groups.get(directory)
        if start_group is None:
            continue
        cpu_wait_usec += _group_cpu_wait_usec(
            wall_elapsed_usec,
            end_group.pressure_usec - start_group.pressure_usec,
            end_group.throttled_usec - start_group.throttled_usec,
            end_group.usage_usec - start_group.usage_usec,
        )
    live_usec = wall_elapsed_usec - cpu_wait_usec if wall_elapsed_usec > cpu_wait_usec else 0
    return live_usec / 1000.0


def _group_cpu_wait_usec(wall_usec: int, some_usec: int, throttled_usec: int, usage_usec: int) -> int:
    """Ожидание CPU одной группы cgroup за интервал wall.

    Формула контракта load-aware-cpu-wait.json; на его векторах шаблон сверяет эту реализацию
    с load-aware-clock.sh и load-aware-timeouts.js.

    Параметры:
        wall_usec: Прошедшее wall-время, микросекунды.
        some_usec: Дельта PSI some total.
        throttled_usec: Дельта throttled_usec.
        usage_usec: Дельта usage_usec.
    Возврат:
        Микросекунды ожидания этой группы.
    """
    some = some_usec if some_usec > 0 else 0
    throttled = throttled_usec if throttled_usec > 0 else 0
    usage = usage_usec if usage_usec > 0 else 0
    idle_usec = wall_usec - usage if wall_usec > usage else 0
    throttle_wait_usec = throttled if throttled < idle_usec else idle_usec
    return some if some > throttle_wait_usec else throttle_wait_usec


@pytest.hookimpl(tryfirst=True)
def pytest_timeout_set_timer(item: pytest.Item, settings: Settings) -> bool:
    """Ставит ITIMER_REAL-опрос живого бюджета вместо wall-таймера pytest-timeout.

    Параметры:
        item: Узел теста.
        settings: Настройки таймаута pytest-timeout.
    Возврат:
        True, чтобы заменить встроенный таймер.
    """
    if not hasattr(signal, "SIGALRM") or not hasattr(signal, "setitimer"):
        raise RuntimeError("Тесты требуют SIGALRM и setitimer для load-aware таймаута pytest.")
    if threading.current_thread() is not threading.main_thread():
        raise RuntimeError("Load-aware pytest timeout требует главный поток (SIGALRM).")

    timeout_sec = float(settings.timeout)
    start = read_load_counters()
    timeout_ms = timeout_sec * 1000.0

    def cancel() -> None:
        signal.setitimer(signal.ITIMER_REAL, 0)
        signal.signal(signal.SIGALRM, signal.SIG_DFL)

    def handler(signum: int, frame: object) -> None:
        __tracebackhide__ = True
        del signum, frame
        if not settings.disable_debugger_detection and is_debugging():
            signal.setitimer(signal.ITIMER_REAL, POLL_INTERVAL_SEC)
            return
        elapsed_ms = elapsed_milliseconds(start, read_load_counters())
        if elapsed_ms >= timeout_ms:
            cancel()
            pytest.fail(PYTEST_FAILURE_MESSAGE % timeout_sec)
        # Живое время не обгоняет wall: раньше остатка бюджета срок не наступит, поэтому без
        # нагрузки сигнал приходит один раз, как у signal-метода pytest-timeout.
        remaining_sec = max((timeout_ms - elapsed_ms) / 1000.0, 0.001)
        signal.setitimer(signal.ITIMER_REAL, remaining_sec)

    item.cancel_timeout = cancel  # type: ignore[attr-defined]
    signal.signal(signal.SIGALRM, handler)
    signal.setitimer(signal.ITIMER_REAL, timeout_sec)
    return True


@pytest.hookimpl(tryfirst=True)
def pytest_timeout_cancel_timer(item: pytest.Item) -> bool:
    """Снимает load-aware таймер теста.

    Параметры:
        item: Узел теста, для которого ставили таймер.
    Возврат:
        True, чтобы заменить встроенную отмену.
    """
    cancel = getattr(item, "cancel_timeout", None)
    if cancel is not None:
        cancel()
    return True


def _foreign_cgroup_directories() -> list[Path]:
    directories: set[Path] = set()
    for directory in list(_tracked_cgroup_directories):
        if directory.exists():
            directories.add(directory)
        else:
            _tracked_cgroup_directories.discard(directory)
    for pid in list(_tracked_cgroup_processes):
        proc_dir = Path(f"/proc/{pid}")
        if proc_dir.exists():
            directory = read_cgroup_directory(pid)
            if directory.exists():
                directories.add(directory)
            else:
                _tracked_cgroup_processes.discard(pid)
        else:
            _tracked_cgroup_processes.discard(pid)
    return list(directories)


def _sum_counter_groups(groups: dict[str, _CounterValues]) -> _CounterValues:
    pressure_usec = 0
    throttled_usec = 0
    usage_usec = 0
    for group in groups.values():
        pressure_usec += group.pressure_usec
        throttled_usec += group.throttled_usec
        usage_usec += group.usage_usec
    return _CounterValues(
        pressure_usec=pressure_usec,
        throttled_usec=throttled_usec,
        usage_usec=usage_usec,
    )


def _read_counter_groups(
    cgroup_directories: list[Path],
    *,
    allow_unthrottled: bool,
) -> dict[str, _CounterValues]:
    groups: dict[str, _CounterValues] = {}
    for directory in set(cgroup_directories):
        try:
            pressure_file = _read_required_file(directory / "cpu.pressure", "PSI cpu.pressure")
            cpu_stat = _read_required_file(directory / "cpu.stat", "cpu.stat")
        except RuntimeError as error:
            # Чужой каталог мог исчезнуть между exists и чтением (ENODEV после SIGKILL юнита).
            if allow_unthrottled and _vanished_cgroup_error(error):
                _tracked_cgroup_directories.discard(directory)
                continue
            raise
        pressure_usec = _read_counter(pressure_file, _SOME_TOTAL, "some total")
        usage_usec = _read_counter(cpu_stat, _USAGE_USEC, "usage_usec")
        throttled_match = _THROTTLED_USEC.search(cpu_stat)
        if throttled_match is not None:
            throttled_usec = int(throttled_match.group(1))
        elif allow_unthrottled:
            # Чужую cgroup без CPU-контроллера не считаем throttled: своей квоты у неё нет.
            throttled_usec = 0
        else:
            throttled_usec = _read_ancestor_throttled_usec(directory)
        groups[str(directory)] = _CounterValues(
            pressure_usec=pressure_usec,
            throttled_usec=throttled_usec,
            usage_usec=usage_usec,
        )
    return groups


def _read_ancestor_throttled_usec(directory: Path) -> int:
    """Читает throttled_usec ближайшего предка с CPU-контроллером.

    Процесс в cgroup без CPU-контроллера считается в cfs_rq такого предка: квота предка
    throttle-ит и его. Общая cgroup предка учитывает и соседей, оценка ожидания верхняя,
    потолок wall - usage в формуле её ограничивает.

    Параметры: directory - cgroup процесса без счётчика throttled_usec.
    Возврат: throttled_usec предка. Предка со счётчиком нет - RuntimeError: квоты нет нигде,
    и тесты не могут мерить ожидание CPU.
    """
    for ancestor in directory.parents:
        if ancestor == CGROUP_ROOT:
            break
        throttled_match = _THROTTLED_USEC.search(
            _read_required_file(ancestor / "cpu.stat", "cpu.stat")
        )
        if throttled_match is not None:
            return int(throttled_match.group(1))
    raise RuntimeError("Тесты требуют счётчик throttled_usec в cgroup v2.")


def _vanished_cgroup_error(error: BaseException) -> bool:
    current: BaseException | None = error
    while current is not None:
        if isinstance(current, FileNotFoundError):
            return True
        if isinstance(current, OSError) and current.errno in {2, 19}:
            return True
        cause = current.__cause__
        current = cause if isinstance(cause, BaseException) else None
    return False


def _parse_cgroup_directory(contents: str, pid: str) -> Path:
    cgroup_path: str | None = None
    for line in contents.splitlines():
        columns = line.split(":", 2)
        if len(columns) == 3 and columns[0] == "0" and columns[1] == "" and columns[2].startswith("/"):
            cgroup_path = columns[2]
            break
    if cgroup_path is None:
        raise RuntimeError(f"Тесты требуют cgroup v2: в /proc/{pid}/cgroup нет строки 0::/путь.")
    return CGROUP_ROOT / cgroup_path.lstrip("/")


def _read_required_file(file_path: Path, source: str) -> str:
    try:
        return file_path.read_text(encoding="utf-8")
    except OSError as error:
        detail = f" {error}"
        raise RuntimeError(
            f"Тесты требуют {source} в cgroup v2 ({file_path}). Проверь монтирование /sys/fs/cgroup.{detail}"
        ) from error


def _read_counter(contents: str, pattern: re.Pattern[str], counter_name: str) -> int:
    match = pattern.search(contents)
    if match is None:
        raise RuntimeError(f"Тесты требуют счётчик {counter_name} в cgroup v2.")
    return int(match.group(1))
