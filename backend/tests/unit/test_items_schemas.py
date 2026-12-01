"""Unit-тесты схем Item."""

from app.schemas.items import ItemPatch


def test_item_patch_null_field_is_left_unset() -> None:
    patch = ItemPatch.model_validate({"title": None, "description": "Новое"})

    assert patch.model_dump(exclude_unset=True) == {"description": "Новое"}
