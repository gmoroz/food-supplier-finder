from itertools import zip_longest

from app.const.searches import MAX_CANDIDATES
from app.const.sources import EXCLUDED_DOMAINS
from app.schemas.collection import Candidate


def select_candidates(candidate_lists: list[list[Candidate]]) -> list[Candidate]:
    """Чередует списки кандидатов, исключая повторные и запрещённые домены."""
    selected: list[Candidate] = []
    seen: set[str] = set()
    for group in zip_longest(*candidate_lists):
        for candidate in group:
            if candidate is None:
                continue
            domain = candidate.domain.lower().removeprefix("www.").rstrip(".")
            if domain in seen or any(
                domain == blocked or domain.endswith(f".{blocked}") for blocked in EXCLUDED_DOMAINS
            ):
                continue
            seen.add(domain)
            selected.append(candidate.model_copy(update={"domain": domain}))
            if len(selected) == MAX_CANDIDATES:
                return selected
    return selected
