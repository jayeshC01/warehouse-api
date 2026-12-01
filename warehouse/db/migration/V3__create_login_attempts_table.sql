CREATE TABLE login_attempts (
    attempt_key     VARCHAR(200) NOT NULL,
    failures        INTEGER      NOT NULL,
    last_failure_at TIMESTAMP WITH TIME ZONE NOT NULL,
    locked_until    TIMESTAMP WITH TIME ZONE,
    CONSTRAINT pk_login_attempts PRIMARY KEY (attempt_key)
);

CREATE INDEX idx_login_attempts_last_failure_at ON login_attempts (last_failure_at);
