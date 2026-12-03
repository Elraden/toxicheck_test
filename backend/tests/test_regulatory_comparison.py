import unittest

from app.schemas.ingredients import IngredientRuleOut
from app.services.ingredient_resolver import IngredientResolver


def rule(region, status, *, verification="verified_primary",
         scope="use_as_food_additive", source_code=None, match_policy="exact_only"):
    return IngredientRuleOut(
        id=f"{region}-{status}", rule_type="regulatory_status",
        severity="regulatory", title=status, source_code=source_code,
        conditions={
            "jurisdiction": region, "regulatory_status": status,
            "verification_status": verification, "scope": scope,
            "evaluation": "reference_only" if status == "PERMITTED_WITH_CONDITIONS" else "notice",
            "match_policy": match_policy,
        },
    )


class RegulatoryComparisonTests(unittest.TestCase):
    def evaluate(self, *rules, matched_by="e_code"):
        assessed = IngredientResolver.assess_rules(list(rules), matched_by)
        return IngredientResolver.highest_severity(assessed), assessed

    def test_eu_ban_is_yellow_when_eaeu_permits(self):
        level, assessed = self.evaluate(
            rule("EAEU", "PERMITTED_WITH_CONDITIONS"), rule("EU", "BANNED"))
        self.assertEqual(level, "attention")
        eu = next(r for r in assessed if r.conditions["jurisdiction"] == "EU")
        self.assertEqual(eu.conditions["regulatory_status"], "BANNED")
        self.assertEqual(eu.conditions["jurisdiction_assessment_severity"], "forbidden")
        self.assertIn("REGULATORY_CONFLICT", eu.conditions["warning_reasons"])

    def test_eaeu_ban_has_priority(self):
        level, assessed = self.evaluate(
            rule("EAEU", "BANNED"), rule("EU", "PERMITTED_WITH_CONDITIONS"))
        self.assertEqual(level, "forbidden")
        self.assertTrue(any("REGULATORY_CONFLICT" in r.conditions.get("warning_reasons", [])
                            for r in assessed))

    def test_both_permit(self):
        self.assertEqual(self.evaluate(rule("EAEU", "PERMITTED_WITH_CONDITIONS"),
                                       rule("EU", "PERMITTED_WITH_CONDITIONS"))[0], "neutral")

    def test_both_ban(self):
        self.assertEqual(self.evaluate(rule("EAEU", "BANNED"),
                                       rule("EU", "BANNED"))[0], "forbidden")

    def test_eu_only_is_unknown(self):
        for status in ("BANNED", "PERMITTED_WITH_CONDITIONS"):
            self.assertEqual(self.evaluate(rule("EU", status))[0], "unknown")

    def test_eaeu_only_permission(self):
        self.assertEqual(self.evaluate(rule("EAEU", "PERMITTED_WITH_CONDITIONS"))[0], "neutral")

    def test_unverified_legacy_permission_does_not_trigger_conflict(self):
        level, assessed = self.evaluate(
            rule("EAEU", "PERMITTED_WITH_CONDITIONS", verification="extracted_not_verified"),
            rule("EU", "BANNED"))
        self.assertEqual(level, "neutral")
        self.assertFalse(any(r.conditions.get("warning_reasons") for r in assessed))

    def test_unverified_foreign_ban_does_not_trigger_conflict(self):
        self.assertEqual(self.evaluate(rule("EAEU", "PERMITTED_WITH_CONDITIONS"),
                                       rule("EU", "BANNED", verification="unverified"))[0], "neutral")

    def test_noncomparable_scope(self):
        self.assertEqual(self.evaluate(rule("EAEU", "PERMITTED_WITH_CONDITIONS"),
                                       rule("EU", "BANNED", scope="specific_category"))[0], "neutral")

    def test_transition_is_attention(self):
        self.assertEqual(self.evaluate(rule("EAEU", "PHASE_OUT"),
                                       rule("EU", "BANNED"))[0], "attention")

    def test_legacy_verified_eaeu_source(self):
        self.assertEqual(self.evaluate(rule(None, "PHASE_OUT",
                                           source_code="EEC_COUNCIL_84_2023"))[0], "attention")

    def test_secondary_publication_retains_legacy_warning_and_metadata(self):
        level, assessed = self.evaluate(rule("RU", "BANNED",
                                           verification="verified_official_publication"))
        self.assertEqual(level, "forbidden")
        self.assertEqual(assessed[0].conditions["verification_status"],
                         "verified_official_publication")

    def test_similarity_cannot_establish_exact_only_conflict(self):
        self.assertEqual(self.evaluate(rule("EAEU", "PERMITTED_WITH_CONDITIONS"),
                                       rule("EU", "BANNED"), matched_by="similarity")[0], "neutral")

    def test_eu_not_authorized_conflict(self):
        level, assessed = self.evaluate(
            rule("EAEU", "PERMITTED_WITH_CONDITIONS"), rule("EU", "NOT_AUTHORIZED"))
        self.assertEqual(level, "attention")
        eu = next(r for r in assessed if r.conditions["jurisdiction"] == "EU")
        self.assertEqual(eu.conditions["jurisdiction_assessment_severity"], "forbidden")
        self.assertIn("REGULATORY_CONFLICT", eu.conditions["warning_reasons"])

    def test_eaeu_not_authorized_has_priority(self):
        level, assessed = self.evaluate(
            rule("EAEU", "NOT_AUTHORIZED"), rule("EU", "PERMITTED_WITH_CONDITIONS"))
        self.assertEqual(level, "forbidden")
        self.assertTrue(any("REGULATORY_CONFLICT" in r.conditions.get("warning_reasons", [])
                            for r in assessed))

    def test_eu_not_authorized_alone_is_unknown(self):
        self.assertEqual(self.evaluate(rule("EU", "NOT_AUTHORIZED"))[0], "unknown")

    def test_processing_aid_permission_does_not_imply_additive_permission(self):
        level, assessed = self.evaluate(
            rule("EAEU", "PERMITTED_WITH_CONDITIONS", scope="use_as_processing_aid"),
            rule("EU", "NOT_AUTHORIZED"))
        self.assertFalse(any(r.conditions.get("warning_reasons") for r in assessed))
        self.assertEqual(level, "neutral")

    def test_processing_aid_permission_does_not_override_additive_restriction(self):
        level, assessed = self.evaluate(
            rule("EAEU", "NOT_AUTHORIZED"),
            rule("EAEU", "PERMITTED_WITH_CONDITIONS", scope="use_as_processing_aid"),
            rule("EU", "PERMITTED_WITH_CONDITIONS"))
        self.assertEqual(level, "forbidden")

    def test_no_rules(self):
        self.assertEqual(self.evaluate()[0], "unknown")


if __name__ == "__main__":
    unittest.main()
