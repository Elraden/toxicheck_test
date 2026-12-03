import type { IngredientDetail, IngredientRule } from './backendApi';

export function alternativeNames(ingredient: IngredientDetail): string[] {
  const normalize = (value: string) => value.normalize('NFKC').toLocaleLowerCase('ru')
    .replace(/ё/g, 'е').replace(/[^\p{L}\p{N}]+/gu, ' ').trim();
  const codeKey = (value: string) => normalize(value).replace(/^е(?=\s*\d)/u, 'e').replace(/\s/g, '');
  const code = ingredient.code ? codeKey(ingredient.code) : null;
  const seen = new Set([ingredient.name, ingredient.name_en || ''].map(normalize));
  return ingredient.aliases.filter(alias => {
    const key = normalize(alias);
    if (!key || seen.has(key) || (code && codeKey(alias) === code)) return false;
    seen.add(key);
    return true;
  });
}

function baseRulePresentation(rule: IngredientRule) {
  const needsReview = Boolean(rule.conditions.primary_basis_required ||
    rule.conditions.production_ready === false ||
    rule.conditions.verification_status !== 'verified_primary');

  switch (rule.conditions.regulatory_status) {
    case 'PERMITTED_WITH_CONDITIONS':
      return { title: 'Применение с условиями',
        summary: 'Разрешение на применение зависит от вида продукта и количества добавки.', needsReview };
    case 'NOT_AUTHORIZED':
      return { title: needsReview ? 'Сведения об отсутствии разрешения' : 'Не разрешено',
        summary: needsReview ? 'Отсутствие разрешения требует подтверждения.' :
          'В указанной области применения нормативное разрешение отсутствует.', needsReview };
    case 'BANNED':
      return { title: needsReview ? 'Сведения о запрете' : 'Запрет применения',
        summary: needsReview ? 'Информация о запрете требует подтверждения.' :
          'В указанном документе применение добавки запрещено.', needsReview };
    case 'PHASE_OUT':
      return { title: 'Изменение условий применения',
        summary: 'Важны дата выпуска и переходные условия. Ранее выпущенные продукты могут оставаться в продаже.', needsReview };
    default:
      return { title: rule.title, summary: rule.assessment_note || rule.explanation, needsReview };
  }
}

export function rulePresentation(rule: IngredientRule) {
  const base = baseRulePresentation(rule);
  const region = (rule.conditions.resolved_jurisdiction || rule.conditions.jurisdiction || '').trim().toUpperCase();
  const jurisdiction = ({ EAEU: 'ЕАЭС', EU: 'ЕС', RU: 'Россия' } as Record<string, string>)[region] || region;
  const scope = rule.conditions.scope;
  const scopeLabel = scope === 'use_as_food_additive' ? 'Пищевая добавка' :
    scope === 'use_as_processing_aid' ? 'Технологическое вспомогательное средство' : '';
  const conflict = rule.conditions.warning_reasons?.includes('REGULATORY_CONFLICT') ?? false;
  return {
    ...base,
    title: jurisdiction ? jurisdiction + ' — ' + base.title : base.title,
    summary: scope === 'use_as_processing_aid' && rule.conditions.regulatory_status === 'PERMITTED_WITH_CONDITIONS'
      ? rule.explanation || 'Разрешение относится только к технологическому применению.' : base.summary,
    scopeLabel,
    conflict,
    foreign: region === 'EU',
  };
}

export function documentLabel(value: string | null | undefined): string {
  return (value || '').replace(/\bTR_TS_(\d{3})_(\d{4})\b/g, 'ТР ТС $1/$2');
}

export function sourceUrl(value: string | null | undefined): string | undefined {
  try {
    const url = new URL(value || '');
    return ['https:', 'http:'].includes(url.protocol) ? url.href : undefined;
  } catch { return undefined; }
}
