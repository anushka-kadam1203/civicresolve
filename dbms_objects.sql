DROP TRIGGER IF EXISTS trg_check_assignment_ward_before_insert;
DROP TRIGGER IF EXISTS trg_sync_assignment_on_complaint_resolve;
DROP TRIGGER IF EXISTS trg_prevent_last_admin_delete;
DROP PROCEDURE IF EXISTS sp_get_ward_summary;
DROP PROCEDURE IF EXISTS sp_get_officer_workload;
DROP VIEW IF EXISTS vw_complaint_overview;
DROP VIEW IF EXISTS vw_ward_statistics;
DROP FUNCTION IF EXISTS fn_sla_hours;
DROP FUNCTION IF EXISTS fn_complaint_resolution_hours;

DELIMITER //

CREATE FUNCTION fn_sla_hours(p_priority VARCHAR(20))
RETURNS INT
DETERMINISTIC
NO SQL
BEGIN
    RETURN CASE UPPER(COALESCE(p_priority, 'MEDIUM'))
        WHEN 'CRITICAL' THEN 2
        WHEN 'HIGH' THEN 12
        WHEN 'MEDIUM' THEN 48
        WHEN 'LOW' THEN 168
        ELSE 48
    END;
END//

CREATE FUNCTION fn_complaint_resolution_hours(p_complaint_id INT)
RETURNS DECIMAL(10,1)
READS SQL DATA
BEGIN
    DECLARE v_created TIMESTAMP;
    DECLARE v_resolved TIMESTAMP;

    SELECT created_at INTO v_created
    FROM complaints
    WHERE complaint_id = p_complaint_id
    LIMIT 1;

    IF v_created IS NULL THEN
        RETURN NULL;
    END IF;

    SELECT MAX(changed_at) INTO v_resolved
    FROM complaint_status_history
    WHERE complaint_id = p_complaint_id AND new_status = 'Resolved';

    RETURN ROUND(TIMESTAMPDIFF(MINUTE, v_created, COALESCE(v_resolved, NOW())) / 60.0, 1);
END//

CREATE TRIGGER trg_check_assignment_ward_before_insert
BEFORE INSERT ON complaint_assignments
FOR EACH ROW
BEGIN
    DECLARE v_comp_ward VARCHAR(100);
    DECLARE v_off_role VARCHAR(20);
    DECLARE v_off_ward VARCHAR(100);

    SELECT ward_office INTO v_comp_ward
    FROM complaints
    WHERE complaint_id = NEW.complaint_id
    LIMIT 1;

    SELECT role, ward_office INTO v_off_role, v_off_ward
    FROM users
    WHERE user_id = NEW.officer_id
    LIMIT 1;

    IF v_off_role IS NULL OR v_off_role <> 'officer' THEN
        SIGNAL SQLSTATE '45000'
            SET MESSAGE_TEXT = 'Assignment rejected: target user must have officer role.';
    END IF;

    IF v_off_ward IS NULL OR v_off_ward = '' THEN
        SIGNAL SQLSTATE '45000'
            SET MESSAGE_TEXT = 'Assignment rejected: officer has no assigned ward.';
    END IF;

    IF v_comp_ward IS NOT NULL AND v_comp_ward <> '' AND v_off_ward <> v_comp_ward THEN
        SIGNAL SQLSTATE '45000'
            SET MESSAGE_TEXT = 'Assignment rejected: officer ward does not match complaint ward office.';
    END IF;
END//

CREATE TRIGGER trg_sync_assignment_on_complaint_resolve
AFTER UPDATE ON complaints
FOR EACH ROW
BEGIN
    IF NEW.status = 'Resolved' AND OLD.status <> 'Resolved' THEN
        UPDATE complaint_assignments
        SET assignment_status = 'Completed'
        WHERE complaint_id = NEW.complaint_id
          AND assignment_status <> 'Completed';
    END IF;
END//

CREATE TRIGGER trg_prevent_last_admin_delete
BEFORE DELETE ON users
FOR EACH ROW
BEGIN
    IF OLD.role = 'admin' THEN
        SIGNAL SQLSTATE '45000'
            SET MESSAGE_TEXT = 'Cannot delete the sole system Admin account.';
    END IF;
END//

CREATE PROCEDURE sp_get_ward_summary(IN p_ward_office VARCHAR(100))
BEGIN
    SELECT
        c.ward_office,
        COUNT(*) AS total_complaints,
        SUM(CASE WHEN c.status NOT IN ('Resolved', 'Rejected') THEN 1 ELSE 0 END) AS open_complaints,
        SUM(CASE WHEN c.status = 'Resolved' THEN 1 ELSE 0 END) AS resolved_complaints,
        SUM(CASE WHEN c.priority = 'Critical' THEN 1 ELSE 0 END) AS critical_complaints,
        SUM(CASE WHEN c.priority = 'High' THEN 1 ELSE 0 END) AS high_complaints,
        ROUND(AVG(CASE WHEN c.status = 'Resolved' THEN fn_complaint_resolution_hours(c.complaint_id) ELSE NULL END), 1) AS avg_resolution_hours,
        (
            SELECT COUNT(*)
            FROM users u
            WHERE u.role = 'officer' AND u.ward_office = c.ward_office
        ) AS assigned_officers
    FROM complaints c
    WHERE (p_ward_office IS NULL OR p_ward_office = '' OR LOWER(p_ward_office) = 'all' OR c.ward_office = p_ward_office)
    GROUP BY c.ward_office
    ORDER BY total_complaints DESC;
END//

CREATE PROCEDURE sp_get_officer_workload(IN p_ward_office VARCHAR(100))
BEGIN
    SELECT
        u.user_id,
        u.full_name,
        u.email,
        u.ward_office,
        SUM(CASE WHEN ca.assignment_id IS NOT NULL AND c.status NOT IN ('Resolved', 'Rejected') THEN 1 ELSE 0 END) AS active_assignments,
        SUM(CASE WHEN ca.assignment_id IS NOT NULL AND c.status = 'Resolved' THEN 1 ELSE 0 END) AS completed_assignments,
        (
            SELECT COUNT(*)
            FROM complaints cw
            WHERE cw.ward_office = u.ward_office AND cw.status NOT IN ('Resolved', 'Rejected')
        ) AS ward_open_complaints
    FROM users u
    LEFT JOIN complaint_assignments ca
        ON ca.officer_id = u.user_id
       AND ca.assignment_id = (
           SELECT MAX(ca2.assignment_id)
           FROM complaint_assignments ca2
           WHERE ca2.complaint_id = ca.complaint_id
       )
    LEFT JOIN complaints c ON c.complaint_id = ca.complaint_id
    WHERE u.role = 'officer'
      AND (p_ward_office IS NULL OR p_ward_office = '' OR LOWER(p_ward_office) = 'all' OR u.ward_office = p_ward_office)
    GROUP BY u.user_id, u.full_name, u.email, u.ward_office
    ORDER BY u.full_name ASC;
END//

DELIMITER ;

CREATE VIEW vw_complaint_overview AS
SELECT
    c.complaint_id,
    c.user_id AS citizen_id,
    cit.full_name AS citizen_name,
    cit.email AS citizen_email,
    c.title,
    c.category,
    c.location,
    c.ward_office,
    c.priority,
    c.status,
    fn_sla_hours(c.priority) AS sla_target_hours,
    fn_complaint_resolution_hours(c.complaint_id) AS elapsed_hours,
    ai.priority_score,
    ai.predicted_priority,
    ca.officer_id AS assigned_officer_id,
    off_u.full_name AS assigned_officer_name,
    d.department_name AS assigned_department_name,
    ca.assignment_status,
    c.created_at,
    c.updated_at
FROM complaints c
LEFT JOIN users cit ON c.user_id = cit.user_id
LEFT JOIN ai_priority_assessments ai ON ai.assessment_id = (
    SELECT MAX(ai2.assessment_id) FROM ai_priority_assessments ai2 WHERE ai2.complaint_id = c.complaint_id
)
LEFT JOIN complaint_assignments ca ON ca.assignment_id = (
    SELECT MAX(ca2.assignment_id) FROM complaint_assignments ca2 WHERE ca2.complaint_id = c.complaint_id
)
LEFT JOIN users off_u ON ca.officer_id = off_u.user_id
LEFT JOIN departments d ON ca.department_id = d.department_id;

CREATE VIEW vw_ward_statistics AS
SELECT
    c.ward_office,
    COUNT(*) AS total_complaints,
    SUM(CASE WHEN c.status NOT IN ('Resolved', 'Rejected') THEN 1 ELSE 0 END) AS pending_complaints,
    SUM(CASE WHEN c.status = 'Resolved' THEN 1 ELSE 0 END) AS resolved_complaints,
    SUM(CASE WHEN c.priority = 'Critical' THEN 1 ELSE 0 END) AS critical_complaints,
    SUM(CASE WHEN c.priority = 'High' THEN 1 ELSE 0 END) AS high_complaints,
    (
        SELECT COUNT(*)
        FROM users u
        WHERE u.role = 'officer' AND u.ward_office = c.ward_office
    ) AS officer_count
FROM complaints c
GROUP BY c.ward_office;
