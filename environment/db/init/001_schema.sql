CREATE TABLE IF NOT EXISTS migration_runs (
    run_id BIGSERIAL PRIMARY KEY,
    summary_json TEXT NOT NULL,
    settled_count BIGINT NOT NULL,
    merkle_root TEXT NOT NULL,
    created_at TIMESTAMPTZ NOT NULL DEFAULT now()
);

CREATE TABLE IF NOT EXISTS settlements (
    run_id BIGINT NOT NULL REFERENCES migration_runs (run_id),
    tx_hash TEXT NOT NULL,
    log_index BIGINT NOT NULL,
    block_number BIGINT NOT NULL,
    sender TEXT NOT NULL,
    recipient TEXT NOT NULL,
    denom_in TEXT NOT NULL,
    amount_minor_in BIGINT NOT NULL,
    gross_setl BIGINT NOT NULL,
    fee_setl BIGINT NOT NULL,
    net_setl BIGINT NOT NULL,
    dust_fifths BIGINT NOT NULL,
    nonce BIGINT NOT NULL,
    leaf TEXT NOT NULL,
    PRIMARY KEY (tx_hash, log_index)
);

CREATE TABLE IF NOT EXISTS balance_deltas (
    delta_id BIGSERIAL PRIMARY KEY,
    run_id BIGINT NOT NULL REFERENCES migration_runs (run_id),
    address TEXT NOT NULL,
    delta_setl BIGINT NOT NULL
);

CREATE INDEX IF NOT EXISTS settlements_sender_idx
    ON settlements (sender);
CREATE INDEX IF NOT EXISTS settlements_block_idx
    ON settlements (block_number);
CREATE INDEX IF NOT EXISTS balance_deltas_address_idx
    ON balance_deltas (address);
