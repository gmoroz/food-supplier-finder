# ci

GitHub Actions проекта. Workflow кубика `.github/workflows/check.yml` выполняет только `make install` и `make full-check`: он повторяет локальный прогон, а не дублирует проверки.

## Что где менять

- `mk/ci.mk` — цели `make ci-lint` (actionlint, zizmor и контракт workflow в контейнерах) и `make ci-test` (регрессии диагностики Docker, выбора uv и правил этой инструкции).
- `.github/scripts/check_workflow_contract.sh` — гард контракта workflow: в `.github/workflows/check.yml` обязательные шаги `make install`/`make full-check` и CARGO_INCREMENTAL, во всех workflow — запреты continue-on-error, pull_request_target и `if: false`.
- `.github/scripts/test_ci.sh` — регрессии поведения ci без запуска GitHub Actions.

## Правила

- Проверки проекта добавляй в make-цели кубиков (`mk/<кубик>.mk`), а не в workflow: `.github/workflows/check.yml` выполняет только `make install` и `make full-check`, и контракт это проверяет.
- `.github/workflows/check.yml` не править: его ведёт шаблон, иначе локальная правка столкнётся с шаблонной при copier update.
- Свой workflow проект кладёт рядом новым файлом в `.github/workflows/` (например, выкладку после зелёного check): copier update файлы вне шаблона не трогает, а `make ci-lint` проверяет его actionlint, zizmor и гардом контракта.

## После правки

- `make ci-lint` требует Docker с доступным демоном: actionlint и zizmor запускаются в контейнерах. `make ci-test` Docker не поднимает.
