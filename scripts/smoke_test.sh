#!/usr/bin/env sh
set -eu

BASE_URL="${BASE_URL:-http://localhost:8000}"

first_response="$(
  curl -fsS -X POST "$BASE_URL/v1/chat" \
    -H "Content-Type: application/json" \
    -H "X-Request-ID: smoke-1" \
    -d '{
      "user_id": "smoke-user",
      "tenant_id": "smoke-tenant",
      "department": "engineering",
      "project_id": "platform",
      "prompt": "How do I deploy Django on AKS?"
    }'
)"

second_response="$(
  curl -fsS -X POST "$BASE_URL/v1/chat" \
    -H "Content-Type: application/json" \
    -H "X-Request-ID: smoke-2" \
    -d '{
      "user_id": "smoke-user",
      "tenant_id": "smoke-tenant",
      "department": "engineering",
      "project_id": "platform",
      "prompt": "How do I deploy Django on AKS?"
    }'
)"

printf '%s\n' "$first_response" | grep -q '"source":"llm"'
printf '%s\n' "$second_response" | grep -q '"source":"cache"'

curl -fsS "$BASE_URL/v1/analytics/summary" | grep -q '"cache_hit_count":1'

printf 'ARCP smoke test passed\n'

