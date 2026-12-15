# ADR 0004: Store redacted file content in Postgres
Status: accepted
Context: The tarball is streamed and discarded after indexing (no repo files on disk), but the code pane and the citation verifier need exact file lines later.
Decision: `files.content` holds each indexed file's text **after** secret redaction (line count preserved, so citations stay valid). Bounded by the ingestion limits (≤5,000 files, ≤1 MB each).
Consequences: Snapshots are self-contained and immutable; verification is a DB read. Storage grows with indexed repos — `DELETE /me/data` and snapshot cascade deletes clean it up.
