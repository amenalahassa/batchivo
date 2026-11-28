# Quickstart — Preflight visual review (012)

1. `cd backend && poetry run alembic upgrade head`
2. Backend on 8001 (`.claude/launch.json` → `backend-8001`), frontend on 5173.
3. Import the porte-sac v3 (needs an API token with `write` scope and the local preflight work folder):
   `poetry run python scripts/import_preflight_review.py ../specs/012-preflight-review/demo/porte-sac-v3.review.json --base ../preflight/work/porte-sac-v3 --api http://localhost:8001 --token $BATCHIVO_API_TOKEN`
4. Open the idea "porte-sac" → "Revues preflight" → the review; or `/preflight-reviews`.
5. Agent side: `get_preflight_review_feedback(review_id, since=…)` returns replies and decisions.
