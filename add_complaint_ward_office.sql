ALTER TABLE complaints
    ADD COLUMN ward_office VARCHAR(100) DEFAULT NULL AFTER location,
    ADD INDEX idx_complaints_ward_office (ward_office);
