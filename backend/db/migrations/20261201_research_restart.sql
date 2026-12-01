-- Pilot restarts retain the old run and its dependants outside normal research results.
CREATE TABLE IF NOT EXISTS research.superseded_runs (
 run_id uuid PRIMARY KEY REFERENCES research.runs(id),
 assignment_id uuid NOT NULL REFERENCES research.assignments(id),
 archived_at timestamptz NOT NULL DEFAULT now(),
 satisfaction jsonb
);
