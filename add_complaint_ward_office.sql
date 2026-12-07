-- Migration: Add ward_office column to complaints table for Ward-Wise Complaint Management
-- Run once against civicresolve_db

ALTER TABLE complaints
    ADD COLUMN ward_office VARCHAR(100) DEFAULT NULL AFTER location,
    ADD INDEX idx_complaints_ward_office (ward_office);
