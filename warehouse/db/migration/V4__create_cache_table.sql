CREATE TABLE cache_entries (
    cache_key VARCHAR(255) NOT NULL,
    value     TEXT         NOT NULL,
    expires   TIMESTAMP WITH TIME ZONE NOT NULL,
    CONSTRAINT pk_cache_entries PRIMARY KEY (cache_key)
);

CREATE INDEX idx_cache_entries_expires ON cache_entries (expires);
