from datetime import date

from app.schemas.ingredients import IngredientRuleOut


def assess_rule(rule: IngredientRuleOut, *, matched_by: str, today: date | None = None) -> IngredientRuleOut:
    """Separate a regulatory statement from a context-dependent product verdict."""
    today = today or date.today()
    conditions = rule.conditions
    severity = rule.severity
    note = rule.explanation
    if conditions.get("evaluation") == "reference_only" or severity == "regulatory":
        severity = "neutral"
    if conditions.get("match_policy") == "exact_only" and matched_by == "similarity":
        severity = "neutral"
        note = "Недостаточно точное совпадение для применения нормативного статуса."
    elif conditions.get("regulatory_status") in {"BANNED", "NOT_AUTHORIZED"} and conditions.get("evaluation") != "reference_only":
        # Restriction status and the verification of its legal basis are separate.
        severity = "forbidden"
    elif conditions.get("regulatory_status") == "PHASE_OUT":
        transition = conditions.get("transition", {})
        end = transition.get("transition_end")
        severity = "attention"
        if end and today >= date.fromisoformat(end):
            note = ("Переходный период завершен. Проверьте дату изготовления и документы: "
                    "законно выпущенная ранее продукция может обращаться до окончания срока годности. "
                    "Наличие ингредиента само по себе не устанавливает незаконность товара.")
    return rule.model_copy(update={"assessment_severity": severity, "assessment_note": note})


def jurisdiction(rule: IngredientRuleOut) -> str:
    return str(rule.conditions.get("jurisdiction") or "").strip().upper()


def comparable_permission(rule: IngredientRuleOut) -> bool:
    return (
        rule.conditions.get("regulatory_status") in {"PERMITTED", "PERMITTED_WITH_CONDITIONS"}
        and rule.conditions.get("scope") == "use_as_food_additive"
        and rule.assessment_severity == "neutral"
        and rule.conditions.get("verification_status") == "verified_primary"
    )


def assess_comparison(rules: list[IngredientRuleOut]) -> list[IngredientRuleOut]:
    """Keep foreign legal facts, but let EAEU determine the display severity.

    Only verified, comparable general permissions and restrictions create a
    conflict. Category-specific or unverified rules need separate review.
    """
    primary = [r for r in rules if jurisdiction(r) in {"EAEU", "RU"}]
    permitted = any(comparable_permission(r) and jurisdiction(r) == "EAEU" for r in primary)
    prohibited = any(r.assessment_severity == "forbidden" for r in primary)
    result = []
    for rule in rules:
        region = jurisdiction(rule)
        if region != "EU":
            result.append(rule)
            continue
        conditions = dict(rule.conditions)
        conditions["jurisdiction_assessment_severity"] = rule.assessment_severity
        conflict = (
            permitted and not prohibited
            and conditions.get("verification_status") == "verified_primary"
            and conditions.get("regulatory_status") in {"BANNED", "NOT_AUTHORIZED"}
            and conditions.get("scope") == "use_as_food_additive"
            and conditions.get("evaluation") != "reference_only"
            and rule.assessment_severity == "forbidden"
            and any(comparable_permission(p) and jurisdiction(p) == "EAEU" and p.conditions.get("scope") == conditions.get("scope")
                    for p in primary)
        )
        if conflict:
            conditions["warning_reasons"] = ["REGULATORY_CONFLICT"]
        result.append(rule.model_copy(update={
            "conditions": conditions,
            "assessment_severity": "attention" if conflict else "unknown",
            "assessment_note": (
                "Нормативные требования ЕАЭС и ЕС различаются. "
                "Это не доказывает вред или несоответствие конкретного продукта."
                if conflict else rule.assessment_note
            ),
        }))
    return result
