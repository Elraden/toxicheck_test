from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy import text

from app.schemas.analysis import (
    AnalysisPreferences,
    AnalyzeIngredientsResponse,
    ProductContext,
)
from app.services.ingredient_resolver import IngredientResolver
from app.services.verdict_engine import VerdictEngine
from app.services.normalization import split_ingredients_text


class AnalysisService:
    def __init__(self, session: AsyncSession, resolver: IngredientResolver | None = None) -> None:
        self.resolver = resolver or IngredientResolver(session)
        self.verdict_engine = VerdictEngine()

    async def analyze(
        self,
        ingredients_text: str,
        preferences: AnalysisPreferences,
        product: ProductContext | None = None,
    ) -> AnalyzeIngredientsResponse:
        resolved = await self.resolver.resolve(ingredients_text)
        if preferences.excluded_ingredient_ids:
            # Expand only for this verdict. A subtype never selects its siblings.
            effective_ids = await self.resolver.session.scalars(text("""
                WITH selected(id) AS (
                    SELECT unnest(CAST(:ids AS text[]))
                    UNION
                    SELECT ingredient_id::text FROM catalog.ingredient_matches
                    WHERE legacy_ingredient_id::text = ANY(CAST(:ids AS text[]))
                    UNION
                    SELECT ingredient_id::text FROM catalog.ingredient_aliases
                    WHERE source = 'legacy_preference_id' AND alias = ANY(CAST(:ids AS text[]))
                    UNION
                    SELECT ingredient_id::text FROM catalog.ingredient_alias_review
                    WHERE source = 'legacy_preference_id' AND alias = ANY(CAST(:ids AS text[]))
                )
                SELECT id FROM selected
                UNION
                SELECT child.id::text FROM selected
                JOIN catalog.ingredients parent ON parent.id::text = selected.id
                JOIN catalog.ingredients child ON split_part(child.e_code, '(', 1) = parent.e_code
                WHERE child.is_active AND child.e_code ~ '[(][ivxIVX]+[)]$'
            """), {"ids": preferences.excluded_ingredient_ids})
            preferences = preferences.model_copy(update={"excluded_ingredient_ids": effective_ids.all()})
        verdict = self.verdict_engine.build_verdict(
            matched=resolved.matched,
            unmatched=resolved.unmatched,
            preferences=preferences,
        )

        return AnalyzeIngredientsResponse(
            product=product,
            verdict=verdict,
            matched=resolved.matched,
            unmatched=resolved.unmatched,
            tokens=split_ingredients_text(ingredients_text),
            fragments=resolved.fragments,
        )
