-- New research assignments do not select a product before invitation.
ALTER TABLE research.assignments ALTER COLUMN case_id DROP NOT NULL;
