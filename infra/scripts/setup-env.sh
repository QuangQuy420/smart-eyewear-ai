#!/usr/bin/env bash
# Creates every .env file from its .env.example and fills in the two shared secrets
# (JWT_SECRET, INTERNAL_API_KEY) with the same random value in each service.
# Never overwrites: stops if any .env already exists.
#
# Usage: infra/scripts/setup-env.sh
set -euo pipefail

cd "$(dirname "${BASH_SOURCE[0]}")/../.."

FOLDERS=(infra api-gateway user-service product-service order-service payment-service
  face-processing-service recommendation-service web)

existing=()
for dir in "${FOLDERS[@]}"; do
  if [ -e "$dir/.env" ]; then existing+=("$dir/.env"); fi
done
if [ "${#existing[@]}" -gt 0 ]; then
  echo "error: these files already exist, nothing was changed:" >&2
  printf '  %s\n' "${existing[@]}" >&2
  exit 1
fi

jwt_secret="$(openssl rand -base64 48)"
internal_api_key="$(openssl rand -hex 32)"

for dir in "${FOLDERS[@]}"; do
  (
    umask 077
    sed -e "s|^JWT_SECRET=.*|JWT_SECRET=${jwt_secret}|" \
      -e "s|^INTERNAL_API_KEY=.*|INTERNAL_API_KEY=${internal_api_key}|" \
      "$dir/.env.example" > "$dir/.env"
  )
  echo "created $dir/.env"
done
