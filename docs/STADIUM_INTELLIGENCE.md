# SuperScout — AI Stadium Intelligence & Dynamic Field Placement

## Architecture Overview

SuperScout Stadium Intelligence (`/stadium-analytics`) integrates 3D Three.js stadium modeling, live atmospheric telemetry, directional wind decomposition, format-aware pitch analytics, PostgreSQL ball-by-ball player matchups, cricket fielding restriction validation, and dynamic 9-fielder tactical optimization.

### Modular Service Layer (`backend/app/services/stadium/`)

1. **`stadium_catalog.py` & `stadium_service.py`**: Seeds 20 international & IPL cricket stadiums (including Wankhede, Narendra Modi, Eden Gardens, M. A. Chidambaram, M. Chinnaswamy, Arun Jaitley, Rajiv Gandhi Intl, Lord's, The Oval, MCG, SCG, Perth Stadium, Newlands, Wanderers, Gaddafi Stadium, National Stadium Karachi, plus Jaipur, Lucknow, Dharamsala, Dubai) and links existing PostgreSQL `venues` rows. Unsurveyed boundary distances remain `NULL` (`dimensions_verified=false`) until entered by an Administrator.
2. **`weather_service.py`**: Pluggable `WeatherProvider` adapter supporting:
   - `OpenMeteoWeatherProvider`: live zero-API-key current conditions + 48-hour forecast.
   - `OpenWeatherMapProvider`: optional provider activated via `OPENWEATHER_API_KEY`.
   - Distinguishes `status="unavailable"` with `None` metrics on errors or missing keys—never substitutes `0`.
3. **`wind_service.py`**: Projects wind vectors relative to `pitch_orientation_deg` and active `bowling_end` (`north` / `south`), decomposing headwind, tailwind, and off/leg crosswind components with scientific swing/seam contextual disclaimers.
4. **`pitch_service.py`**: Separates **verified PostgreSQL historical match/innings/delivery averages** (1st/2nd innings average, pace vs spin economy & wicket share) from **assessed venue surface ratings** across `T20`, `ODI`, `Test`, and `Domestic`.
5. **`player_intel_service.py`**: Queries `deliveries` (295,732+ rows), `batting_performances`, `bowling_performances`, and `player_matchups`. Refuses to assert confirmed opponent weaknesses below `24` historical balls (`Insufficient Sample` gate) and labels wagon-wheel zone tendencies transparently as statistical inferences rather than Hawk-Eye XY tracking.
6. **`rules_engine.py`**: Validates 9-fielder configurations against `competition_fielding_rules` and MCC Law 28.4 (`<= 2` fielders behind striker's popping crease on leg side, `30-yard` / `27.432m` oval inner-circle capsule constraints), highlights violating markers, and generates `corrected_fielders` suggestions.
7. **`field_placement_engine.py` & `bowling_strategy_engine.py`**: Generates context-aware 9-fielder sets (`aggressive`, `defensive`, `balanced`, `boundary_protection`, `wicket_taking`, `custom`), mirrors coordinates for `RHB` / `LHB` and `north` / `south` ends, and pairs them with a 6-ball over strategy plan.

## Required & Optional Environment Variables

| Variable | Default | Purpose | Required For Live Operation |
|---|---|---|---|
| `WEATHER_PROVIDER` | `open_meteo` | Selects `open_meteo` or `openweathermap` | Optional (Open-Meteo works with no key) |
| `OPENWEATHER_API_KEY` | `""` | Server-only API key for OpenWeatherMap 2.5 | Only when `WEATHER_PROVIDER=openweathermap` |
| `WEATHER_CACHE_TTL_SECONDS` | `600` | Server-side weather cache TTL (seconds) | Optional |
| `LIVE_CRICKET_PROVIDER` | `manual` | Selects `manual` ball-by-ball adapter or `cricapi` | Optional (Manual adapter works out of the box) |
| `CRICAPI_KEY` | `""` | Server-only API key for external live cricket feed | Only when `LIVE_CRICKET_PROVIDER=cricapi` |

All provider API keys stay strictly on the FastAPI backend and are never returned to the frontend (`PlatformConfigResponse` exposes only boolean `*api_key_configured` flags).

## Database Schema & Migration (`011_stadium_intelligence_fields`)

Created via `superscout/database/migrations/versions/011_stadium_intelligence_and_field_placement.py`:
- `stadium_profiles`: Coordinates, timezone, pitch orientation, verified boundary dims, surface ratings, 3D `model_variant`.
- `competition_fielding_rules`: Configurable playing conditions (`IPL_T20_PP`, `IPL_T20_NON_PP`, `ICC_ODI_PP1`–`3`, `ICC_TEST_STANDARD`, `DOMESTIC_T20_NON_PP`).
- `field_placement_configs`: Saved user-owned legal field placements with JSON markers and validation summary.
- `platform_configs`: Non-secret runtime provider selections manageable by Administrators.

## RBAC Permission Boundaries (`/api/v1/stadium-analytics`)

- **Reads** (`/stadiums`, `/weather`, `/pitch-analysis`, `/batsman/*`, `/bowler/*`, `/opponent-weakness/*`, `/rules`): `HISTORICAL_READ` / `ANALYTICS_READ`
- **Tactical Computation** (`/wind-analysis`, `/validate-field`, `/recommend-field`): `SCENARIOS_RUN` (Scout / Analyst / Admin) + Rate Limiting
- **Save / Delete Configurations** (`/field-configs`): `SCOUTING_WRITE` + creator ownership / Admin + `AuditLog`
- **Platform Governance** (`/admin/stadiums`, `/admin/rules/*`, `/admin/settings`): `UserRole.ADMIN` only + `AuditLog`

