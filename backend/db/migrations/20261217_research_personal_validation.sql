-- NULL identifies historical reviews; never convert their full lists into independent answers.
ALTER TABLE research.validations
    ADD COLUMN IF NOT EXISTS personal_e_answers jsonb,
    ADD COLUMN IF NOT EXISTS legacy_ground_truth_e_codes jsonb;
-- No data updates: existing lists and statuses are preserved until explicit re-review.
