"""Conservative Traditional Chinese text normalization with protected names."""

import re


TERMS = re.compile(r"(?<![A-Za-z0-9-])(?:Wi-Fi|USB-C|GPT-4)(?![A-Za-z0-9-])")
DIGITS = "零一二三四五六七八九"
UNITS = "十百千"


def _integer(value: str) -> str:
    number = int(value)
    if number == 0:
        return DIGITS[0]
    if number >= 10000:
        # Long identifiers are read digit by digit to avoid guessing units.
        return "".join(DIGITS[int(char)] for char in value)
    parts = []
    pending_zero = False
    for power in range(3, -1, -1):
        digit = number // (10 ** power) % 10
        if digit:
            if pending_zero and parts:
                parts.append("零")
            pending_zero = False
            if not (power == 1 and digit == 1 and not parts):
                parts.append("兩" if digit == 2 and power >= 2 else DIGITS[digit])
            if power:
                parts.append(UNITS[power - 1])
        elif parts:
            pending_zero = True
    return "".join(parts)


def normalize(text: str, external=None) -> tuple[str, list[str]]:
    """Return model text and protected terms; external is a reviewed TN callable."""
    if any("\ue000" <= char <= "\uf8ff" for char in text):
        raise ValueError("字幕含保留的專有名詞標記")
    terms: list[str] = []

    def protect(match):
        if len(terms) >= 6400:
            raise ValueError("專有名詞數量過多")
        terms.append(match.group())
        return chr(0xE000 + len(terms) - 1)

    masked = TERMS.sub(protect, text)
    if external is None:
        # Deliberately bounded rules. Unsupported numeric constructs remain visible
        # in the recorded model input rather than claiming full linguistic TN.
        masked = re.sub(r"(?<![A-Za-z0-9-])\d{4}(?=年)",
                        lambda m: "".join(DIGITS[int(c)] for c in m.group()), masked)

        def number(match):
            value = match.group().replace(",", "")
            whole, dot, fraction = value.partition(".")
            return _integer(whole) + ("點" + "".join(DIGITS[int(c)] for c in fraction) if dot else "")

        masked = re.sub(r"(?<![A-Za-z0-9-])(?:\d{1,3}(?:,\d{3})+|\d+)(?:\.\d+)?(?![A-Za-z0-9-])",
                        number, masked)
    else:
        masked = external(masked)
    for index, term in enumerate(terms):
        marker = chr(0xE000 + index)
        if masked.count(marker) != 1:
            raise ValueError(f"專有名詞標記遺失或重複：{term}")
        masked = masked.replace(marker, term)
    return masked.replace("两", "兩"), terms
