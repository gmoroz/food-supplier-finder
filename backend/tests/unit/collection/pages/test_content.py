from app.schemas.collection import Fragment
from app.services.collection.pages.content import parse_page, valid_inn


def test_parse_page_invalid_inn_and_phone_like_number_are_ignored() -> None:
    fragments: list[Fragment] = []
    phones: set[str] = set()
    emails: set[str] = set()
    html = "<p>ИНН 7707083894. Код 1234567890.</p>".encode()

    inn, _ = parse_page(html, "https://supplier.ru/", set(), fragments, phones, emails)

    assert inn is None
    assert phones == set()
    assert emails == set()


def test_parse_page_tel_mail_list_and_table_are_extracted() -> None:
    fragments: list[Fragment] = []
    phones: set[str] = set()
    emails: set[str] = set()
    html = (
        "<p>Первая фраза. Вторая фраза.</p><ul><li>Поставка оптом</li></ul>"
        "<table><tr><td>Минимальный заказ</td><td>50 кг</td></tr></table>"
        '<a href="tel:+74955005550">Позвонить</a><a href="mailto:Sales@example.ru">Почта</a>'
    ).encode()

    inn, _ = parse_page(html, "https://supplier.ru/", set(), fragments, phones, emails)

    assert inn is None
    assert [fragment.text for fragment in fragments] == [
        "Первая фраза.",
        "Вторая фраза.",
        "Поставка оптом",
        "Минимальный заказ 50 кг",
    ]
    assert phones == {"+74955005550"}
    assert emails == {"sales@example.ru"}


def test_parse_page_div_text_beside_nested_block_keeps_inline_markup() -> None:
    fragments: list[Fragment] = []
    html = "<div>Адрес: <!-- шапка --><b>г. Краснодар</b>, улица Победы, 40<p>Звоните.</p></div>".encode()

    parse_page(html, "https://supplier.ru/", set(), fragments, set(), set())

    assert [fragment.text for fragment in fragments] == ["Адрес: г. Краснодар, улица Победы, 40", "Звоните."]


def test_valid_inn_twelve_digits_checks_both_digits() -> None:
    assert valid_inn("500100732259")
    assert not valid_inn("500100732250")
    assert not valid_inn("500100732249")
