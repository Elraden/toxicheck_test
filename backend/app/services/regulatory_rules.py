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


# Older EAEU rules have a NULL jurisdiction in the catalog. Recognize only
# these known primary legal sources, rather than assuming NULL means EAEU.
EAEU_SOURCE_CODES = {"TR_TS_029_2012", "TR_TS_022_2011", "EEC_COUNCIL_84_2023", "EEC_BOARD_8_2024"}
PERMISSIONS = {"PERMITTED", "PERMITTED_WITH_CONDITIONS"}
PROHIBITIONS = {"BANNED", "NOT_AUTHORIZED"}


def jurisdiction(rule: IngredientRuleOut) -> str:
    region = str(rule.conditions.get("jurisdiction") or "").strip().upper()
    if not region and rule.source_code in EAEU_SOURCE_CODES:
        return "EAEU"
    return region


def verified(rule: IngredientRuleOut) -> bool:
    return rule.conditions.get("verification_status") == "verified_primary"


def comparable_permission(rule: IngredientRuleOut) -> bool:
    return (
        verified(rule)
        and rule.conditions.get("regulatory_status") in PERMISSIONS
        and rule.conditions.get("scope") == "use_as_food_additive"
        and rule.assessment_severity == "neutral"
    )


def comparable_prohibition(rule: IngredientRuleOut) -> bool:
    return (
        verified(rule)
        and rule.conditions.get("regulatory_status") in PROHIBITIONS
        and rule.conditions.get("scope") == "use_as_food_additive"
        and rule.conditions.get("evaluation") != "reference_only"
        and rule.assessment_severity == "forbidden"
    )


def assess_comparison(
    rules: list[IngredientRuleOut], *, matched_by: str
) -> list[IngredientRuleOut]:
    """Compare confirmed additive permissions without changing legacy local verdicts."""
    def applicable(rule: IngredientRuleOut) -> bool:
        return verified(rule) and not (
            matched_by == "similarity" and rule.conditions.get("match_policy") == "exact_only"
        )

    primary = [
        r for r in rules if jurisdiction(r) == "EAEU" and applicable(r)
    ]
    permitted = any(comparable_permission(r) for r in primary)
    prohibited = any(
        r.assessment_severity == "forbidden"
        for r in rules if jurisdiction(r) in {"", "RU", "EAEU"}
    )
    general_prohibition = any(comparable_prohibition(r) for r in primary)
    result = []
    for rule in rules:
        if rule.rule_type != "regulatory_status":
            result.append(rule)
            continue
        region = jurisdiction(rule)
        conditions = dict(rule.conditions)
        conditions["jurisdiction_assessment_severity"] = rule.assessment_severity
        conditions["resolved_jurisdiction"] = region or None
        severity = "unknown"
        note = rule.assessment_note
        if region in {"", "RU", "EAEU"}:
            # Preserve legacy local assessments until the primary-source audit is complete.
            # Verification metadata remains unchanged; legacy severity is not legal proof.
            severity = rule.assessment_severity or "unknown"
        elif region == "EU" and applicable(rule):
            forward = permitted and not prohibited and comparable_prohibition(rule)
            reverse = general_prohibition and comparable_permission(rule)
            if forward or reverse:
                conditions["warning_reasons"] = ["REGULATORY_CONFLICT"]
                note = (
                    "Нормативные требования ЕАЭС и ЕС различаются. "
                    "Это не доказывает вред или несоответствие конкретного продукта."
                )
            if forward:
                severity = "attention"
        elif not applicable(rule):
            note = "Нормативное основание или точность совпадения требуют подтверждения."
        result.append(rule.model_copy(update={
            "conditions": conditions,
            "assessment_severity": severity,
            "assessment_note": note,
        }))
    return result
