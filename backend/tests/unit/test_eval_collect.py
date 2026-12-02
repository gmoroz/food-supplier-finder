import json
from pathlib import Path

import pytest
from eval import collect
from eval.collect import split_sites

from app.enums import CandidateOrigin
from app.schemas.collection import Candidate, Fragment, SiteContent


@pytest.mark.asyncio
async def test_collect_candidates_existing_site_preserves_corpus(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    corpus = tmp_path / "corpus"
    corpus.mkdir()
    (corpus / "saved.ru.json").write_text("existing")
    monkeypatch.setattr(collect, "ROOT", tmp_path)
    candidate = Candidate(url="https://new.ru/catalog", domain="new.ru", title="Каталог", origin=CandidateOrigin.YANDEX)
    saved = Candidate(url="https://saved.ru/", domain="saved.ru", title="Сохранённый", origin=CandidateOrigin.YANDEX)
    site = SiteContent(
        domain="new.ru",
        site_url="https://new.ru/",
        source_url=candidate.url,
        title=candidate.title,
        fragments=[Fragment(id=1, text="Текст", page_url=candidate.url)],
        phones=[],
        emails=[],
        inn=None,
    )

    async def load(candidate: Candidate) -> SiteContent | None:
        assert candidate.domain == "new.ru"
        return site

    monkeypatch.setattr(collect, "load_isolated", load)
    await collect.collect_candidates([candidate, saved], "молочная продукция", "Казань")

    assert (corpus / "saved.ru.json").read_text() == "existing"
    assert json.loads((corpus / "new.ru.json").read_text())["site"]["source_url"] == candidate.url


def test_split_sites_stratifies_and_keeps_review_domains_in_dev() -> None:
    groups = [["7vt.ru", "one.ru", "two.ru", "three.ru", "four.ru", "five.ru"]]

    split = split_sites(groups)

    assert "7vt.ru" in split["dev"]
    assert len(split["dev"]) == 3
    assert len(split["test"]) == 3
    assert set(split["dev"]) | set(split["test"]) == set(groups[0])
    assert not set(split["dev"]) & set(split["test"])
    assert split == split_sites(groups)


def test_split_sites_multiple_groups_approximates_55_percent_dev() -> None:
    groups = [[f"site-{i}-{j}.ru" for j in range(6)] for i in range(8)]

    split = split_sites(groups)

    assert len(split["dev"]) == 26
    assert len(split["test"]) == 22
