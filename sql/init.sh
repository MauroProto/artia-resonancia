#!/bin/sh
set -eu
psql -X -v ON_ERROR_STOP=1 --username "$POSTGRES_USER" --dbname "$POSTGRES_DB" \
  -v rsna_password="$RSNA_DB_PASSWORD" <<'SQL'
CREATE ROLE rsna_app LOGIN PASSWORD :'rsna_password';
CREATE DATABASE rsna OWNER rsna_app;
REVOKE CONNECT ON DATABASE rsna FROM PUBLIC;
\connect rsna
SET ROLE rsna_app;
\i /schema/001_schema.sql
SQL
