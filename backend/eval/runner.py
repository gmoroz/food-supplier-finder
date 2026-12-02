import argparse
import asyncio
import json
import logging
from collections import defaultdict
from datetime import datetime
from pathlib import Path

import httpx

from app.config import settings
from app.const.extraction import FACT_FIELDS
from app.schemas.collection import SiteContent, SupplierFacts
from app.services.collection.errors import SiteFailedError
from app.services.collection.extraction import LlmFactExtractor
from app.services.llm import LlmClient
from eval.labels import Labels, SiteLabel
from eval.metrics import Report, score

ROOT = Path(__file__).parent
LOGGER = logging.getLogger(__name__)


def load_labels(path: Path) -> Labels:
    """Загрузить разметку по пути; отсутствие файла завершает запуск с подсказкой."""
    if not path.is_file():
        raise SystemExit(f"Нет {path}: сначала создайте labels.json с разметкой корпуса")
    return Labels.model_validate_json(path.read_text())


def prediction(site: SiteContent, facts: SupplierFacts) -> SiteLabel:
    """Перевести результат извлечения в формат разметки: номера фрагментов по тексту доказательства.

    Fact хранит тексты подтверждающих фрагментов через перевод строки; фрагменты с одинаковым текстом
    подтверждают одно и то же, поэтому факт получает номера всех таких фрагментов.
    """
    numbers_by_text: dict[str, set[int]] = defaultdict(set)
    for fragment in site.fragments:
        numbers_by_text[fragment.text].add(fragment.id)
    values: dict[str, object] = {
        "category_match": facts.category_match,
        "region_match": facts.region_match,
        "supplier_type": facts.supplier_type,
    }
    for field in FACT_FIELDS:
        fact = getattr(facts, field)
        values[field] = (
            None
            if fact is None
            else {
                "value": fact.value,
                "fragments": sorted(set().union(*(numbers_by_text[line] for line in fact.evidence_text.split("\n")))),
            }
        )
    return SiteLabel.model_validate(values)


async def extract_site(site: SiteContent, category: str, region: str, output: Path) -> SiteLabel:
    """Вызвать продуктовый экстрактор и сохранить тела ответов API."""
    responses: list[str] = []

    async def record(response: httpx.Response) -> None:
        await response.aread()
        responses.append(response.text)

    try:
        async with httpx.AsyncClient(event_hooks={"response": [record]}) as client:
            llm = LlmClient(client, settings.llm_base_url, settings.llm_api_key, settings.llm_model)
            extractor = LlmFactExtractor(llm)
            return prediction(site, await extractor.extract(site, category, region))
    finally:
        output.write_text(json.dumps(responses, ensure_ascii=False, indent=2) + "\n")


def interval(estimate: tuple[float, float, float] | None) -> str:
    """Записать долю с 95% интервалом Уилсона: `0.82 [0.75; 0.87]`, без данных — прочерк."""
    if estimate is None:
        return "-"
    value, low, high = estimate
    return f"{value:.2f} [{low:.2f}; {high:.2f}]"


def display(report: Report, repeat: int, failures: list[str]) -> None:
    """Напечатать метрики повтора и перечень отказов."""
    LOGGER.info("Повтор %d; отказов: %d", repeat, len(failures))
    for failure in failures:
        LOGGER.info("Отказ: %s", failure)
    LOGGER.info("| Вердикт | Точность |\n|---|---:|")
    for field, accuracy in report.accuracy.items():
        LOGGER.info("| %s | %s |", field, "-" if accuracy is None else f"{accuracy:.2f}")
    LOGGER.info("Дословность значений: %s", "-" if report.verbatim is None else f"{report.verbatim:.2f}")
    LOGGER.info("| Факт | TP / FP / FN | Precision (95%% CI) | Recall (95%% CI) |\n|---|---|---|---|")
    for field, counts in [*report.fields.items(), ("total", report.total)]:
        LOGGER.info(
            "| %s | %d / %d / %d | %s | %s |",
            field,
            counts.tp,
            counts.fp,
            counts.fn,
            interval(counts.precision()),
            interval(counts.recall()),
        )
    LOGGER.info("Матрица category_match (эталон -> прогноз): %s", report.matrix)


async def process(
    domain: str, repeat_dir: Path, semaphore: asyncio.Semaphore
) -> tuple[str, SiteContent, SiteLabel | SiteFailedError]:
    """Обработать сайт корпуса с ограничением параллелизма."""
    saved = json.loads((ROOT / "corpus" / f"{domain}.json").read_text())
    site = SiteContent.model_validate(saved["site"])
    async with semaphore:
        try:
            predicted = await extract_site(site, saved["category"], saved["region"], repeat_dir / f"{domain}.json")
        except SiteFailedError as error:
            return domain, site, error
    return domain, site, predicted


def display_spread(reports: list[Report]) -> None:
    """Показать минимумы и максимумы метрик по повторам."""
    for field in reports[0].accuracy:
        values = [report.accuracy[field] for report in reports]
        present = [value for value in values if value is not None]
        if present:
            LOGGER.info("Разброс %s: %.2f - %.2f", field, min(present), max(present))
    verbatim_values = [report.verbatim for report in reports]
    verbatim = [value for value in verbatim_values if value is not None]
    if verbatim:
        LOGGER.info("Разброс дословности: %.2f - %.2f", min(verbatim), max(verbatim))
    for field in [*FACT_FIELDS, "total"]:
        counts = [report.total if field == "total" else report.fields[field] for report in reports]
        for metric in ("precision", "recall"):
            intervals = [count.precision() if metric == "precision" else count.recall() for count in counts]
            metric_values = [interval[0] for interval in intervals if interval is not None]
            if metric_values:
                LOGGER.info("Разброс %s %s: %.2f - %.2f", field, metric, min(metric_values), max(metric_values))


async def run(split: str, repeats: int, selected_domains: list[str] | None = None) -> None:
    """Прогнать выбранную часть корпуса и напечатать результаты повторов."""
    labels = load_labels(ROOT / "labels.json")
    domains: list[str] = json.loads((ROOT / "split.json").read_text())[split]
    if selected_domains:
        unknown = set(selected_domains) - set(domains)
        if unknown:
            raise SystemExit(f"Домены отсутствуют в split {split}: {', '.join(sorted(unknown))}")
        domains = [domain for domain in domains if domain in selected_domains]
    missing = set(domains) - set(labels.root)
    if missing:
        raise SystemExit(f"Нет разметки доменов: {', '.join(sorted(missing))}")
    run_dir = ROOT / "runs" / datetime.now().astimezone().strftime("%Y%m%d-%H%M%S-%f")
    run_dir.mkdir(parents=True)
    semaphore = asyncio.Semaphore(4)
    reports: list[Report] = []
    for repeat in range(1, repeats + 1):
        repeat_dir = run_dir / str(repeat)
        repeat_dir.mkdir()

        outcomes = await asyncio.gather(*(process(domain, repeat_dir, semaphore) for domain in domains))
        rows = [
            (labels.root[domain], predicted, site.fragments)
            for domain, site, predicted in outcomes
            if isinstance(predicted, SiteLabel)
        ]
        failures = [
            f"{domain}: {predicted}" for domain, _, predicted in outcomes if isinstance(predicted, SiteFailedError)
        ]
        report = score(rows)
        reports.append(report)
        display(report, repeat, failures)
    if len(reports) > 1:
        display_spread(reports)


def main() -> None:
    """Прочитать параметры CLI и запустить оценку."""
    parser = argparse.ArgumentParser()
    parser.add_argument("--split", choices=("dev", "test"), default="dev")
    parser.add_argument("--repeats", type=int, default=1)
    parser.add_argument("--domain", action="append", dest="domains")
    args = parser.parse_args()
    if args.repeats < 1:
        parser.error("repeats должен быть больше нуля")
    logging.basicConfig(level=logging.INFO, format="%(message)s")
    # Строка на каждый запрос к LLM заслоняет таблицу метрик.
    logging.getLogger("httpx").setLevel(logging.WARNING)
    asyncio.run(run(args.split, args.repeats, args.domains))


if __name__ == "__main__":
    main()
