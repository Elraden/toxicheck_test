-- Reversible archive: retain all research data and the previous open/closed state.
ALTER TABLE research.studies ADD COLUMN IF NOT EXISTS archived_at timestamptz;
