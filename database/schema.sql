-- PetLinker PostgreSQL schema
CREATE EXTENSION IF NOT EXISTS citext;

DO $$ BEGIN
    CREATE TYPE user_role AS ENUM ('adopter', 'admin');
EXCEPTION WHEN duplicate_object THEN NULL; END $$;
DO $$ BEGIN
    CREATE TYPE pet_status AS ENUM ('available', 'pending', 'adopted', 'inactive');
EXCEPTION WHEN duplicate_object THEN NULL; END $$;
DO $$ BEGIN
    CREATE TYPE application_status AS ENUM ('pending', 'approved', 'rejected', 'withdrawn');
EXCEPTION WHEN duplicate_object THEN NULL; END $$;

CREATE TABLE IF NOT EXISTS users (
    id BIGSERIAL PRIMARY KEY,
    full_name VARCHAR(120) NOT NULL,
    email CITEXT NOT NULL UNIQUE,
    password_hash TEXT NOT NULL,
    phone VARCHAR(30),
    role user_role NOT NULL DEFAULT 'adopter',
    created_at TIMESTAMPTZ NOT NULL DEFAULT now(),
    updated_at TIMESTAMPTZ NOT NULL DEFAULT now()
);

CREATE TABLE IF NOT EXISTS pet_categories (
    id SMALLSERIAL PRIMARY KEY,
    name VARCHAR(60) NOT NULL UNIQUE,
    description TEXT
);

CREATE TABLE IF NOT EXISTS breeds (
    id SERIAL PRIMARY KEY,
    name VARCHAR(80) NOT NULL,
    species VARCHAR(30) NOT NULL CHECK (species IN ('dog', 'cat', 'rabbit', 'bird', 'other')),
    UNIQUE (name, species)
);

CREATE TABLE IF NOT EXISTS shelters (
    id BIGSERIAL PRIMARY KEY,
    name VARCHAR(120) NOT NULL,
    city VARCHAR(80) NOT NULL,
    state VARCHAR(80) NOT NULL,
    email CITEXT UNIQUE,
    phone VARCHAR(30),
    description TEXT,
    created_at TIMESTAMPTZ NOT NULL DEFAULT now()
);

CREATE TABLE IF NOT EXISTS pets (
    id BIGSERIAL PRIMARY KEY,
    name VARCHAR(80) NOT NULL,
    species VARCHAR(30) NOT NULL CHECK (species IN ('dog', 'cat', 'rabbit', 'bird', 'other')),
    breed_id INTEGER REFERENCES breeds(id) ON DELETE SET NULL,
    category_id SMALLINT NOT NULL REFERENCES pet_categories(id) ON DELETE RESTRICT,
    shelter_id BIGINT NOT NULL REFERENCES shelters(id) ON DELETE RESTRICT,
    sex VARCHAR(20) NOT NULL CHECK (sex IN ('female', 'male', 'unknown')),
    age_months INTEGER NOT NULL CHECK (age_months BETWEEN 0 AND 360),
    description TEXT NOT NULL,
    image_url TEXT,
    status pet_status NOT NULL DEFAULT 'available',
    created_at TIMESTAMPTZ NOT NULL DEFAULT now(),
    updated_at TIMESTAMPTZ NOT NULL DEFAULT now(),
    adopted_at TIMESTAMPTZ
);

CREATE TABLE IF NOT EXISTS adoption_applications (
    id BIGSERIAL PRIMARY KEY,
    pet_id BIGINT NOT NULL REFERENCES pets(id) ON DELETE RESTRICT,
    applicant_id BIGINT NOT NULL REFERENCES users(id) ON DELETE CASCADE,
    status application_status NOT NULL DEFAULT 'pending',
    message TEXT NOT NULL CHECK (length(trim(message)) >= 20),
    submitted_at TIMESTAMPTZ NOT NULL DEFAULT now(),
    reviewed_at TIMESTAMPTZ,
    reviewed_by BIGINT REFERENCES users(id) ON DELETE SET NULL,
    UNIQUE (pet_id, applicant_id)
);

CREATE TABLE IF NOT EXISTS adoption_history (
    id BIGSERIAL PRIMARY KEY,
    application_id BIGINT NOT NULL UNIQUE REFERENCES adoption_applications(id) ON DELETE RESTRICT,
    pet_id BIGINT NOT NULL REFERENCES pets(id) ON DELETE RESTRICT,
    adopter_id BIGINT NOT NULL REFERENCES users(id) ON DELETE RESTRICT,
    shelter_id BIGINT NOT NULL REFERENCES shelters(id) ON DELETE RESTRICT,
    adopted_at TIMESTAMPTZ NOT NULL DEFAULT now()
);

CREATE INDEX IF NOT EXISTS idx_pets_available ON pets(status, created_at DESC) WHERE status = 'available';
CREATE INDEX IF NOT EXISTS idx_pets_filters ON pets(species, sex, category_id, shelter_id, breed_id);
CREATE INDEX IF NOT EXISTS idx_applications_status ON adoption_applications(status, submitted_at DESC);
CREATE INDEX IF NOT EXISTS idx_applications_pet ON adoption_applications(pet_id);
CREATE INDEX IF NOT EXISTS idx_applications_applicant ON adoption_applications(applicant_id);
CREATE INDEX IF NOT EXISTS idx_history_adopted_at ON adoption_history(adopted_at DESC);

CREATE OR REPLACE FUNCTION set_updated_at() RETURNS TRIGGER LANGUAGE plpgsql AS $$
BEGIN NEW.updated_at = now(); RETURN NEW; END; $$;

DROP TRIGGER IF EXISTS users_set_updated_at ON users;
CREATE TRIGGER users_set_updated_at BEFORE UPDATE ON users FOR EACH ROW EXECUTE FUNCTION set_updated_at();
DROP TRIGGER IF EXISTS pets_set_updated_at ON pets;
CREATE TRIGGER pets_set_updated_at BEFORE UPDATE ON pets FOR EACH ROW EXECUTE FUNCTION set_updated_at();

CREATE OR REPLACE FUNCTION protect_adopted_pet() RETURNS TRIGGER LANGUAGE plpgsql AS $$
BEGIN
    IF OLD.status = 'adopted' AND NEW.status <> 'adopted' THEN
        RAISE EXCEPTION 'An adopted pet cannot become available again without an explicit recovery process';
    END IF;
    RETURN NEW;
END; $$;

DROP TRIGGER IF EXISTS pets_protect_adopted ON pets;
CREATE TRIGGER pets_protect_adopted BEFORE UPDATE ON pets FOR EACH ROW EXECUTE FUNCTION protect_adopted_pet();

CREATE OR REPLACE FUNCTION available_pet_count(p_shelter_id BIGINT)
RETURNS BIGINT LANGUAGE SQL STABLE AS $$
    SELECT count(*) FROM pets WHERE shelter_id = p_shelter_id AND status = 'available';
$$;

CREATE OR REPLACE VIEW available_pet_directory AS
SELECT p.id, p.name, p.species, p.sex, p.age_months, p.description, p.image_url,
       b.name AS breed, c.name AS category, s.name AS shelter, s.city, s.state,
       p.created_at
FROM pets p
LEFT JOIN breeds b ON b.id = p.breed_id
JOIN pet_categories c ON c.id = p.category_id
JOIN shelters s ON s.id = p.shelter_id
WHERE p.status = 'available';

CREATE OR REPLACE VIEW shelter_adoption_leaderboard AS
SELECT s.id AS shelter_id, s.name AS shelter_name,
       count(h.id)::BIGINT AS successful_adoptions,
       dense_rank() OVER (ORDER BY count(h.id) DESC) AS adoption_rank
FROM shelters s
LEFT JOIN adoption_history h ON h.shelter_id = s.id
GROUP BY s.id, s.name;

