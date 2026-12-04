ALTER TABLE live_session ADD COLUMN admitted_chunk_end double precision;
ALTER TABLE live_session ADD COLUMN chunk_lease_until timestamp;
ALTER TABLE live_session ADD COLUMN admitted_bytes bigint NOT NULL DEFAULT 0;
ALTER TABLE live_session ADD COLUMN admitted_chunks integer NOT NULL DEFAULT 0;

CREATE TABLE document_upload_reservation (
    object_key text PRIMARY KEY,
    owner_id bigint NOT NULL,
    bytes bigint NOT NULL CHECK (bytes > 0),
    cleanup_at timestamptz NOT NULL
);
CREATE INDEX ix_document_reservation_owner ON document_upload_reservation(owner_id);
CREATE INDEX ix_document_reservation_cleanup ON document_upload_reservation(cleanup_at);
