"""IBAN helpers: ISO 13616 mod-97 check and a generator for test accounts."""

import random


def _to_digits(value: str) -> int:
    return int("".join(str(int(ch, 36)) for ch in value))


def is_valid_iban(iban: str) -> bool:
    iban = iban.replace(" ", "").upper()
    if len(iban) < 15 or len(iban) > 34 or not iban.isalnum():
        return False
    rearranged = iban[4:] + iban[:4]
    return _to_digits(rearranged) % 97 == 1


def make_iban(bban: str, country: str = "LT") -> str:
    check = 98 - _to_digits(bban + country + "00") % 97
    return f"{country}{check:02d}{bban}"


def random_lt_iban() -> str:
    """Valid Lithuanian-format IBAN with a random account number (synthetic)."""
    digits = "".join(random.choices("0123456789", k=11))  # noqa: S311 - synthetic test data
    return make_iban("73000" + digits)
