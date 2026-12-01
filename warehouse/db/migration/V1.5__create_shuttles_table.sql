CREATE TABLE shuttles (
    id              VARCHAR(20) NOT NULL,
    status          VARCHAR(20) NOT NULL,
    battery_percent INTEGER     NOT NULL,
    CONSTRAINT pk_shuttles PRIMARY KEY (id),
    CONSTRAINT chk_shuttles_status_valid CHECK (status IN ('IDLE', 'BUSY', 'CHARGING', 'OFFLINE')),
    CONSTRAINT chk_shuttles_battery_range CHECK (battery_percent BETWEEN 0 AND 100)
);

INSERT INTO shuttles (id, status, battery_percent) VALUES ('SH-01', 'IDLE', 87);
