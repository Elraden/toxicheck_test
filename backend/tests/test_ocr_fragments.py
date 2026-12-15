"""Regression cases for loss of ingredients between OCR, lookup and user review."""
import importlib.util
import unittest
from unittest.mock import AsyncMock

from app.db.catalog_supplements import supplement_ingredient_names
from app.services.ingredient_resolver import IngredientResolver
from app.services.normalization import outside_composition_codes, split_ingredients_text
from app.services.ocr_catalog import OcrIngredientResolver, rank_candidates


def resolver(cls=OcrIngredientResolver):
    instance = cls(AsyncMock())
    codes = {code.lower(): dict(ingredient_id=code, code=code, name=code,
                                 matched_by='e_code', match_score=1)
             for code in ('E536', 'E509', 'E160b', 'E160b(ii)', 'E450', 'E451', 'E452')}
    aliases = {name: dict(ingredient_id=name, code=None, name=name,
                          matched_by='alias', match_score=1)
               for name in ('молоко', 'вода', 'соль', 'масло', 'масло сливочное')}
    aliases['хлорид кальция'] = dict(codes['e509'], matched_by='alias')
    aliases['аннато'] = dict(codes['e160b'], matched_by='alias')
    # Also model a normalized numeric alias that must not repair broken syntax.
    aliases['e 536'] = dict(codes['e536'], matched_by='alias')
    instance._match_codes = AsyncMock(return_value=codes)
    instance._match_aliases = AsyncMock(return_value=aliases)
    instance._load_rules = AsyncMock(return_value={})
    instance._candidates = AsyncMock(return_value={})
    return instance


class FragmentTests(unittest.IsolatedAsyncioTestCase):
    async def test_names_and_all_codes_are_batched_in_both_modes(self):
        for cls in (IngredientResolver, OcrIngredientResolver):
            engine = resolver(cls)
            r = await engine.resolve('молоко соль Е - 536 вода E450 E451 E452')
            self.assertEqual([m.ingredient_id for m in r.matched],
                             ['молоко', 'соль', 'E536', 'вода', 'E450', 'E451', 'E452'])
            self.assertEqual(r.unmatched, [])
            engine._match_aliases.assert_awaited_once()
            engine._match_codes.assert_awaited_once_with(['e450', 'e451', 'e452', 'e536'])
            engine._load_rules.assert_awaited_once()

    async def test_dedup_keeps_spans_and_residue(self):
        raw = 'хлорид кальция, хлорид кальция соль, вода вода, 🧀 шум E536 прочее'
        r = await resolver().resolve(raw)
        self.assertEqual([m.ingredient_id for m in r.matched], ['E509', 'соль', 'вода', 'E536'])
        self.assertEqual(r.unmatched, ['🧀 шум', 'прочее'])
        self.assertEqual(sum(f.ingredient_id == 'E509' for f in r.fragments), 2)
        self.assertEqual(sum(f.ingredient_id == 'вода' for f in r.fragments), 2)
        tokens = split_ingredients_text(raw)
        for f in r.fragments:
            self.assertEqual(tokens[f.token_index][f.start:f.end], f.raw_text)

    async def test_longest_phrase_and_unknown_between_two_known_names(self):
        r = await resolver().resolve('масло сливочное неизвестно вода. соль')
        self.assertEqual([m.name for m in r.matched], ['масло сливочное', 'вода', 'соль'])
        self.assertEqual(r.unmatched, ['неизвестно'])

    async def test_unknown_or_broken_code_cannot_fall_back_to_name_or_parent(self):
        for s in ('E450(xv)', 'E450(ixyz)', 'E450(viii', 'E450(z)', 'E?536', 'E9999'):
            with self.subTest(s=s):
                r = await resolver().resolve('вода ' + s + ', соль')
                self.assertEqual([m.name for m in r.matched], ['вода', 'соль'])
                self.assertEqual(r.unmatched, [s])

    async def test_negated_and_conflicting_codes_remain_unconfirmed(self):
        for s in ('без E536', 'не содержит E536', 'without E536', 'free from E536',
                  'хлорид кальция E536', 'E536 хлорид кальция', 'аннато E160b(xv)'):
            with self.subTest(s=s):
                r = await resolver().resolve(s)
                self.assertFalse(r.matched)
                self.assertEqual(r.unmatched, [s])

    async def test_negated_list_keeps_its_scope_through_brackets(self):
        for phrase in ('без добавок (E536, E509)', 'не содержит (E160b(ii), E536)'):
            r = await resolver().resolve(f'молоко, {phrase}, вода')
            self.assertEqual([m.name for m in r.matched], ['молоко', 'вода'])
            self.assertEqual(r.unmatched, [phrase])

    async def test_matching_name_and_code_keep_specific_subtype(self):
        r = await resolver().resolve('аннато E160b(ii), E536 (E509)')
        self.assertEqual([m.code for m in r.matched], ['E160b(ii)', 'E536', 'E509'])
        self.assertEqual(r.unmatched, [])

    async def test_fuzzy_does_not_consume_extra_words_or_replace_a_salt(self):
        engine = resolver()
        engine._candidates.return_value = {
            'хлорид натрия': [dict(ingredient_id='E511', name='Хлорид магния',
                                  code='E511', normalized_alias='хлорид магния')],
            'водда': [dict(ingredient_id='вода', code=None, name='вода', normalized_alias='вода')],
        }
        r = await engine.resolve('хлорид натрия, водда, вода')
        self.assertEqual(r.unmatched, ['хлорид натрия'])
        self.assertEqual([m.matched_by for m in r.matched], ['alias'])
        self.assertEqual([f.kind for f in r.fragments], ['unknown', 'possible', 'exact'])

    def test_near_ties_across_different_ids_require_review(self):
        self.assertTrue(rank_candidates('хлорид натрия', [
            dict(ingredient_id='1', normalized_alias='хлорид магния'),
            dict(ingredient_id='2', normalized_alias='хлорид калия'),
        ])[2])

    def test_outside_codes_are_reported_separately(self):
        self.assertEqual(outside_composition_codes('Е536, E509. Следы E160b(ii)', 'E536, E509'),
                         ['E160b(ii)'])


@unittest.skipUnless(all(importlib.util.find_spec(m) for m in
                         ('cv2','numpy','pytesseract','Levenshtein')), 'OCR extras required')
class ExtractionTests(unittest.TestCase):
    def test_additive_inside_ingredient_does_not_end_composition(self):
        from app.services.ocr_engine import extract_composition_block, extract_allergens_block
        for clause in ('соль (содержит антислеживающий агент E536)',
                       'соль $4 4 в ицезая держит антислеживающий агент E536)'):
            raw = f'Состав: молоко, {clause}, вода. Может содержать следы арахиса.'
            self.assertEqual(extract_composition_block(raw), f'молоко, {clause}, вода')
            self.assertNotIn('E536', extract_allergens_block(raw))
            self.assertIn('арахиса', extract_allergens_block(raw))

    def test_section_header_typo_needs_context_and_real_allergens_stay_separate(self):
        from app.services.ocr_engine import extract_composition_block
        raw = 'Сыр. Ростав: вода, соль, ингредиент, E536. Содержит арахис.'
        self.assertEqual(extract_composition_block(raw), 'вода, соль, ингредиент, E536')


class IngredientNameTests(unittest.TestCase):
    def test_supplement_is_additive_idempotent_and_respects_review(self):
        before = dict(ingredients=[dict(id='salt', canonical_name_ru='соль', is_active=True, e_code=None)],
                      ingredient_aliases=[], ingredient_rules=[], ingredient_alias_review=[])
        result = supplement_ingredient_names(before)
        self.assertEqual(result, supplement_ingredient_names(result))
        self.assertEqual(result['ingredient_rules'], [])
        self.assertEqual(len(result['ingredients']), 4)
        self.assertEqual(len(before['ingredients']), 1)
        aliases = {a['normalized_alias']: a['ingredient_id'] for a in result['ingredient_aliases']}
        self.assertEqual(aliases['хлорид натрия'], 'salt')
        self.assertNotEqual(aliases['химозин'], aliases['пепсин'])
        self.assertNotIn('норбиксин', aliases)
        before['ingredient_alias_review'].append(dict(normalized_alias='хлорид натрия'))
        with self.assertRaises(ValueError):
            supplement_ingredient_names(before)
