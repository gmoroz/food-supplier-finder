from eval.collect import split_sites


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
