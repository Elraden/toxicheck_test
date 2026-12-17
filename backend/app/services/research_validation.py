"""Independent, per-personal-code ground truth for the comparison study."""
from fastapi import HTTPException

from app.services.normalization import E_CODE_RE, normalize_e_code


def personal_review(exclusions, answers):
    """Derive status and positive codes from a complete, explicitly answered snapshot."""
    codes = {item['e_code'] for item in exclusions}
    if answers is None or set(answers) != codes or not codes:
        raise HTTPException(422, 'Выберите ответ для каждой персональной E-добавки.')
    status = 'clarification' if 'unknown' in answers.values() else 'confirmed'
    return status, sorted(code for code, answer in answers.items() if answer == 'present')


def canonical_code(value):
    """Use the catalog's code normalization, without inheriting parent/subtype matches."""
    if not isinstance(value, str) or not E_CODE_RE.fullmatch(value.strip()):
        return None
    return normalize_e_code(value.strip()).upper()


def canonical_set(values):
    return {code for value in values if (code := canonical_code(value)) is not None}


def validation_source(validation):
    if validation.get('personal_e_answers') is not None:
        return 'personal_review'
    if validation.get('revision', 0) > 0 or validation.get('status') not in (None, 'unreviewed') or validation.get('ground_truth_e_codes'):
        return 'legacy'
    return 'unreviewed'


def personal_truth(codes, validation):
    """Return one truth value per snapshot code; None means no reliable pair reference."""
    if validation.get('status') not in ('confirmed', 'clarification'):
        return dict.fromkeys(codes)
    answers = validation.get('personal_e_answers')
    if answers is not None:
        return {code: {'present': True, 'absent': False}.get(answers.get(code)) for code in codes}
    if validation.get('status') != 'confirmed':
        # Legacy clarification did not record which individual codes were uncertain.
        return dict.fromkeys(codes)
    legacy = canonical_set(validation.get('ground_truth_e_codes') or [])
    return {code: canonical_code(code) in legacy for code in codes}
