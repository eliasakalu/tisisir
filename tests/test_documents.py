from datetime import date

import pytest
from conftest import pdf

from tisisir import documents as d

T = date(2026, 12, 25)
CASE = {"name": "Abay Test Bank S.C.", "tin": "0012345678", "licence_no": "BSD/014/2025", "kind": "bank", "purpose": ""}


def titles(doc, *lines):
    r = d.check(doc, pdf(*lines), "a.pdf", CASE, T)
    return r["verdict"], [f["title"] for f in r["findings"]]


@pytest.mark.parametrize("eth,greg", [((2019, 1, 1), date(2026, 9, 11)), ((2016, 1, 1), date(2023, 9, 12)),
                                      ((2019, 4, 16), date(2026, 12, 25)), ((2000, 1, 1), date(2007, 9, 12)),
                                      ((2015, 13, 6), date(2023, 9, 11))])
def test_ethiopian_calendar(eth, greg):
    assert d.from_ethiopian(*eth) == greg


def test_impossible_ethiopian_day():
    with pytest.raises(ValueError):
        d.from_ethiopian(2016, 13, 6)


def test_good_licence_passes():
    assert titles("nbe_licence", "ABAY TEST BANK Share Company", "Licence BSD/014/2025", "Valid until 30 June 2027") == ("pass", [])


def test_licence_in_ethiopian_years_is_not_called_expired():
    assert titles("nbe_licence", "Abay Test Bank", "Licence BSD/014/2025", "Expiry date: 30/10/2019 E.C.")[0] == "pass"


def test_unmarked_date_goes_to_a_person():
    v, t = titles("nbe_licence", "Abay Test Bank", "Licence BSD/014/2025", "Expiry date: 30/10/2019")
    assert v == "human" and t == ["The calendar of the end date is unclear"]


def test_expired_licence_and_wrong_number():
    v, t = titles("nbe_licence", "Abay Test Bank", "Licence BSD/999/2020", "Expiry date: 01/02/2025")
    assert v == "fix" and set(t) == {"The licence number does not match", "This licence has expired"}


def test_issue_date_is_not_taken_for_the_expiry():
    v, t = titles("nbe_licence", "Abay Test Bank", "Licence BSD/014/2025", "Issued 1 March 2020")
    assert v == "human" and t == ["We could not find an end date"]


def test_letter_age_and_wrong_name():
    assert titles("request_letter", "Abay Test Bank requests a connection to Fayda", "1 June 2026")[1] == ["This letter is too old"]
    assert titles("request_letter", "Another Bank requests a connection to Fayda", "1 December 2026")[1] == \
        ["The institution name is not in this document"]


def test_tin_must_match_whole_number():
    assert titles("tin_certificate", "Abay Test Bank taxpayer certificate", "TIN 0012345678")[0] == "pass"
    assert titles("tin_certificate", "Abay Test Bank taxpayer certificate", "TIN 90012345678")[0] == "fix"


def test_scan_goes_to_a_person_and_damage_is_refused():
    assert d.check("mandate", pdf(""), "a.pdf", CASE, T)["verdict"] == "human"
    assert d.check("mandate", b"%PDF-1.4 broken", "a.pdf", CASE, T)["verdict"] == "fix"


def test_short_name_does_not_match_inside_another():
    c = {**CASE, "name": "Aba"}
    assert d.check("data_protection", pdf("Abay Test Bank protects the data of its customers"), "a.pdf", c, T)["verdict"] == "fix"
