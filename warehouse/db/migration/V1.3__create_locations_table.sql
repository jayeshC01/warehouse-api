CREATE TABLE locations (
    code VARCHAR(2)  NOT NULL,
    type VARCHAR(20) NOT NULL,
    CONSTRAINT pk_locations PRIMARY KEY (code),
    CONSTRAINT chk_locations_type_valid CHECK (type IN ('TRANSFER', 'STORAGE'))
);

INSERT INTO locations (code, type) VALUES
    ('A1', 'TRANSFER'), ('B1', 'STORAGE'), ('C1', 'STORAGE'), ('D1', 'STORAGE'), ('E1', 'STORAGE'),
    ('A2', 'STORAGE'),  ('B2', 'STORAGE'), ('C2', 'STORAGE'), ('D2', 'STORAGE'), ('E2', 'STORAGE'),
    ('A3', 'STORAGE'),  ('B3', 'STORAGE'), ('C3', 'STORAGE'), ('D3', 'STORAGE'), ('E3', 'STORAGE'),
    ('A4', 'STORAGE'),  ('B4', 'STORAGE'), ('C4', 'STORAGE'), ('D4', 'STORAGE'), ('E4', 'STORAGE'),
    ('A5', 'STORAGE'),  ('B5', 'STORAGE'), ('C5', 'STORAGE'), ('D5', 'STORAGE'), ('E5', 'STORAGE');
