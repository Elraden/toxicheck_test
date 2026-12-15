import re
import unicodedata

E_CODE_RE = re.compile(
    r"(?<!\w)[eе]\s*-?\s*(\d{3,4}[a-zа-я]?)(\s*\([ivx]+\))?"
    r"(?!\w|\.\d|\s*\((?:[ivx]|[a-z]{1,4}\)))", re.IGNORECASE
)
SEPARATORS_RE = re.compile(r"(?:[,;•|]|\.(?!\d)(?=\s|$))\s*")
NEGATION = re.compile(r"\b(?:без|не\s+содержит|without|free\s+from)\b", re.I)
CODE_LIKE = re.compile(r"(?<!\w)[eе]\s*[-?.,:!]?\s*\d", re.I)
SPACES_RE = re.compile(r"\s+")


def normalize_text(value: str) -> str:
    normalized = unicodedata.normalize("NFKC", value)
    normalized = normalized.casefold()
    normalized = normalized.replace("ё", "е")
    normalized = re.sub(r"[‐‑‒–—−-]+", " ", normalized)
    normalized = re.sub(r"[^\w\s]+", " ", normalized, flags=re.UNICODE)
    return SPACES_RE.sub(" ", normalized).strip()


def normalize_e_code(value: str) -> str | None:
    match = E_CODE_RE.search(value)

    if not match:
        return None

    suffix = match.group(1).lower().translate(str.maketrans({"а": "a", "б": "b", "в": "b", "с": "c"}))
    subtype = re.sub(r"\s+", "", match.group(2) or "").lower()
    return f"E{suffix}{subtype}"


def outside_composition_codes(raw: str, composition: str) -> list[str]:
    """Unconfirmed codes outside the selected block must never affect the verdict."""
    def codes(value):
        return {normalize_e_code(m.group()) for m in E_CODE_RE.finditer(value)}

    return sorted(codes(raw) - codes(composition))


def negated_lists(value: str):
    """Yield spans of negated bracketed lists, including nested code subtypes."""
    start = depth = 0
    for sep in re.finditer(r"[()\[\]{},;•|.]|\n", value):
        char = sep.group()
        if char in "([{":
            if depth or NEGATION.search(value, start, sep.start()):
                depth += 1
                continue
        elif depth and char in ")]}":
            depth -= 1
            if not depth:
                yield start, sep.end()
        if not depth:
            start = sep.end()
    if depth:
        yield start, len(value)


def split_ingredients_text(value: str) -> list[str]:
    # Flatten compound ingredients, but preserve E-code subtype parentheses.
    subtype_positions = set()
    # Keep malformed subtype text intact too: E450(ixyz) must not become E450.
    protected_codes = re.compile(
        r"(?<!\w)[eе]\s*-?\s*\d{3,4}[a-zа-я]?\s*\((?:[ivx][^,;)]*\)?|[a-z]{1,4}\))", re.IGNORECASE
    )
    for match in protected_codes.finditer(value):
        subtype_positions.update(range(match.start(), match.end()))
    flattened = "".join(
        "," if char in "()[]{}" and index not in subtype_positions else char
        for index, char in enumerate(value)
    )
    # Keep a negated list together. Flattening "без добавок (E536, E509)"
    # into three tokens would turn both absent codes into confirmed ingredients.
    tokens = []

    def append_parts(section):
        tokens.extend(part.strip() for part in SEPARATORS_RE.split(section) if part.strip())

    cursor = 0
    if NEGATION.search(value):
        for start, end in negated_lists(value):
            append_parts(flattened[cursor:start])
            tokens.append(value[start:end].strip())
            cursor = end
    append_parts(flattened[cursor:])
    return tokens
