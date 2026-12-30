-- PetLinker advanced SQL interview workbook
-- Apply database/migrations/001_advanced_features.sql before running these queries.
-- Each section documents the feature, tables, concepts and expected result shape.

-- 1. Advanced discovery search
-- Feature: the public search endpoint combines optional criteria and ranked counts.
-- Tables/views: pet_discovery.
-- Concepts: parameterized WHERE clauses, LEFT JOIN-backed counts, ORDER BY, pagination.
-- Expected output: one row per matching pet with application_count and favourite_count.
SELECT *
FROM pet_discovery
WHERE status = 'available'
  AND (:search IS NULL OR name ILIKE '%' || :search || '%' OR breed ILIKE '%' || :search || '%')
  AND (:species IS NULL OR species = :species)
  AND (:location IS NULL OR city ILIKE '%' || :location || '%' OR state ILIKE '%' || :location || '%')
ORDER BY favourite_count DESC, application_count DESC, created_at DESC
LIMIT :page_size OFFSET ((:page - 1) * :page_size);

-- 2. Favourite watchlist
-- Feature: show a user's saved pets without exposing another user's private list.
-- Tables: favourites, users, pets, pet_discovery.
-- Concepts: composite primary key, many-to-many relationship, JOIN.
-- Expected output: the user's saved pets in most-recently-saved order.
SELECT d.id, d.name, d.breed, d.shelter, f.created_at
FROM favourites f
JOIN pet_discovery d ON d.id = f.pet_id
WHERE f.user_id = :user_id
ORDER BY f.created_at DESC;

-- 3. Most-favourited pets
-- Feature: public popularity ranking.
-- Tables/views: pet_discovery.
-- Concepts: aggregate columns, multi-column ranking.
-- Expected output: available pets ordered by the number of distinct saved users.
SELECT id, name, favourite_count, application_count
FROM pet_discovery
WHERE status = 'available'
ORDER BY favourite_count DESC, application_count DESC, name
LIMIT 10;

-- 4. Application lifecycle and invalid transition protection
-- Feature: inspect every status change in chronological order.
-- Tables/views: adoption_applications, application_status_history, application_timeline.
-- Concepts: triggers, immutable audit history, enum state machine, UNION ALL.
-- Expected output: submitted, under_review, approved/rejected/withdrawn events.
SELECT *
FROM application_timeline
WHERE application_id = :application_id
ORDER BY changed_at, event_id;

-- 5. Active application duplicate protection
-- Feature: find users with more than one active application for a pet.
-- Tables: adoption_applications, users, pets.
-- Concepts: GROUP BY, HAVING, partial unique index validation query.
-- Expected output: zero rows in a healthy database.
SELECT applicant_id, pet_id, count(*) AS active_count
FROM adoption_applications
WHERE status IN ('pending', 'under_review')
GROUP BY applicant_id, pet_id
HAVING count(*) > 1;

-- 6. Shelter performance ranking
-- Feature: rank shelter partners by successful adoption rate.
-- Tables/views: shelters, pets, adoption_history, shelter_statistics.
-- Concepts: conditional aggregation, CTE, DENSE_RANK window function.
-- Expected output: tied shelters share the same rank.
WITH ranked AS (
    SELECT *, DENSE_RANK() OVER (ORDER BY adoption_rate DESC) AS adoption_rank
    FROM shelter_statistics
)
SELECT shelter_name, city, total_pets, successful_adoptions, adoption_rate, adoption_rank
FROM ranked
ORDER BY adoption_rank, shelter_name;

-- 7. Admin analytics and monthly trends
-- Feature: dashboard metrics calculated from production rows.
-- Tables: users, pets, adoption_applications, adoption_history.
-- Concepts: scalar subqueries, conditional aggregation, date_trunc, window running total.
-- Expected output: one metric row plus one row per adoption month.
WITH monthly AS (
    SELECT date_trunc('month', adopted_at)::date AS month, count(*)::int AS adoptions
    FROM adoption_history
    GROUP BY 1
)
SELECT month, adoptions, sum(adoptions) OVER (ORDER BY month) AS running_total
FROM monthly
ORDER BY month;

-- 8. Explainable recommendations
-- Feature: recommend available pets using a user's favourites and applications.
-- Tables: favourites, adoption_applications, pets, pet_discovery.
-- Concepts: CTE, EXISTS, NOT EXISTS, correlated matching score.
-- Expected output: available, not-yet-interacted pets with a numeric score and reason.
WITH interests AS (
    SELECT p.breed_id, p.category_id, p.shelter_id FROM favourites f JOIN pets p ON p.id = f.pet_id WHERE f.user_id = :user_id
    UNION ALL
    SELECT p.breed_id, p.category_id, p.shelter_id FROM adoption_applications a JOIN pets p ON p.id = a.pet_id WHERE a.applicant_id = :user_id
)
SELECT d.id, d.name,
       (CASE WHEN EXISTS (SELECT 1 FROM interests i WHERE i.breed_id = d.breed_id) THEN 3 ELSE 0 END
        + CASE WHEN EXISTS (SELECT 1 FROM interests i WHERE i.category_id = d.category_id) THEN 2 ELSE 0 END
        + CASE WHEN EXISTS (SELECT 1 FROM interests i WHERE i.shelter_id = d.shelter_id) THEN 1 ELSE 0 END) AS match_score
FROM pet_discovery d
WHERE d.status = 'available'
  AND NOT EXISTS (SELECT 1 FROM favourites f WHERE f.user_id = :user_id AND f.pet_id = d.id)
  AND NOT EXISTS (SELECT 1 FROM adoption_applications a WHERE a.applicant_id = :user_id AND a.pet_id = d.id)
ORDER BY match_score DESC, d.favourite_count DESC;

-- 9. Transaction and rollback demonstration
-- Feature: approve one application safely under concurrent admin requests.
-- Tables: adoption_applications, pets, adoption_history, application_status_history.
-- Concepts: transaction, row locks, rollback, trigger-backed audit.
-- Expected result: either all changes commit or none do.
-- BEGIN;
-- SELECT id, pet_id, applicant_id FROM adoption_applications
-- WHERE id = :application_id AND status IN ('pending', 'under_review') FOR UPDATE;
-- SELECT id FROM pets WHERE id = :pet_id AND status = 'available' FOR UPDATE;
-- UPDATE adoption_applications SET status = 'approved', reviewed_at = now(), reviewed_by = :admin_id WHERE id = :application_id;
-- UPDATE pets SET status = 'adopted', adopted_at = now() WHERE id = :pet_id;
-- INSERT INTO adoption_history(application_id, pet_id, adopter_id, shelter_id) VALUES (:application_id, :pet_id, :applicant_id, :shelter_id);
-- COMMIT;
-- ROLLBACK; -- use instead of COMMIT when demonstrating failure recovery.

-- 10. Query optimization
-- Feature: confirm the search path uses the discovery indexes.
-- Concepts: EXPLAIN ANALYZE, BUFFERS, GIN trigram index, partial availability index.
-- Expected result: the plan should avoid a full table scan as data volume grows.
EXPLAIN (ANALYZE, BUFFERS)
SELECT id, name, breed, city
FROM pet_discovery
WHERE status = 'available' AND (name ILIKE '%cat%' OR breed ILIKE '%cat%')
ORDER BY created_at DESC
LIMIT 20;
