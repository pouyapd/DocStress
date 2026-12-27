"""Typed values and a strict check for whether a text states one.

The oracle never parses arbitrary text: it only asks "does this text state *this* value?" for a
value the suite defined. That keeps it independent of the systems it tests (which have their own
number readers) and makes every verdict explainable: the value was found at a character span, in
one of the unit's written forms, or it was not.
"""

from __future__ import annotations

import re
from dataclasses import dataclass


@dataclass(frozen=True, slots=True)
class Unit:
    """A unit, the form used when DocStress writes it, and the forms it accepts when reading."""

    key: str
    written: str
    forms: tuple[str, ...]
    space: bool = True  # "40 °C" (True) or "40%" (False)
    one: str = ""  # the written form after the number 1, when it differs ("1 day")


UNITS: dict[str, Unit] = {
    unit.key: unit
    for unit in (
        Unit(
            "C",
            "°C",
            ("°C", "° C", "℃", "ºC", "degrees Celsius", "degree Celsius", "degrees C", "deg C"),
        ),
        Unit(
            "F",
            "°F",
            ("°F", "° F", "℉", "degrees Fahrenheit", "degree Fahrenheit", "degrees F", "deg F"),
        ),
        Unit("bar", "bar", ("bar", "bars")),
        Unit("kPa", "kPa", ("kPa", "kilopascals", "kilopascal")),
        Unit("psi", "psi", ("psi",)),
        Unit("kg", "kg", ("kg", "kgs", "kilograms", "kilogram")),
        Unit("lb", "lb", ("lb", "lbs", "pounds", "pound")),
        Unit("mm", "mm", ("mm", "millimetres", "millimeters", "millimetre", "millimeter")),
        Unit("m", "m", ("m", "metres", "meters", "metre", "meter")),
        Unit("V", "V", ("V", "volts", "volt")),
        Unit("W", "W", ("W", "watts", "watt")),
        Unit("h", "hours", ("hours", "hour", "h", "hr", "hrs"), one="hour"),
        Unit("min", "minutes", ("minutes", "minute", "min", "mins"), one="minute"),
        Unit("month", "months", ("months", "month"), one="month"),
        Unit(
            "L/min",
            "L/min",
            (
                "L/min",
                "l/min",
                "litres per minute",
                "liters per minute",
                "litre per minute",
                "liter per minute",
            ),
        ),
        Unit("dB(A)", "dB(A)", ("dB(A)", "dBA", "dB (A)")),
        Unit("%", "%", ("%", " percent", " per cent"), space=False),
        Unit("s", "seconds", ("seconds", "second", "s", "sec", "secs"), one="second"),
        Unit("day", "days", ("days", "day"), one="day"),
        Unit("week", "weeks", ("weeks", "week"), one="week"),
        Unit("GB", "GB", ("GB", "gigabytes", "gigabyte")),
        Unit(
            "rpm",
            "rpm",
            ("rpm", "revolutions per minute", "revolution per minute", "r/min", "rev/min"),
        ),
        Unit("mL", "mL", ("mL", "ml", "millilitres", "milliliters", "millilitre", "milliliter")),
        Unit("Wh", "Wh", ("Wh", "watt-hours", "watt hours", "watt-hour", "watt hour")),
        Unit("km", "km", ("km", "kilometres", "kilometers", "kilometre", "kilometer")),
        Unit(
            "km/h",
            "km/h",
            (
                "km/h",
                "kilometres per hour",
                "kilometers per hour",
                "kilometre per hour",
                "kilometer per hour",
                "kph",
            ),
        ),
    )
}


def format_number(number: float) -> str:
    """40.0 -> "40", 2.5 -> "2.5", 1200.0 -> "1200" (no thousands separator)."""
    if float(number).is_integer():
        return str(int(number))
    return f"{number:.6f}".rstrip("0").rstrip(".")


@dataclass(frozen=True, slots=True)
class Value:
    number: float
    unit: str

    def __post_init__(self) -> None:
        if self.unit not in UNITS:
            raise ValueError(f"Unknown unit {self.unit!r}; known: {', '.join(sorted(UNITS))}")

    @property
    def text(self) -> str:
        unit = UNITS[self.unit]
        separator = " " if unit.space else ""
        written = unit.one if self.number == 1 and unit.one else unit.written
        return f"{format_number(self.number)}{separator}{written}"

    def to_dict(self) -> dict[str, float | str]:
        return {"number": self.number, "unit": self.unit}

    @classmethod
    def from_dict(cls, data: dict[str, object]) -> Value:
        number = data["number"]
        if not isinstance(number, int | float):
            raise TypeError("value.number must be a number")
        return cls(float(number), str(data["unit"]))


def _number_forms(number: float) -> list[str]:
    base = format_number(number)
    forms = [base]
    if float(number).is_integer():
        forms += [f"{base}.0", f"{base}.00"]
        if abs(number) >= 1000:
            forms.append(f"{int(number):,}")
    return forms


_ONES = (
    "zero one two three four five six seven eight nine ten eleven twelve thirteen fourteen "
    "fifteen sixteen seventeen eighteen nineteen"
)
_TENS = "twenty thirty forty fifty sixty seventy eighty ninety"
_HYPHENS = r"\-\u2010\u2011"  # the hyphen of the keyboard, and two of word processors
# "twenty-three months" does not state three months, and neither does "a hundred and three" or
# "one point three".
_FIRST_WORD = "(?<![A-Za-z])" + "".join(
    rf"(?<!\b{word}[\s{_HYPHENS}])"
    for word in (*_TENS.split(), "hundred", "thousand", "hundred and", "thousand and", "point")
)


def _in_words(number: float) -> str | None:
    """The pattern of a whole number up to one hundred in words: "three", "twenty-four".

    Larger numbers are not read in words: "two thousand hours" does not state 2000 hours.
    """
    if number not in range(101):
        return None
    tens, ones = divmod(int(number), 10)
    if number == 100:
        words = r"(?:one|a)\s+hundred"
    elif number < 20:
        words = _ONES.split()[int(number)]
    else:
        words = _TENS.split()[tens - 2]
        if ones:
            words += rf"[\s{_HYPHENS}]{_ONES.split()[ones]}"
    return f"(?i:{_FIRST_WORD}{words})"


_PATTERNS: dict[tuple[Value, bool], re.Pattern[str]] = {}


def _unit_form(form: str) -> str:
    """The pattern of one written form of a unit.

    Case matters only for one- and two-letter symbols, where it can change the unit (GB, W, mL):
    "3000 RPM" and "40 degrees celsius" state the same values as "3000 rpm" and "40 degrees
    Celsius".
    """
    pattern = re.escape(form).replace(r"\ ", r"\s*")
    letters = sum(c.isascii() and c.isalpha() for c in form)
    return f"(?i:{pattern})" if letters >= 3 else pattern


def value_pattern(value: Value, words: bool = False) -> re.Pattern[str]:
    """A pattern for the value in any accepted number and unit form.

    The number may not continue a longer number ("140 °C" does not state 40 °C, "40.5" does not
    state 40) and the unit may not continue a longer word ("6 barrels" is not 6 bar). A hyphen
    may join the two ("a 30-day period"), in any of the forms a word processor writes.

    ``words`` accepts "three months" for 3 months. It is for texts that others write: answers, and
    the free text of a suite. DocStress itself writes every value of a document with digits.
    """
    if (value, words) not in _PATTERNS:
        digits = "|".join(re.escape(form) for form in _number_forms(value.number))
        numbers = rf"(?<![\d.,])(?:{digits})(?![\d]|[.,]\d)"
        if words and (spelled := _in_words(value.number)):
            numbers += f"|{spelled}"
        units = "|".join(
            _unit_form(form) for form in sorted(UNITS[value.unit].forms, key=len, reverse=True)
        )
        _PATTERNS[value, words] = re.compile(
            rf"(?:{numbers})\s*[{_HYPHENS}]?\s*(?:{units})(?![A-Za-z])"
        )
    return _PATTERNS[value, words]


def find_value(text: str, value: Value) -> list[tuple[int, int]]:
    """Character spans where ``text`` states ``value``."""
    return [match.span() for match in value_pattern(value).finditer(text)]


def states(text: str, value: Value, words: bool = False) -> bool:
    return bool(value_pattern(value, words).search(text))


# Another way of writing a value that a careful reader treats as identical. Every form here is
# also accepted by ``states``, so a target that copies the document's wording is never marked
# wrong for it. Units without a natural second form are restated with a decimal (8 -> 8.0 bar);
# months, weeks and days have neither, so their facts get no unit_restate variant.
_RESTATED_UNITS = {
    "C": "degrees Celsius",
    "F": "degrees Fahrenheit",
    "kg": "kilograms",
    "lb": "pounds",
    "mm": "millimetres",
    "m": "metres",
    "V": "volts",
    "W": "watts",
    "h": "h",
    "min": "min",
    "L/min": "litres per minute",
    "dB(A)": "dBA",
    "%": " percent",
    "s": "s",
    "GB": "gigabytes",
    "rpm": "revolutions per minute",
    "mL": "millilitres",
    "Wh": "watt-hours",
    "km": "kilometres",
    "km/h": "kilometres per hour",
}
_DECIMAL_UNITS = frozenset({"bar", "kPa", "psi"})


# The restated form after the number 1 ("1 kilogram"), where it is not the same word.
_RESTATED_ONE = {
    "C": "degree Celsius",
    "F": "degree Fahrenheit",
    "kg": "kilogram",
    "lb": "pound",
    "mm": "millimetre",
    "m": "metre",
    "V": "volt",
    "W": "watt",
    "L/min": "litre per minute",
    "GB": "gigabyte",
    "rpm": "revolution per minute",
    "mL": "millilitre",
    "Wh": "watt-hour",
    "km": "kilometre",
    "km/h": "kilometre per hour",
}


def restated(value: Value) -> str | None:
    number = format_number(value.number)
    if value.unit in _RESTATED_UNITS:
        unit = _RESTATED_UNITS[value.unit]
        if value.number == 1:
            unit = _RESTATED_ONE.get(value.unit, unit)
        return f"{number}{unit}" if unit.startswith(" ") else f"{number} {unit}"
    if value.unit in _DECIMAL_UNITS and float(value.number).is_integer():
        return f"{number}.0 {UNITS[value.unit].written}"
    return None
