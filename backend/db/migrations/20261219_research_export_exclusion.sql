-- Export selection is independent of experimental data and validation status.
ALTER TABLE research.runs
    ADD COLUMN IF NOT EXISTS export_excluded boolean NOT NULL DEFAULT false,
    ADD COLUMN IF NOT EXISTS export_exclusion_reason text NOT NULL DEFAULT '';
