-- Run this once in MySQL Workbench after selecting civicresolve_db.
-- Adds the selected PMC administrative ward office to citizen accounts.
USE civicresolve_db;

ALTER TABLE users
ADD COLUMN ward_office VARCHAR(100) NULL;

-- Note: existing accounts remain NULL until their ward office is updated.
-- This list represents the 15 PMC administrative ward offices, not the
-- 41 electoral Prabhags. New registrations must select one in the application.
