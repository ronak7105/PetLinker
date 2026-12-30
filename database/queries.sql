-- PetLinker SQL interview workbook. Every query is executable PostgreSQL.

-- 1. Available pets with breed and shelter (LEFT + INNER joins).
SELECT p.id, p.name, COALESCE(b.name, 'Unknown') AS breed, s.name AS shelter,
       s.city, s.state, p.age_months
FROM pets p
LEFT JOIN breeds b ON b.id = p.breed_id
INNER JOIN shelters s ON s.id = p.shelter_id
WHERE p.status = 'available'
ORDER BY p.created_at DESC
LIMIT 20;

-- 2. Users who have submitted applications.
SELECT DISTINCT u.id, u.full_name, u.email
FROM users u INNER JOIN adoption_applications a ON a.applicant_id = u.id
ORDER BY u.full_name;

-- 3. Users who have never submitted an application (NOT EXISTS).
SELECT u.id, u.full_name, u.email
FROM users u
WHERE u.role = 'adopter'
  AND NOT EXISTS (SELECT 1 FROM adoption_applications a WHERE a.applicant_id = u.id);

-- 4. Most popular breeds by application count (GROUP BY + HAVING).
SELECT b.name AS breed, count(a.id) AS application_count
FROM breeds b
JOIN pets p ON p.breed_id = b.id
LEFT JOIN adoption_applications a ON a.pet_id = p.id
GROUP BY b.id, b.name
HAVING count(a.id) > 0
ORDER BY application_count DESC;

-- 5. Shelters with the highest number of available pets.
SELECT s.name, count(p.id) AS available_pets
FROM shelters s LEFT JOIN pets p ON p.shelter_id = s.id AND p.status = 'available'
GROUP BY s.id, s.name ORDER BY available_pets DESC, s.name;

-- 6. Adoption statistics grouped by breed, category and shelter.
SELECT COALESCE(b.name, 'Unknown') AS breed, c.name AS category, s.name AS shelter,
       count(h.id) AS successful_adoptions, avg(p.age_months)::numeric(10,2) AS avg_age_months,
       min(p.age_months) AS youngest_months, max(p.age_months) AS oldest_months
FROM adoption_history h
JOIN pets p ON p.id = h.pet_id
LEFT JOIN breeds b ON b.id = p.breed_id
JOIN pet_categories c ON c.id = p.category_id
JOIN shelters s ON s.id = h.shelter_id
GROUP BY b.name, c.name, s.name ORDER BY successful_adoptions DESC;

-- 7. Pending applications with complete applicant and pet details.
SELECT a.id, a.submitted_at, u.full_name AS applicant, u.email,
       p.name AS pet, COALESCE(b.name, 'Unknown') AS breed, s.name AS shelter, a.message
FROM adoption_applications a
JOIN users u ON u.id = a.applicant_id
JOIN pets p ON p.id = a.pet_id
LEFT JOIN breeds b ON b.id = p.breed_id
JOIN shelters s ON s.id = p.shelter_id
WHERE a.status = 'pending' ORDER BY a.submitted_at;

-- 8. Pets receiving the highest number of applications (correlated subquery).
SELECT p.name,
       (SELECT count(*) FROM adoption_applications a WHERE a.pet_id = p.id) AS applications
FROM pets p
WHERE (SELECT count(*) FROM adoption_applications a WHERE a.pet_id = p.id) = (
    SELECT max(application_total) FROM (
        SELECT count(*) AS application_total FROM adoption_applications GROUP BY pet_id
    ) totals
);

-- 9. Rank shelters on successful adoptions using a window function.
SELECT shelter_name, successful_adoptions,
       RANK() OVER (ORDER BY successful_adoptions DESC) AS rank,
       DENSE_RANK() OVER (ORDER BY successful_adoptions DESC) AS dense_rank
FROM shelter_adoption_leaderboard ORDER BY rank, shelter_name;

-- 10. Users who adopted multiple pets (HAVING).
SELECT u.full_name, count(h.id) AS adopted_pets
FROM users u JOIN adoption_history h ON h.adopter_id = u.id
GROUP BY u.id, u.full_name HAVING count(h.id) > 1;

-- 11. Monthly adoption trends using a CTE and aggregate.
WITH monthly AS (
    SELECT date_trunc('month', adopted_at)::date AS month, count(*) AS adoptions
    FROM adoption_history GROUP BY 1
)
SELECT month, adoptions, sum(adoptions) OVER (ORDER BY month) AS running_total
FROM monthly ORDER BY month;

-- 12. Pets listed for at least 30 days without an application (NOT EXISTS + interval).
SELECT p.id, p.name, p.created_at, s.name AS shelter
FROM pets p JOIN shelters s ON s.id = p.shelter_id
WHERE p.status = 'available'
  AND p.created_at < now() - interval '30 days'
  AND NOT EXISTS (SELECT 1 FROM adoption_applications a WHERE a.pet_id = p.id);

-- Transaction pattern used by the admin approval service.
-- BEGIN;
-- SELECT a.id, a.pet_id FROM adoption_applications a WHERE a.id = :application_id AND a.status = 'pending' FOR UPDATE;
-- SELECT id FROM pets WHERE id = :pet_id AND status = 'available' FOR UPDATE;
-- UPDATE adoption_applications SET status = 'approved', reviewed_at = now(), reviewed_by = :admin_id WHERE id = :application_id;
-- UPDATE pets SET status = 'adopted', adopted_at = now() WHERE id = :pet_id;
-- INSERT INTO adoption_history(application_id, pet_id, adopter_id, shelter_id) VALUES (:application_id, :pet_id, :applicant_id, :shelter_id);
-- COMMIT;
-- ROLLBACK on any error.

