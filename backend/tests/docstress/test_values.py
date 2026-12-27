"""The value matcher decides every verdict, so its edge cases are pinned here."""

from __future__ import annotations

import pytest

from docstress.values import UNITS, Value, find_value, restated, states

FORTY = Value(40, "C")


@pytest.mark.parametrize(
    "text",
    [
        "never above 40 °C.",
        "never above 40°C.",
        "never above 40.0 °C",
        "up to 40 degrees Celsius",
        "(40 ° C)",
        "40-°C",
    ],
)
def test_states_accepts_written_forms(text: str) -> None:
    assert states(text, FORTY)


@pytest.mark.parametrize(
    "text",
    [
        "never above 140 °C",  # a longer number
        "never above 40.5 °C",  # a decimal continuation
        "never above 40 °F",  # another unit
        "never above 40",  # no unit
        "never above 1,40 °C",
        "45 °C",
    ],
)
def test_states_rejects_other_values(text: str) -> None:
    assert not states(text, FORTY)


def test_unit_is_not_a_prefix_of_a_word() -> None:
    assert not states("6 barrels", Value(6, "bar"))
    assert states("6 bar.", Value(6, "bar"))


def test_thousands_and_percent_forms() -> None:
    assert states("after 2,000 hours", Value(2000, "h"))
    assert states("after 2000 h of operation", Value(2000, "h"))
    assert states("after 1,000 hours", Value(1000, "h"))
    assert not states("after 1,000 hours", Value(0, "h"))
    assert states("at 95% humidity", Value(95, "%"))
    assert states("at 95 percent humidity", Value(95, "%"))


def test_text_and_spans() -> None:
    assert FORTY.text == "40 °C"
    assert Value(2.5, "kg").text == "2.5 kg"
    assert Value(95, "%").text == "95%"
    assert find_value("from 5 °C to 40 °C", FORTY) == [(13, 18)]


def test_unknown_unit_is_refused() -> None:
    with pytest.raises(ValueError, match="Unknown unit"):
        Value(1, "furlong")


@pytest.mark.parametrize(
    ("text", "value"),
    [
        ("3000 RPM", Value(3000, "rpm")),
        ("3000 rev/min", Value(3000, "rpm")),
        ("40 degrees celsius", FORTY),
        ("40 ℃", FORTY),
        ("a 30\u2011day period", Value(30, "day")),  # the hyphen of word processors
        ("6 Bars", Value(6, "bar")),
        ("20 mins", Value(20, "min")),
        ("500 hrs", Value(500, "h")),
        ("90 secs", Value(90, "s")),
        ("86 kgs", Value(86, "kg")),
        ("12 Litres per minute", Value(12, "L/min")),
    ],
)
def test_states_accepts_the_spellings_people_and_models_write(text: str, value: Value) -> None:
    assert states(text, value)


@pytest.mark.parametrize(
    ("text", "value"),
    [
        ("68 dB", Value(68, "dB(A)")),  # another quantity: not weighted
        ("16 gb", Value(16, "GB")),  # two letters: case can change the unit
        ("230 v", Value(230, "V")),
        ("500 Ml", Value(500, "mL")),
        ("12 months", Value(12, "min")),
        ("5 mm", Value(5, "m")),
    ],
)
def test_states_keeps_units_apart(text: str, value: Value) -> None:
    assert not states(text, value)


@pytest.mark.parametrize(
    ("text", "value"),
    [
        ("Three months.", Value(3, "month")),
        ("a three-month notice period", Value(3, "month")),
        ("two\u00a0months in advance", Value(2, "month")),
        ("Twenty-four hours.", Value(24, "h")),
        ("twenty four hours", Value(24, "h")),
        ("twenty\u2011four hours", Value(24, "h")),
        ("within ninety days", Value(90, "day")),
        ("ninety-nine percent", Value(99, "%")),
        ("up to forty degrees Celsius", Value(40, "C")),
        ("twelve kilometres per hour", Value(12, "km/h")),
        ("a hundred metres", Value(100, "m")),
        ("ONE HUNDRED METRES", Value(100, "m")),
        ("zero days", Value(0, "day")),
    ],
)
def test_numbers_in_words_count_where_people_or_models_write(text: str, value: Value) -> None:
    assert states(text, value, words=True)
    assert not states(text, value)  # DocStress itself writes digits in every document


@pytest.mark.parametrize(
    ("text", "value"),
    [
        ("twenty-three months", Value(3, "month")),  # the end of a longer number
        ("twenty three months", Value(3, "month")),
        ("twenty\u2011three months", Value(3, "month")),
        ("a hundred and three months", Value(3, "month")),
        ("one hundred three months", Value(3, "month")),
        ("a thousand and one days", Value(1, "day")),
        ("eight point five bar", Value(5, "bar")),
        ("thirteen months", Value(3, "month")),
        ("three hundred days", Value(3, "day")),  # its beginning
        ("three hundred days", Value(100, "day")),
        ("three and a half months", Value(3, "month")),
        ("someone day", Value(1, "day")),  # part of another word
        ("three", Value(3, "month")),  # no unit
        ("three hours", Value(3, "min")),  # another unit
        ("one hundred and one days", Value(101, "day")),  # above a hundred: only with digits
        ("two thousand hours", Value(2000, "h")),
        ("two and a half kilograms", Value(2.5, "kg")),
    ],
)
def test_a_part_of_another_number_in_words_does_not_count(text: str, value: Value) -> None:
    assert not states(text, value, words=True)


@pytest.mark.parametrize("unit", sorted(UNITS))
def test_a_value_of_one_reads_right_and_is_recognised(unit: str) -> None:
    """ "1 day", never "1 days"; and what DocStress writes, it also reads."""
    one, three = Value(1, unit), Value(3, unit)
    for value in (one, three):
        written = [value.text] + ([restated(value)] if restated(value) else [])
        for text in written:
            assert states(f"It is {text}.", value), text
    plural = ("days", "hours", "minutes", "months", "seconds", "weeks", "grams", "metres", "litres")
    for text in (one.text, restated(one) or ""):
        assert not text.endswith(plural), text
        assert not text.startswith(("1 degrees", "1 revolutions")), text
