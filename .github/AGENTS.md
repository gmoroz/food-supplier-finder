# ci

GitHub Actions проекта. Единственный workflow `.github/workflows/check.yml` выполняет только `make install` и `make full-check`: он повторяет локальный прогон, а не дублирует проверки.

## Что где менять

- `mk/ci.mk` — цели `make ci-lint` (actionlint, zizmor и контракт workflow в контейнерах) и `make ci-test` (регрессии диагностики Docker и выбора uv).
- `.github/scripts/check_workflow_contract.sh` — гард контракта workflow: обязательные шаги `make install`/`make full-check`, CARGO_INCREMENTAL, запреты continue-on-error, pull_request_target и `if: false`.
- `.github/scripts/test_ci.sh` — регрессии поведения ci без запуска GitHub Actions.

## Правила

- Проверки проекта добавляй в make-цели кубиков (`mk/<кубик>.mk`), а не в workflow: workflow выполняет только `make install` и `make full-check`, и контракт это проверяет.
- `.github/workflows/` не править: правки после генерации сотрутся при copier update — изменения идут через шаблон.

## После правки

- `make ci-lint` требует Docker с доступным демоном: actionlint и zizmor запускаются в контейнерах. `make ci-test` Docker не поднимает.
