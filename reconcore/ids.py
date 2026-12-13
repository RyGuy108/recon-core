"""Checks for Spanish tax ids and IBANs, so a typo is caught before it reaches a return."""

import re

NIF_LETTERS = "TRWAGMYFPDXBNJZSQVHLCKE"
CIF_LETTERS = "JABCDEFGHI"


def valid_iban(text):
    s = re.sub(r"\s", "", text or "").upper()
    if not re.fullmatch(r"[A-Z]{2}\d{2}[A-Z0-9]{10,30}", s):
        return False
    if s.startswith("ES") and len(s) != 24:
        return False
    moved = s[4:] + s[:4]
    digits = "".join(str(int(ch, 36)) for ch in moved)
    return int(digits) % 97 == 1


def valid_nif(text):
    """DNI/NIF (12345678Z), NIE (X1234567L) or CIF (B12345674)."""
    s = re.sub(r"[\s-]", "", text or "").upper()
    if s.startswith("ES"):
        s = s[2:]
    m = re.fullmatch(r"(\d{8})([A-Z])", s)
    if m:
        return NIF_LETTERS[int(m.group(1)) % 23] == m.group(2)
    m = re.fullmatch(r"([XYZ])(\d{7})([A-Z])", s)
    if m:
        n = int(str("XYZ".index(m.group(1))) + m.group(2))
        return NIF_LETTERS[n % 23] == m.group(3)
    m = re.fullmatch(r"([ABCDEFGHJNPQRSUVW])(\d{7})([0-9A-J])", s)
    if m:
        digits = m.group(2)
        even = sum(int(d) for d in digits[1::2])
        odd = sum(sum(divmod(int(d) * 2, 10)) for d in digits[0::2])
        check = (10 - (even + odd) % 10) % 10
        ctrl = m.group(3)
        first = m.group(1)
        if first in "ABEH":
            return ctrl == str(check)
        if first in "NPQRSW":
            return ctrl == CIF_LETTERS[check]
        return ctrl in (str(check), CIF_LETTERS[check])
    return False
