import argparse
import asyncio
import json
import logging
import random
from pathlib import Path

import httpx

from app.config import settings
from app.schemas.collection import Candidate, SiteContent
from app.services.collection.errors import SiteFailedError, SourceUnavailableError
from app.services.collection.pages.loader import HttpSiteLoader
from app.services.collection.sources.productcenter import ProductCenterSource
from app.services.collection.sources.selection import select_candidates
from app.services.collection.sources.yandex import YandexSource

LOGGER = logging.getLogger(__name__)
SEED = 417
QUERIES = (
    ("мясо", "Краснодар"),
    ("молочная продукция", "Казань"),
    ("говядина охлаждённая", "Екатеринбург"),
    ("овощи", "Москва"),
    ("упаковка для еды", "Новосибирск"),
    ("рыба", "Санкт-Петербург"),
    ("мука", "Ростов-на-Дону"),
    ("кофе в зёрнах", "Москва"),
)
REVIEW_DOMAINS = {
    "7vt.ru",
    "kulinarfermer.ru",
    "press-forms.ru",
    "ferma-atabay.ru",
    "meatgraf.ru",
    "meatinfo.ru",
    "ekaterinburg.regtorg.ru",
}
ROOT = Path(__file__).parent


def split_sites(groups: list[list[str]]) -> dict[str, list[str]]:
    """Разделить домены по запросам, сохранив домены ручной сверки в dev."""
    generator = random.Random(SEED)  # noqa: S311 - воспроизводимая выборка, не криптография
    split: dict[str, list[str]] = {"dev": [], "test": []}
    processed = 0
    for group in groups:
        processed += len(group)
        mandatory = [domain for domain in group if domain in REVIEW_DOMAINS]
        remaining = [domain for domain in group if domain not in REVIEW_DOMAINS]
        generator.shuffle(remaining)
        dev_count = min(len(group), max(len(mandatory), round(processed * 0.55) - len(split["dev"])))
        split["dev"].extend(mandatory + remaining[: dev_count - len(mandatory)])
        split["test"].extend(remaining[dev_count - len(mandatory) :])
    return split


async def load_site(loader: HttpSiteLoader, candidate: Candidate) -> SiteContent | None:
    """Загрузить сайт кандидата; ошибки отдельного сайта отражаются в журнале."""
    try:
        return await loader.load(candidate)
    except SiteFailedError as error:
        LOGGER.warning("%s: %s", candidate.domain, error)
        return None


async def load_isolated(candidate: Candidate) -> SiteContent | None:
    """Загрузить сайт с отдельным хранилищем cookie."""
    async with httpx.AsyncClient() as client:
        return await load_site(HttpSiteLoader(client), candidate)


def saved_groups(corpus: Path) -> dict[tuple[str, str], list[str]]:
    """Прочитать группы сохранённых сайтов из каталога корпуса."""
    groups: dict[tuple[str, str], list[str]] = {}
    for path in sorted(corpus.glob("*.json")):
        saved = json.loads(path.read_text())
        groups.setdefault((saved["category"], saved["region"]), []).append(saved["site"]["domain"])
    return groups


def resplit_corpus() -> None:
    """Пересоздать разбиение корпуса до создания разметки."""
    if (ROOT / "labels.json").exists():
        raise SystemExit("Нельзя изменять разбиение после создания разметки")
    split = split_sites(list(saved_groups(ROOT / "corpus").values()))
    (ROOT / "split.json").write_text(json.dumps(split, ensure_ascii=False, indent=2) + "\n")


async def collect_candidates(candidates: list[Candidate], category: str, region: str) -> None:
    """Догрузить заданных кандидатов, сохранив существующие файлы корпуса."""
    corpus = ROOT / "corpus"
    corpus.mkdir(exist_ok=True)
    for candidate in candidates:
        path = corpus / f"{candidate.domain}.json"
        if path.exists():
            LOGGER.info("%s: уже сохранён", candidate.domain)
            continue
        site = await load_isolated(candidate)
        if site is None:
            continue
        payload = {"category": category, "region": region, "site": site.model_dump(mode="json")}
        with path.open("x") as output:
            output.write(json.dumps(payload, ensure_ascii=False, indent=2) + "\n")
        LOGGER.info("%s: %d фрагментов", site.domain, len(site.fragments))


async def collect() -> None:
    """Собрать корпус и стратифицированное разбиение."""
    corpus = ROOT / "corpus"
    if (ROOT / "split.json").exists():
        raise SystemExit("Корпус уже собран; сохраните его перед новым сбором")
    corpus.mkdir(exist_ok=True)
    existing = saved_groups(corpus)
    generator = random.Random(SEED)  # noqa: S311 - воспроизводимая выборка, не криптография
    seen = {domain for domains in existing.values() for domain in domains}
    groups: list[list[str]] = []
    async with httpx.AsyncClient() as client:
        yandex = YandexSource(client, settings.yandex_search_api_key.get_secret_value())
        productcenter = ProductCenterSource(client)
        queries = list(QUERIES)
        for category, region in queries:
            if (category, region) in existing:
                groups.append(existing[category, region])
                LOGGER.info("%s / %s: %d сохранённых сайтов", category, region, len(groups[-1]))
                continue
            lists = await yandex.find(category, region)
            try:
                lists.extend(await productcenter.find(category, region))
            except SourceUnavailableError as error:
                LOGGER.warning("ProductCenter: %s", error)
            candidates = [candidate for candidate in select_candidates(lists) if candidate.domain not in seen]
            generator.shuffle(candidates)
            sites: list[SiteContent] = []
            for start in range(0, len(candidates), 6):
                loaded = await asyncio.gather(
                    *(load_isolated(candidate) for candidate in candidates[start : start + 6])
                )
                sites.extend(site for site in loaded if site is not None)
                if len(sites) >= 6:
                    break
            domains = []
            for site in sites[:6]:
                seen.add(site.domain)
                domains.append(site.domain)
                payload = {"category": category, "region": region, "site": site.model_dump(mode="json")}
                (corpus / f"{site.domain}.json").write_text(json.dumps(payload, ensure_ascii=False, indent=2) + "\n")
            groups.append(domains)
            LOGGER.info("%s / %s: %d сайтов", category, region, len(domains))
            if len(groups) == len(QUERIES) and len(seen) < 35:
                queries.append(("крупы", "Самара"))
    (ROOT / "split.json").write_text(json.dumps(split_sites(groups), ensure_ascii=False, indent=2) + "\n")
    LOGGER.info("Всего сайтов: %d", len(seen))


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--resplit", action="store_true")
    parser.add_argument("--candidates", type=Path)
    arguments = parser.parse_args()
    logging.basicConfig(level=logging.INFO, format="%(message)s")
    if arguments.candidates:
        request = json.loads(arguments.candidates.read_text())
        candidates = [Candidate.model_validate(candidate) for candidate in request["candidates"]]
        asyncio.run(collect_candidates(candidates, request["category"], request["region"]))
    elif arguments.resplit:
        resplit_corpus()
    else:
        asyncio.run(collect())
