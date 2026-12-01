CREATE TABLE users (
    id            VARCHAR(36)  NOT NULL,
    username      VARCHAR(150) NOT NULL,
    password_hash VARCHAR(255) NOT NULL,
    role          VARCHAR(20)  NOT NULL,
    status        VARCHAR(20)  NOT NULL,
    CONSTRAINT pk_users PRIMARY KEY (id),
    CONSTRAINT uk_users_username UNIQUE (username),
    CONSTRAINT chk_users_role_valid CHECK (role IN ('ADMIN', 'AUDITOR', 'TECHNICIAN')),
    CONSTRAINT chk_users_status_valid CHECK (status IN ('ACTIVE', 'BLOCKED'))
);
