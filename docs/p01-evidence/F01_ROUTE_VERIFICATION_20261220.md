# F-01 Route Verification — 2026-12-20

## Local mode
- Environment: APP_ENV=local
- GET /leads: HTTP 200
- POST /workflow/run: require_local_demo_mode dependency registered
- Result: PASSED
- Exit code: 0

## Shared mode
- Environment: APP_ENV=shared
- GET /health: HTTP 200
- GET /leads: HTTP 404
- GET /audit/f01-probe: HTTP 404
- POST /workflow/run: require_local_demo_mode dependency registered
- Result: PASSED
- Exit code: 0

## Isolation configuration
- Synthetic local identity is accepted only in local mode.
- Shared mode rejects the local synthetic token.
- Docker Compose database, backend and frontend ports bind to 127.0.0.1.

## Conclusion
Local demo routes are available in local mode and blocked in shared mode.
