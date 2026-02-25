Place optional MariaDB initialization SQL scripts here.

The current backend creates the schema automatically on API startup using SQLAlchemy.
This directory is mounted into `/docker-entrypoint-initdb.d` for future seed data or migration bootstrap SQL.

