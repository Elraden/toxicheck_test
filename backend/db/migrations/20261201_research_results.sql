-- Additive research fields; unknown values stay NULL.
ALTER TABLE research.runs ADD COLUMN IF NOT EXISTS aborted_stage text;
ALTER TABLE research.attempts ADD COLUMN IF NOT EXISTS retry_of_run_id uuid REFERENCES research.attempts(id);
ALTER TABLE research.barcode_attempts ADD COLUMN IF NOT EXISTS retry_of_run_id uuid REFERENCES research.barcode_attempts(id);
ALTER TABLE research.barcode_attempts ADD COLUMN IF NOT EXISTS product_found boolean;
ALTER TABLE research.barcode_attempts ADD COLUMN IF NOT EXISTS ingredients_available boolean;
ALTER TABLE research.barcode_attempts ADD COLUMN IF NOT EXISTS ingredients_sufficient boolean;
ALTER TABLE research.barcode_attempts ADD COLUMN IF NOT EXISTS analysis_success boolean;
ALTER TABLE research.satisfaction ADD COLUMN IF NOT EXISTS optional_comment text;
ALTER TABLE research.barcode_attempts ADD COLUMN IF NOT EXISTS app_version text;
ALTER TABLE research.barcode_attempts ADD COLUMN IF NOT EXISTS pipeline_version text;
