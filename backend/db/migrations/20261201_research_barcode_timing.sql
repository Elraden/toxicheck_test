-- New timing semantics are stored separately; legacy measurements remain untouched.
ALTER TABLE research.barcode_attempts ADD COLUMN IF NOT EXISTS client_detection_ms bigint CHECK(client_detection_ms>=0);
ALTER TABLE research.barcode_attempts ADD COLUMN IF NOT EXISTS app_e2e_ms bigint CHECK(app_e2e_ms>=0);
ALTER TABLE research.barcode_attempts ADD COLUMN IF NOT EXISTS failure_response_ms bigint CHECK(failure_response_ms>=0);
