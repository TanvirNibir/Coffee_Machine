#!/bin/bash
# Initialize Flask-Migrate and create initial migration

flask db init
flask db migrate -m "Initial migration"
flask db upgrade

echo "Migrations initialized successfully!"

