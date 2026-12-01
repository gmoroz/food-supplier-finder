import pytest
from eval.labels import Labels, SiteLabel
from pydantic import ValidationError

from app.const.extraction import FACT_FIELDS


def test_label_fact_fields_match_product_fields() -> None:
    assert set(SiteLabel.model_fields) - {"category_match", "region_match", "supplier_type"} == set(FACT_FIELDS)


def test_labels_valid_values_are_accepted() -> None:
    label = {
        "category_match": "yes",
        "region_match": "in_region",
        "supplier_type": "manufacturer",
        **dict.fromkeys(FACT_FIELDS),
    }
    label["name"] = {"value": "Ферма", "fragments": [1]}

    labels = Labels.model_validate({"example.ru": label})

    assert labels.model_dump()["example.ru"]["name"] == {"value": "Ферма", "fragments": [1]}


@pytest.mark.parametrize("field,value", [("unknown_field", None), ("category_match", "invalid")])
def test_labels_invalid_field_or_enum_is_rejected(field: str, value: str | None) -> None:
    label = {
        "category_match": "yes",
        "region_match": "in_region",
        "supplier_type": "manufacturer",
        **dict.fromkeys(FACT_FIELDS),
        field: value,
    }

    with pytest.raises(ValidationError):
        Labels.model_validate({"example.ru": label})
