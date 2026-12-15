"""OCR matching adapter for the application's catalog and annotation database."""
import asyncio
import logging
import re
from uuid import UUID, uuid4, uuid5, NAMESPACE_URL
from sqlalchemy import text
from app.db.session import AnnotationSessionLocal
from app.schemas.ocr import HazardFlag
from app.services.ingredient_fragments import CHEMICAL
from app.services.ingredient_resolver import IngredientResolver
from app.services.normalization import CODE_LIKE, NEGATION, negated_lists, normalize_text, normalize_e_code
from app.services.ocr_matching import match_score, is_uncertain, MATCH_THRESHOLD, levenshtein_distance

log = logging.getLogger(__name__)
# Require separation between different ingredient IDs, not between their aliases.
MIN_SCORE_GAP = 0.05


def rank_candidates(raw, rows):
    token = normalize_text(raw)
    ranked = {}
    for row in rows:
        score = match_score(token, row["normalized_alias"])
        identifier = str(row["ingredient_id"])
        if identifier not in ranked or score > ranked[identifier][0]:
            ranked[identifier] = (score, row)
    ordered = sorted(ranked.values(), key=lambda item: (-item[0], item[1]["ingredient_id"]))
    if not ordered:
        return None, 0.0, False
    score, best = ordered[0]
    ambiguous = len(ordered) > 1 and score - ordered[1][0] < MIN_SCORE_GAP
    return best, score, ambiguous


class OcrIngredientResolver(IngredientResolver):
    def __init__(self, session):
        super().__init__(session)
        self.review_candidates = []

    async def _candidates(self, tokens):
        if not tokens:
            return {}
        result = await self.session.execute(text("""
            SELECT input.token, candidate.*
            FROM unnest(CAST(:tokens AS text[])) AS input(token)
            CROSS JOIN LATERAL (
                SELECT a.normalized_alias, i.id::text AS ingredient_id,
                       i.canonical_name_ru AS name, i.e_code AS code
                FROM catalog.ingredient_aliases a
                JOIN catalog.ingredients i ON i.id=a.ingredient_id
                WHERE i.is_active AND a.normalized_alias % input.token
                  AND NOT EXISTS (SELECT 1 FROM catalog.ingredient_alias_review blocked
                                  WHERE blocked.normalized_alias=input.token)
                  AND NOT EXISTS (SELECT 1 FROM catalog.ingredient_alias_review r
                                  WHERE r.normalized_alias=a.normalized_alias)
                  AND NOT EXISTS (SELECT 1 FROM catalog.ingredient_aliases other
                                  WHERE other.normalized_alias=a.normalized_alias
                                    AND other.ingredient_id<>a.ingredient_id)
                ORDER BY similarity(a.normalized_alias,input.token) DESC, i.id, a.normalized_alias
                LIMIT 24
            ) AS candidate
        """), {"tokens": tokens})
        grouped = {}
        for row in result.mappings().all():
            grouped.setdefault(row["token"], []).append(dict(row))
        return grouped

    async def _resolve_remaining(self, pieces):
        self.review_candidates.clear()
        eligible = {}
        for part in pieces:
            token = normalize_text(part.raw)
            if (part.kind != "unknown" or not 3 <= len(token) <= 80
                    or not re.fullmatch(r"[a-zа-я]+(?: [a-zа-я]+){0,2}", token)
                    or CODE_LIKE.search(part.raw) or NEGATION.search(part.raw)
                    or CHEMICAL.match(token)):
                continue
            if len(eligible) < 100 or token in eligible:
                eligible.setdefault(token, []).append(part)
        candidates = await self._candidates(sorted(eligible))

        def rank_all():
            return [(token, *rank_candidates(token, candidates.get(token, []))) for token in eligible]

        for token, best, score, ambiguous in await asyncio.to_thread(rank_all):
            if best is None:
                continue
            alias = best["normalized_alias"]
            # Don't consume extra words or turn a damaged name into a numeric alias.
            compatible = (len(token.split()) == len(alias.split())
                          and not CODE_LIKE.search(alias) and not CHEMICAL.match(alias)
                          and all(levenshtein_distance(a, b) <= max(1, len(b) // 4)
                                  for a, b in zip(token.split(), alias.split())))
            accept = score >= MATCH_THRESHOLD and compatible and not ambiguous
            if is_uncertain(score) or ambiguous or (score >= MATCH_THRESHOLD and not compatible):
                self.review_candidates.append(dict(
                    token_raw=eligible[token][0].raw, candidate_canonical_name=best["name"],
                    match_score=round(score, 4), was_accepted=accept, is_hazard=False))
            if accept:
                for part in eligible[token]:
                    part.assign(dict(best, matched_by="similarity", match_score=round(score, 4)), "possible")


# The ML prototype's noisy-code detector, with explicit uncertainty and no static blacklist.
NOISY_CODE = re.compile(r"(?<!\w)[eе][\s\-.,:;?!'\"«»]{0,2}"
    r"(\d{1,2}[\s\-.,:;?!'\"«»Ээ]?\d{1,3})([a-zа-я]?)(?!\w|\s*\([ivx])", re.I)


def find_hazards(raw, banned, known_codes, confidence):
    found = {}
    if NEGATION.search(raw):
        visible = []
        cursor = 0
        for start, end in negated_lists(raw):
            visible.append(raw[cursor:start])
            cursor = end
        raw = ",".join([*visible, raw[cursor:]])
    for match in NOISY_CODE.finditer(raw):
        prefix = re.split(r"[,;.\n]", raw[max(0,match.start()-60):match.start()])[-1]
        if NEGATION.search(prefix):
            continue
        literal = normalize_e_code(match.group())
        candidate = normalize_e_code("E"+re.sub(r"\D", "", match.group(1))+match.group(2))
        if not candidate:
            continue
        candidate = candidate.lower()
        # E211 must not be reported as E216 simply because one digit differs.
        if candidate in known_codes and candidate not in banned:
            continue
        targets = [candidate] if candidate in banned else [
            code for code in sorted(banned) if levenshtein_distance(candidate[1:],code[1:])<=1]
        for code in targets[:3]:
            entry = banned[code]
            certainty = "high" if literal and literal.lower()==code and confidence>=0.45 else "needs_verification"
            finding = HazardFlag(tokenRaw=match.group(), eCode=entry["code"], name=entry["name"],
                ingredientId=entry["ingredient_id"], certainty=certainty,
                citations=entry["citations"])
            found[(match.group(),code)] = finding
    return list(found.values())


async def catalog_hazards(session, raw, confidence):
    if not CODE_LIKE.search(raw):
        return []
    rows = (await session.execute(text("""
        SELECT id::text AS ingredient_id, canonical_name_ru AS name, e_code AS code
        FROM catalog.ingredients WHERE is_active AND e_code IS NOT NULL
    """))).mappings().all()
    known = {row["code"].lower() for row in rows}
    candidates = (await session.scalars(text("""
        SELECT DISTINCT r.ingredient_id::text
        FROM catalog.ingredient_rules r JOIN catalog.regulatory_sources s ON s.id=r.source_id
        WHERE r.regulatory_status='BANNED'
          AND (r.effective_from IS NULL OR r.effective_from<=CURRENT_DATE)
          AND (r.effective_to IS NULL OR r.effective_to>=CURRENT_DATE)
          AND (s.effective_from IS NULL OR s.effective_from<=CURRENT_DATE)
          AND (s.effective_to IS NULL OR s.effective_to>=CURRENT_DATE)
    """))).all()
    assessed = await IngredientResolver(session).catalog_rules(candidates)
    banned = {}
    for row in rows:
        rules = [r for r in assessed.get(row["ingredient_id"], []) if r.assessment_severity=="forbidden"]
        if rules:
            banned[row["code"].lower()] = {**row, "citations":list(dict.fromkeys(
                r.citation or r.source_title or r.title for r in rules))}
    return find_hazards(raw, banned, known, confidence or 0)


async def enqueue_reviews(request_id, candidates):
    if not candidates:
        return 0
    count = 0
    async with AnnotationSessionLocal() as db, db.begin():
        for item in candidates[:100]:
            identity = uuid5(NAMESPACE_URL, str(request_id)+"|"+item["token_raw"]+"|"+
                             item["candidate_canonical_name"]+"|"+str(item["is_hazard"]))
            inserted = await db.scalar(text("""
                INSERT INTO decision_tree.review_queue
                    (review_id,request_id,token_raw,candidate_canonical_name,match_score,was_accepted,is_hazard)
                VALUES (:id,:request_id,:token_raw,:candidate_canonical_name,:match_score,:was_accepted,:is_hazard)
                ON CONFLICT (review_id) DO NOTHING RETURNING review_id
            """), dict(id=identity, request_id=str(request_id), **item))
            count += int(inserted is not None)
    return count


async def process_ocr_result(session, result, preferences, request_id=None):
    from app.services.analysis_service import AnalysisService
    result.request_id = str(request_id or result.request_id or uuid4())
    resolver = OcrIngredientResolver(session)
    analysis = None
    if result.status=="success" and result.composition_text:
        analysis = await AnalysisService(session, resolver=resolver).analyze(result.composition_text, preferences)
    result.flagged_hazards = await catalog_hazards(session, result.raw_text or "", result.confidence)
    candidates = resolver.review_candidates + [
        dict(token_raw=f.token_raw, candidate_canonical_name=f.name, match_score=0.5,
             was_accepted=False, is_hazard=True)
        for f in result.flagged_hazards if f.certainty=="needs_verification"]
    try:
        result.queued_for_review = await enqueue_reviews(result.request_id, candidates)
    except Exception as exc:
        # A queue outage must not discard recognised text or warnings.
        result.review_queue_status = "unavailable"
        log.warning("OCR review queue unavailable request_id=%s error_type=%s", result.request_id, type(exc).__name__)
    log.info("OCR catalog request_id=%s matched=%s unmatched=%s hazards=%s queued=%s",
             result.request_id, len(analysis.matched) if analysis else 0,
             len(analysis.unmatched) if analysis else 0, len(result.flagged_hazards), result.queued_for_review)
    return analysis
