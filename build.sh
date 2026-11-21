#!/usr/bin/env bash
# Build step for hosting platforms: install packages and collect static files.
set -o errexit
pip install -r requirements.txt
python manage.py collectstatic --noinput
python manage.py migrate --noinput
