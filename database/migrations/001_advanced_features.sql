-- PetLinker advanced DBMS migration 001
-- Safe to run more than once. It extends existing tables without resetting data.

ALTER TYPE application_status ADD VALUE IF NOT EXISTS 'under_review';

CREATE EXTENSION IF NOT EXISTS pg_trgm;

CREATE TABLE IF NOT EXISTS favourites (
    user_id BIGINT NOT NULL REFERENCES users(id) ON DELETE CASCADE,
    pet_id BIGINT NOT NULL REFERENCES pets(id) ON DELETE CASCADE,
    created_at TIMESTAMPTZ NOT NULL DEFAULT now(),
    PRIMARY KEY (user_id, pet_id)
);

CREATE TABLE IF NOT EXISTS application_status_history (
    id BIGSERIAL PRIMARY KEY,
    application_id BIGINT NOT NULL REFERENCES adoption_applications(id) ON DELETE RESTRICT,
    from_status application_status,
    to_status application_status NOT NULL,
    changed_by BIGINT REFERENCES users(id) ON DELETE SET NULL,
    note TEXT,
    changed_at TIMESTAMPTZ NOT NULL DEFAULT now()
);

CREATE TABLE IF NOT EXISTS admin_action_audit (
    id BIGSERIAL PRIMARY KEY,
    admin_id BIGINT REFERENCES users(id) ON DELETE SET NULL,
    action VARCHAR(80) NOT NULL,
    entity_type VARCHAR(80) NOT NULL,
    entity_id BIGINT,
    details JSONB NOT NULL DEFAULT '{}'::jsonb,
    created_at TIMESTAMPTZ NOT NULL DEFAULT now()
);

ALTER TABLE adoption_applications
    DROP CONSTRAINT IF EXISTS adoption_applications_pet_id_applicant_id_key;

CREATE UNIQUE INDEX IF NOT EXISTS uq_active_application_per_user_pet
    ON adoption_applications(applicant_id, pet_id)
    WHERE status IN ('pending', 'under_review');

CREATE INDEX IF NOT EXISTS idx_favourites_user ON favourites(user_id, created_at DESC);
CREATE INDEX IF NOT EXISTS idx_favourites_pet ON favourites(pet_id, created_at DESC);
CREATE INDEX IF NOT EXISTS idx_applications_date ON adoption_applications(submitted_at DESC);
CREATE INDEX IF NOT EXISTS idx_applications_active ON adoption_applications(pet_id, status, submitted_at DESC)
    WHERE status IN ('pending', 'under_review');
CREATE INDEX IF NOT EXISTS idx_pets_name_trgm ON pets USING gin (name gin_trgm_ops);
CREATE INDEX IF NOT EXISTS idx_pets_description_trgm ON pets USING gin (description gin_trgm_ops);

CREATE OR REPLACE FUNCTION validate_application_status_transition()
RETURNS TRIGGER LANGUAGE plpgsql AS $$
BEGIN
    IF OLD.status = NEW.status THEN
        RETURN NEW;
    END IF;

    IF OLD.status::text = 'pending' AND NEW.status::text IN ('under_review', 'approved', 'rejected', 'withdrawn') THEN
        RETURN NEW;
    END IF;
    IF OLD.status::text = 'under_review' AND NEW.status::text IN ('approved', 'rejected', 'withdrawn') THEN
        RETURN NEW;
    END IF;

    RAISE EXCEPTION 'Invalid application status transition: % -> %', OLD.status, NEW.status;
END; $$;

DROP TRIGGER IF EXISTS applications_validate_status ON adoption_applications;
CREATE TRIGGER applications_validate_status
BEFORE UPDATE OF status ON adoption_applications
FOR EACH ROW EXECUTE FUNCTION validate_application_status_transition();

CREATE OR REPLACE FUNCTION record_application_status_change()
RETURNS TRIGGER LANGUAGE plpgsql AS $$
BEGIN
    IF TG_OP = 'INSERT' OR OLD.status IS DISTINCT FROM NEW.status THEN
        INSERT INTO application_status_history(application_id, from_status, to_status, changed_by, note)
        VALUES (NEW.id, CASE WHEN TG_OP = 'INSERT' THEN NULL ELSE OLD.status END, NEW.status, NEW.reviewed_by,
                CASE WHEN TG_OP = 'INSERT' THEN 'Application submitted' ELSE NULL END);
    END IF;
    RETURN NEW;
END; $$;

DROP TRIGGER IF EXISTS applications_record_status_change ON adoption_applications;
CREATE TRIGGER applications_record_status_change
AFTER INSERT OR UPDATE OF status ON adoption_applications
FOR EACH ROW EXECUTE FUNCTION record_application_status_change();

CREATE OR REPLACE FUNCTION protect_immutable_audit_records()
RETURNS TRIGGER LANGUAGE plpgsql AS $$
BEGIN
    RAISE EXCEPTION 'Historical audit records cannot be changed';
END; $$;

DROP TRIGGER IF EXISTS status_history_immutable ON application_status_history;
CREATE TRIGGER status_history_immutable
BEFORE UPDATE OR DELETE ON application_status_history
FOR EACH ROW EXECUTE FUNCTION protect_immutable_audit_records();

DROP TRIGGER IF EXISTS adoption_history_immutable ON adoption_history;
CREATE TRIGGER adoption_history_immutable
BEFORE UPDATE OR DELETE ON adoption_history
FOR EACH ROW EXECUTE FUNCTION protect_immutable_audit_records();

DROP TRIGGER IF EXISTS admin_audit_immutable ON admin_action_audit;
CREATE TRIGGER admin_audit_immutable
BEFORE UPDATE OR DELETE ON admin_action_audit
FOR EACH ROW EXECUTE FUNCTION protect_immutable_audit_records();

CREATE OR REPLACE VIEW pet_discovery AS
SELECT p.id, p.name, p.species, p.sex, p.age_months, p.description, p.image_url, p.status, p.created_at,
       p.shelter_id, s.name AS shelter, s.city, s.state,
       p.breed_id, COALESCE(b.name, 'Unknown') AS breed,
       p.category_id, c.name AS category,
       COUNT(DISTINCT a.id)::BIGINT AS application_count,
       COUNT(DISTINCT f.user_id)::BIGINT AS favourite_count
FROM pets p
LEFT JOIN breeds b ON b.id = p.breed_id
JOIN pet_categories c ON c.id = p.category_id
JOIN shelters s ON s.id = p.shelter_id
LEFT JOIN adoption_applications a ON a.pet_id = p.id
LEFT JOIN favourites f ON f.pet_id = p.id
GROUP BY p.id, s.id, s.name, s.city, s.state, b.id, b.name, c.id, c.name;

CREATE OR REPLACE VIEW shelter_statistics AS
SELECT s.id AS shelter_id, s.name AS shelter_name, s.city, s.state,
       COUNT(DISTINCT p.id)::BIGINT AS total_pets,
       COUNT(DISTINCT p.id) FILTER (WHERE p.status = 'available')::BIGINT AS available_pets,
       COUNT(DISTINCT h.id)::BIGINT AS successful_adoptions,
       COALESCE(ROUND(100.0 * COUNT(DISTINCT h.id) / NULLIF(COUNT(DISTINCT p.id), 0), 2), 0)::NUMERIC(6,2) AS adoption_rate
FROM shelters s
LEFT JOIN pets p ON p.shelter_id = s.id
LEFT JOIN adoption_history h ON h.shelter_id = s.id
GROUP BY s.id, s.name, s.city, s.state;

CREATE OR REPLACE VIEW application_timeline AS
SELECT h.id AS event_id, h.application_id, 'status_change'::TEXT AS event_type,
       h.from_status::TEXT, h.to_status::TEXT, h.changed_at, h.changed_by, h.note
FROM application_status_history h
UNION ALL
SELECT a.id * -1 AS event_id, a.id AS application_id, 'submitted'::TEXT AS event_type,
       NULL::TEXT, a.status::TEXT, a.submitted_at, a.applicant_id, 'Application submitted'::TEXT
FROM adoption_applications a
WHERE NOT EXISTS (
    SELECT 1 FROM application_status_history h
    WHERE h.application_id = a.id AND h.from_status IS NULL
);

CREATE OR REPLACE FUNCTION shelter_adoption_success_rate(p_shelter_id BIGINT)
RETURNS NUMERIC(6,2) LANGUAGE SQL STABLE AS $$
    SELECT COALESCE(ROUND(100.0 * COUNT(h.id) / NULLIF(COUNT(DISTINCT p.id), 0), 2), 0)::NUMERIC(6,2)
    FROM pets p
    LEFT JOIN adoption_history h ON h.pet_id = p.id
    WHERE p.shelter_id = p_shelter_id;
$$;
