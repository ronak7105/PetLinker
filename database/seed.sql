-- Demo data. Passwords are bcrypt hashes for PetLinker123!.
INSERT INTO pet_categories (name, description) VALUES
('Family companion', 'Pets ready for a loving home'),
('Senior support', 'Older pets with calm personalities'),
('Special care', 'Pets needing an experienced adopter')
ON CONFLICT (name) DO NOTHING;

INSERT INTO breeds (name, species) VALUES
('Golden Retriever', 'dog'), ('Mixed Breed', 'dog'), ('Siamese', 'cat'),
('Domestic Shorthair', 'cat'), ('Lop Rabbit', 'rabbit')
ON CONFLICT (name, species) DO NOTHING;

INSERT INTO shelters (name, city, state, email, phone, description) VALUES
('Paws & Whiskers Center', 'Austin', 'Texas', 'hello@pawswhiskers.local', '512-555-0110', 'A foster-led center focused on careful matching.'),
('North Star Rescue', 'Denver', 'Colorado', 'adopt@northstar.local', '303-555-0144', 'A community rescue for dogs, cats and small animals.')
ON CONFLICT (email) DO NOTHING;

INSERT INTO users (full_name, email, password_hash, role) VALUES
('PetLinker Admin', 'admin@petlinker.dev', '$2b$12$/THsPBr3hEvw84aeXYg.PuVADH.2jJd2NJ0fmzUe184zetXxaE3Bu', 'admin'),
('Maya Chen', 'maya@example.com', '$2b$12$/THsPBr3hEvw84aeXYg.PuVADH.2jJd2NJ0fmzUe184zetXxaE3Bu', 'adopter')
ON CONFLICT (email) DO NOTHING;

INSERT INTO pets (name, species, breed_id, category_id, shelter_id, sex, age_months, description, image_url, status)
SELECT v.name, v.species, b.id, c.id, s.id, v.sex, v.age_months, v.description, v.image_url, v.status::pet_status
FROM (VALUES
 ('Maple','dog','Golden Retriever','Family companion','Paws & Whiskers Center','female',24,'Maple is a sunny, people-loving retriever who enjoys long walks and quiet afternoons.','https://images.unsplash.com/photo-1552053831-71594a27632d?auto=format&fit=crop&w=900&q=85','available'),
 ('Orbit','cat','Domestic Shorthair','Family companion','Paws & Whiskers Center','male',18,'Orbit is curious, affectionate and happiest when he can watch the world from a window perch.','https://images.unsplash.com/photo-1573865526739-10659fec78a5?auto=format&fit=crop&w=900&q=85','available'),
 ('Juniper','dog','Mixed Breed','Senior support','North Star Rescue','female',96,'Juniper has a gentle soul and would love a calm home with a soft bed and patient humans.','https://images.unsplash.com/photo-1558788353-f76d92427f16?auto=format&fit=crop&w=900&q=85','available'),
 ('Mochi','rabbit','Lop Rabbit','Special care','North Star Rescue','female',14,'Mochi is a tidy, playful rabbit who thrives with enrichment and a roomy indoor habitat.','https://images.unsplash.com/photo-1585110396000-c9ffd4e4b308?auto=format&fit=crop&w=900&q=85','available')
) AS v(name,species,breed,category,shelter,sex,age_months,description,image_url,status)
JOIN breeds b ON b.name = v.breed AND b.species = v.species
JOIN pet_categories c ON c.name = v.category
JOIN shelters s ON s.name = v.shelter
WHERE NOT EXISTS (SELECT 1 FROM pets p WHERE p.name = v.name AND p.shelter_id = s.id);

