from app.const.searches import MAX_CANDIDATES
from app.enums import CandidateOrigin
from app.schemas.collection import Candidate
from app.services.collection.sources.selection import select_candidates


def test_select_candidates_round_robin_filters_duplicates_and_aggregators() -> None:
    first = [
        Candidate(url="https://www.one.ru/a", domain="one.ru", title="1", origin=CandidateOrigin.YANDEX),
        Candidate(url="https://ozon.ru/", domain="ozon.ru", title="market", origin=CandidateOrigin.YANDEX),
        Candidate(url="https://two.ru/", domain="two.ru", title="2", origin=CandidateOrigin.YANDEX),
    ]
    second = [
        Candidate(url="https://one.ru/", domain="one.ru", title="duplicate", origin=CandidateOrigin.PRODUCTCENTER),
        Candidate(url="https://three.ru/", domain="three.ru", title="3", origin=CandidateOrigin.PRODUCTCENTER),
    ]

    selected = select_candidates([first, second])

    assert [candidate.domain for candidate in selected] == ["one.ru", "three.ru", "two.ru"]


def test_select_candidates_above_limit_truncates() -> None:
    candidates = [
        Candidate(url=f"https://site{index}.ru", domain=f"site{index}.ru", title="", origin=CandidateOrigin.YANDEX)
        for index in range(MAX_CANDIDATES + 5)
    ]

    selected = select_candidates([candidates])

    assert selected == candidates[:MAX_CANDIDATES]
