"""Locate disjoint mentions, keeping offsets for OCR review and correction."""
from dataclasses import dataclass
import re

from app.services.normalization import CODE_LIKE, E_CODE_RE, NEGATION, normalize_e_code, normalize_text

# Deliberately bounded: a single unpunctuated label must not generate a quadratic query.
MAX_WORDS = 6
MAX_ALIASES = 12000
WORD = re.compile(r"\w+")
# These are context only when there is an actual ingredient in the same token.
CONTEXT = re.compile(
    r"\b(?:содержит|антислеживающий агент|уплотнитель|"
    r"консервант|консерванты|консерванта|разрыхлитель|"
    r"разрыхлители|разрыхлителя|краситель|красители|"
    r"красителя|антиокислитель|антиокислители|антиоксидант|"
    r"антиоксиданты|эмульгатор|эмульгаторы|стабилизатор|"
    r"стабилизаторы|загуститель|загустители|подсластитель|"
    r"подсластители|регулятор кислотности|регуляторы кислотности|усилитель вкуса|"
    r"усилители вкуса|ароматизатор|ароматизаторы|желирующий агент|"
    r"желирующие агенты|влагоудерживающий агент|агент против слёживания|агент против слеживания|"
    r"пищевая добавка|пищевые добавки|пастеризованное|нормализованное|"
    r"животного происхождения|мезофильных молочнокислых микроорганизмов|и)"
    r"(?:\s+|$)"
)
# A changed chemical qualifier may denote a different compound, even at high similarity.
CHEMICAL = re.compile(
    r"^(?:хлорид|гидроксид|бромид|нитрит|нитрат|фосфат|сульфат|сорбат|бензоат|"
    r"карбонат|цитрат|ферроцианид|иодид|йодид)\b"
)


@dataclass
class Piece:
    token_index: int
    start: int
    end: int
    raw: str
    kind: str = "unknown"
    row: dict | None = None

    def assign(self, row, kind="exact"):
        if row:
            self.row = row
            self.kind = kind


def partition(tokens):
    """Split off every numeric identifier before generating any name candidates."""
    pieces = []
    for index, token in enumerate(tokens):
        def add(start, end, kind):
            while start < end and token[start].isspace():
                start += 1
            while end > start and token[end-1].isspace():
                end -= 1
            if end > start:
                pieces.append(Piece(index, start, end, token[start:end], kind))

        negation = NEGATION.search(token)
        limit = negation.start() if negation else len(token)
        start = 0
        for match in E_CODE_RE.finditer(token, 0, limit):
            add(start, match.start(), "name")
            add(match.start(), match.end(), "code")
            start = match.end()
        add(start, limit, "name")
        add(limit, len(token), "negated")
    return pieces


def words_of(piece):
    return list(WORD.finditer(piece.raw))


def windows(piece, words, i):
    for j in range(min(len(words), i + MAX_WORDS), i, -1):
        start, end = words[i].start(), words[j-1].end()
        alias = normalize_text(piece.raw[start:end])
        # A damaged identifier cannot be repaired through a normalized alias.
        if not CODE_LIKE.search(alias):
            yield j, start, end, alias


def alias_queries(parts):
    names = set()
    for part in parts:
        if part.kind != "name":
            continue
        name = normalize_text(part.raw)
        if name and not CODE_LIKE.search(name):
            names.add(name)
        words = words_of(part)
        for i in range(len(words)):
            if len(names) >= MAX_ALIASES:
                break
            for _, _, _, alias in windows(part, words, i):
                names.add(alias)
    return sorted(names)


def name_pieces(part, aliases):
    full = normalize_text(part.raw)
    if full in aliases and not CODE_LIKE.search(full):
        part.assign(aliases[full])
        yield part
        return
    words = words_of(part)
    i = cursor = 0

    def segment(start, end):
        raw = part.raw[start:end]
        start += len(raw) - len(raw.lstrip())
        raw = raw.strip()
        return Piece(part.token_index, part.start + start, part.start + start + len(raw), raw)

    while i < len(words):
        for j, start, end, alias in windows(part, words, i):
            if alias not in aliases:
                continue
            # The generic OFF alias "закваска" points to "Фермент". It is not
            # evidence for a specific starter culture in a longer description.
            if alias == "закваска" and normalize_text(aliases[alias]["name"]) == "фермент":
                continue
            if start > cursor and part.raw[cursor:start].strip():
                yield segment(cursor, start)
            piece = segment(start, end)
            piece.assign(aliases[alias])
            yield piece
            i, cursor = j, end
            break
        else:
            i += 1
    if part.raw[cursor:].strip():
        yield segment(cursor, len(part.raw))


def exact_pieces(tokens, parts, aliases, codes):
    by_token = [[] for _ in tokens]
    for part in parts:
        group = by_token[part.token_index]
        if part.kind == "name":
            group.extend(name_pieces(part, aliases))
        else:
            if part.kind == "code":
                part.kind = "unknown"
                part.assign(codes.get(normalize_e_code(part.raw).lower()))
            group.append(part)

    for index, group in enumerate(by_token):
        if len(group) == 1 and normalize_text(group[0].raw).replace("_ ", "") == "пищевая добавка":
            group[0].kind = "context"
        if any(p.row for p in group):
            for part in group:
                if part.kind != "unknown":
                    continue
                residual = CONTEXT.sub("", normalize_text(part.raw))
                if not residual.strip() and not re.search(r"\d", part.raw):
                    part.kind = "context"
        # A single additive name next to a different code is contradictory.
        # Neither identity may be silently substituted for the other.
        significant = [p for p in group if p.kind != "context"]
        if len(significant) == 2:
            for name, code in (significant, significant[::-1]):
                if not (name.row and name.row["matched_by"] == "alias"
                        and name.row.get("code") and CODE_LIKE.match(code.raw)):
                    continue
                if code.row and code.row["code"].lower().startswith(name.row["code"].lower() + "("):
                    name.assign(code.row)
                elif not code.row or code.row["ingredient_id"] != name.row["ingredient_id"]:
                    group = [Piece(index, 0, len(tokens[index]), tokens[index], "conflict")]
                break
        yield from group
