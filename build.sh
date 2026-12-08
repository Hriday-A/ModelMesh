#!/usr/bin/env bash
# Build step for hosting platforms: install packages, download the router's embedding
# model, collect static files and update the database.
set -o errexit
pip install -r requirements.txt
# Download the embedding model now (into HF_HOME when it is set), so the server doesn't
# fetch it from Hugging Face every time it starts. Fails the build if the router can't load.
python manage.py shell -c "from router.classifier import embed, load_artifact; assert load_artifact() is not None, 'router artifact missing'; embed(['warm up'])"
python manage.py collectstatic --noinput
python manage.py migrate --noinput
# Render's free plan has no shell, so an admin account is created here when its variables are set
# (DJANGO_SUPERUSER_USERNAME, DJANGO_SUPERUSER_EMAIL, DJANGO_SUPERUSER_PASSWORD). Skipped if it exists.
if [ -n "${DJANGO_SUPERUSER_USERNAME:-}" ]; then
  python manage.py createsuperuser --noinput || echo "Admin account already exists."
fi
