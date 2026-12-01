from eval.labels import SiteLabel
from eval.metrics import score

from app.const.extraction import FACT_FIELDS
from app.schemas.collection import Fragment


def label(**overrides: object) -> SiteLabel:
    values: dict[str, object] = {
        "category_match": "yes",
        "region_match": "in_region",
        "supplier_type": "manufacturer",
        **dict.fromkeys(FACT_FIELDS),
    }
    values.update(overrides)
    return SiteLabel.model_validate(values)


def test_score_counts_overlap_missing_extra_and_wrong_fragments() -> None:
    expected = label(
        name={"value": "Ферма", "fragments": [1]},
        city={"value": "Казань", "fragments": [1]},
        price={"value": "100 рублей", "fragments": [1]},
    )
    predicted = label(
        name={"value": "Ферма", "fragments": [1]},
        city={"value": "Казань", "fragments": [2]},
        delivery={"value": "Доставка", "fragments": [2]},
    )
    fragments = [Fragment(id=1, text="Ферма Казань 100 рублей", page_url="https://example.ru")]

    report = score([(expected, predicted, fragments)])

    assert (report.fields["name"].tp, report.fields["name"].fp, report.fields["name"].fn) == (1, 0, 0)
    assert (report.fields["city"].tp, report.fields["city"].fp, report.fields["city"].fn) == (0, 1, 1)
    assert (report.fields["price"].tp, report.fields["price"].fp, report.fields["price"].fn) == (0, 0, 1)
    assert (report.fields["delivery"].tp, report.fields["delivery"].fp, report.fields["delivery"].fn) == (0, 1, 0)
    assert (report.total.tp, report.total.fp, report.total.fn) == (1, 2, 2)
    assert report.accuracy["category_match"] == 1
    assert report.matrix["yes"]["yes"] == 1


def test_score_verbatim_rejects_comment_in_value() -> None:
    expected = label(name={"value": "Ферма", "fragments": [1]})
    predicted = label(name={"value": "Ферма цена не указана", "fragments": [1]})
    fragments = [Fragment(id=1, text="Ферма выращивает овощи", page_url="https://example.ru")]

    report = score([(expected, predicted, fragments)])

    assert report.verbatim == 0
    assert report.total.tp == 1
