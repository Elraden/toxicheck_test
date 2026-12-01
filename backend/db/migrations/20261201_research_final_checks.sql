-- Persist accepted Barcode result and explicit skipped stages. Existing results remain intact.
ALTER TABLE research.runs ADD COLUMN IF NOT EXISTS selected_barcode_attempt_id uuid;
ALTER TABLE research.runs ADD COLUMN IF NOT EXISTS manual_skipped boolean NOT NULL DEFAULT false;
ALTER TABLE research.runs ADD COLUMN IF NOT EXISTS app_skipped boolean NOT NULL DEFAULT false;
ALTER TABLE research.runs ADD COLUMN IF NOT EXISTS barcode_skipped boolean NOT NULL DEFAULT false;
