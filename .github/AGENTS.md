# ci

GitHub Actions проекта. Workflow `.github/workflows/check.yml` выполняет `make install` и `make full-check`: он повторяет локальный прогон, а не дублирует проверки.

## Что где менять

- `mk/ci.mk` — цели `make ci-lint` (actionlint, zizmor и контракт workflow в контейнерах) и `make ci-test` (регрессии диагностики Docker, выбора uv и правил этой инструкции).
- `.github/scripts/check_workflow_contract.sh` — гард контракта workflow: в `.github/workflows/check.yml` обязательные шаги `make install`/`make full-check`, во всех workflow — запреты continue-on-error, pull_request_target и `if: false`.
- `.github/scripts/test_ci.sh` — регрессии поведения ci без запуска GitHub Actions.

## Правила

- Проверки добавляй в make-цели (`mk/*.mk`), чтобы workflow и локальный прогон выполняли одинаковые проверки. Контракт workflow проверяет наличие `make install` и `make full-check`.
- Другие workflow размещай в `.github/workflows/`; `make ci-lint` проверяет их actionlint, zizmor и гардом контракта.

## После правки

- `make ci-lint` требует Docker с доступным демоном: actionlint и zizmor запускаются в контейнерах. `make ci-test` Docker не поднимает.
