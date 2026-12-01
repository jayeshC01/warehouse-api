CREATE TABLE pallets (
    id            VARCHAR(36)  NOT NULL,
    pallet_number VARCHAR(30)  NOT NULL,
    barcode       VARCHAR(64)  NOT NULL,
    product_name  VARCHAR(200) NOT NULL,
    quantity      INTEGER      NOT NULL,
    location_code VARCHAR(2)   NOT NULL,
    status        VARCHAR(20)  NOT NULL,
    loaded_at     TIMESTAMP WITH TIME ZONE NOT NULL,
    loaded_by     VARCHAR(36)  NOT NULL,
    unloaded_at   TIMESTAMP WITH TIME ZONE,
    unloaded_by   VARCHAR(36),
    CONSTRAINT pk_pallets PRIMARY KEY (id),
    CONSTRAINT fk_pallets_location FOREIGN KEY (location_code) REFERENCES locations (code),
    CONSTRAINT fk_pallets_loaded_by FOREIGN KEY (loaded_by) REFERENCES users (id),
    CONSTRAINT fk_pallets_unloaded_by FOREIGN KEY (unloaded_by) REFERENCES users (id),
    CONSTRAINT chk_pallets_quantity_positive CHECK (quantity > 0),
    CONSTRAINT chk_pallets_not_transfer_point CHECK (location_code <> 'A1'),
    CONSTRAINT chk_pallets_status_valid CHECK (status IN ('IN_STOCK', 'UNLOADED')),
    CONSTRAINT chk_pallets_unload_recorded CHECK (
        (status = 'IN_STOCK' AND unloaded_at IS NULL AND unloaded_by IS NULL)
        OR (status = 'UNLOADED' AND unloaded_at IS NOT NULL AND unloaded_by IS NOT NULL)
    )
);

CREATE UNIQUE INDEX uk_pallets_location_in_stock ON pallets (location_code) WHERE status = 'IN_STOCK';
CREATE UNIQUE INDEX uk_pallets_number_in_stock ON pallets (LOWER(pallet_number)) WHERE status = 'IN_STOCK';
CREATE UNIQUE INDEX uk_pallets_barcode_in_stock ON pallets (barcode) WHERE status = 'IN_STOCK';
CREATE INDEX idx_pallets_loaded_at ON pallets (loaded_at);
CREATE INDEX idx_pallets_unloaded_at ON pallets (unloaded_at);
