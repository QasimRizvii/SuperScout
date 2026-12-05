# SuperScout — Phase 1: Historical Cricket Dataset Research

## 1. Evaluation Summary

To build a legally compliant, reproducible, and verifiable historical IPL/T20 cricket data foundation without scraping restricted sites or fabricating records, five potential data sources were evaluated.

| Dataset / Source | URL | License & Permissions | Competition & Season Coverage | Ball-by-Ball & Registries | Selected? |
| :--- | :--- | :--- | :--- | :--- | :--- |
| **Cricsheet — Indian Premier League (JSON)** | `https://cricsheet.org/downloads/ipl_json.zip` | **ODC-By v1.0** (Open Data Commons Attribution License; permits copying, adapting, commercial & derivative use with attribution) | IPL **2007/08 – 2026** (**1,243 matches**, **295,732 deliveries**, 19 historical team names, 41 raw venue strings) | **Yes** — full ball-by-ball JSON (`v1.3.0`) + embedded `registry.people` IDs | **YES (Primary)** |
| **Cricsheet — People Register** | `https://cricsheet.org/register/people.csv` | **ODC-By v1.0** | Cross-league global cricket player & official identity register | Canonical 8-char `identifier` + `unique_name` + external keys (`key_cricinfo`, `key_bcci`, etc.) | **YES (Identity Spine)** |
| **Cricsheet — T20 Internationals (JSON)** | `https://cricsheet.org/downloads/t20s_json.zip` | **ODC-By v1.0** | Men's & Women's T20Is (~22.5 MB archive) | **Yes** — full ball-by-ball JSON (`v1.3.0`) | **Deferred (Optional Expansion)** |
| **Kaggle Community IPL CSVs** | `https://www.kaggle.com/` (various user uploads) | Mixed / often unverified upstream scraping without redistribution clearance | Varies (typically 2008–2020 or 2008–2024) | Partial CSVs; often lacks canonical player IDs and provenance | **NO** |
| **ESPNcricinfo / Cricbuzz / Official Portals** | `https://www.espncricinfo.com/` | Proprietary Terms of Service; automated scraping & redistribution prohibited | Complete historical & live | Not legally accessible via scraping | **NO (Rejected)** |

---

## 2. Selected Primary Source Profile: Cricsheet IPL JSON + People Register

- **Archive Inspected:** `data/raw/cricsheet/ipl_json.zip` (`5,214,168` bytes, `LICENSE.txt` = ODC Attribution License) and `data/raw/cricsheet/people.csv` (`1,207,065` bytes).
- **Verified Coverage (from local inspection):**
  - **Matches:** 1,243 matches across 19 IPL season labels (`2007/08` through `2026`).
  - **Deliveries:** 295,732 ball-by-ball deliveries including super overs (34 super-over innings) and fielding dismissal credits (`wickets[].fielders`).
  - **Players & Officials:** 964 unique Cricsheet `registry.people` identifiers in IPL matches, linked to `people.csv` (`identifier`, `name`, `unique_name`, `key_cricinfo`, `key_bcci`, `key_cricbuzz`, `key_cricketarchive`).
  - **Teams:** 19 raw team names covering current franchises and historical predecessors/renamed entities (e.g., *Delhi Daredevils* → *Delhi Capitals*, *Kings XI Punjab* → *Punjab Kings*, *Royal Challengers Bangalore* → *Royal Challengers Bengaluru*, *Deccan Chargers*, *Pune Warriors*, *Gujarat Lions*, *Kochi Tuskers Kerala*, *Rising Pune Supergiant(s)*).
  - **Venues:** 41 raw venue strings requiring canonical stadium/city normalization (e.g., *M Chinnaswamy Stadium* vs *M.Chinnaswamy Stadium*).

### Known Missing Information & Data Quality Limitations
1. **Missing Biographical Metadata:** Cricsheet does **not** supply `date_of_birth`, `nationality`, `batting_style`, `bowling_style`, or explicit `role`. SuperScout keeps missing fields as `NULL` (never fabricated) and derives playing activity (`batter`, `bowler`, `all_rounder`, `wicketkeeper_batter`) strictly from observed match participation when no verified bio exists.
2. **Missing City on Neutral/UAE Venues:** 51 of 1,243 matches omit `info.city` (primarily UAE/neutral venues like Dubai/Sharjah/Abu Dhabi); city can be resolved from canonical venue mapping when known, or flagged as missing.
3. **Matches Without Direct Winner:** 25 matches have no single `outcome.winner` (16 ties resolved by Super Over/eliminator and 9 no-result matches).
4. **In-Match Role / Squad Lists vs Playing XI:** Cricsheet `info.players` records the Playing XI (plus Impact Player substitutions where applicable) per match, **not** unused bench players or auction prices. Auction prices remain outside Cricsheet's scope and are never fabricated.
5. **Attribution Requirement (ODC-By v1.0):** All public views and exports derived from this dataset must credit **Cricsheet (`https://cricsheet.org`)** under the ODC-By license.

