"""create schema

Revision ID: 04af67e88e1a
Revises:
Created: 2026-12-30 21:31:51.517357
"""

from alembic import op

revision = "04af67e88e1a"
down_revision = None
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.execute(
        """
        CREATE TABLE packages (
            id      integer GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
            name    text NOT NULL UNIQUE,
            repo    text NOT NULL,
            licence text NOT NULL
        );

        -- Numbers are stored as integers, because as text '10.0.0' sorts before '9.0.0'.
        CREATE TABLE versions (
            id            integer GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
            package_id    integer NOT NULL REFERENCES packages (id),
            version       text NOT NULL,
            major         integer NOT NULL,
            minor         integer NOT NULL,
            patch         integer NOT NULL,
            is_prerelease boolean NOT NULL,
            UNIQUE (package_id, version)
        );

        -- One row is one source file. commit_sha is the exact copy we read.
        CREATE TABLE documents (
            id         integer GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
            package_id integer NOT NULL REFERENCES packages (id),
            kind       text NOT NULL CHECK (kind IN ('changelog', 'guide')),
            source_url text NOT NULL UNIQUE,
            commit_sha text NOT NULL,
            fetched_at timestamptz NOT NULL DEFAULT now()
        );

        -- is_breaking means the source labels it as breaking.
        -- False means "not labelled", which is not a promise that it is safe.
        CREATE TABLE changes (
            id           integer GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
            document_id  integer NOT NULL REFERENCES documents (id),
            version_id   integer NOT NULL REFERENCES versions (id),
            section      text NOT NULL,
            is_breaking  boolean NOT NULL,
            text         text NOT NULL,
            content_hash text NOT NULL,
            UNIQUE (document_id, version_id, section, content_hash)
        );

        -- For finding a package's versions in a range.
        CREATE INDEX versions_range_idx ON versions (package_id, major, minor, patch);

        -- For finding the changes that belong to those versions.
        CREATE INDEX changes_version_idx ON changes (version_id);
        """
    )


def downgrade() -> None:
    op.execute(
        """
        DROP TABLE changes;
        DROP TABLE documents;
        DROP TABLE versions;
        DROP TABLE packages;
        """
    )
