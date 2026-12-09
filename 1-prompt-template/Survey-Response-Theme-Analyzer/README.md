# Survey Response Theme Analyzer (AI-37)

A **Streamlit + Groq API + Pandas** application for T.I.M.E. Placement Training (Generative AI · Mini-Project 37) that transforms open-ended survey responses into structured themes, verified response counts, group-level satisfaction metrics, and representative quotes in minutes.

---

## 1. Problem & Dataset Source

- **Problem:** Survey owners often receive hundreds of open-ended text responses across multiple stakeholder groups. Manually coding every response into themes, counting frequencies, and pulling representative quotes is slow and error-prone.
- **Solution:** Upload a survey CSV (or use the included 150-row sample), automatically mask contact details, compute satisfaction averages with Pandas, discover 5–8 themes via Groq, classify **every single row** into exactly one theme (or `Other`), and export a Pandas-verified theme report with one real quote per theme.
- **Dataset Source:** `data/survey_responses.csv` — **150 synthetic campus survey responses** generated reproducibly by `generate_data.py` (`random.seed(42)`), containing **78 Student**, **37 Staff**, and **35 Parent** rows with zero real personal or confidential data.

| Column | Description |
| :--- | :--- |
| `response_id` | Unique identifier (`RESP001`–`RESP150`) |
| `respondent_group` | `Student`, `Staff`, or `Parent` |
| `question` | Survey prompt text |
| `answer` | Open-ended response text (includes synthetic edge cases) |
| `satisfaction` | Numeric score (`1`–`5`) |

- **Pandas Summary on `data/survey_responses.csv`:** Overall average satisfaction is **3.17 / 5** (`Parent`: **3.51**, `Staff`: **3.24**, `Student`: **2.99**).

---

## 2. AI Workflow & Prompts

All prompts are documented verbatim in [`prompts/prompts.md`](prompts/prompts.md).

1. **CSV Validation & PII Masking (Python / Pandas):**
   - Validates non-empty CSV, required columns, numeric `satisfaction`, and non-blank unique `response_id`s.
   - Automatically masks email addresses (`[EMAIL REMOVED]`) and phone numbers (`[PHONE REMOVED]`) before display or LLM calls.
   - Computes overall and per-group satisfaction averages strictly with Pandas.
2. **Prompt 1 — Theme Discovery (Groq API):**
   - Sends only a small sample of up to 40 anonymized `answer` strings (default 35; never the full CSV) and requests 5–8 distinct themes (`name` + `description`) in strict JSON.
   - Users can review and edit the approved theme list in the UI before classification.
3. **Prompt 2 — Batch Theme Assignment & Critical AI Rule Check (Groq API + Python):**
   - Sends only `response_id` and `answer` in batches (default 25 rows/request) along with the approved themes and their scope descriptions.
   - Enforces the **Critical AI Rule** in Python: every uploaded row is verified to have **exactly one** valid approved theme or `Other` (`uploaded_count == assigned_count == 150`), auto-mapping any missing/invalid entries to `Other`.
4. **Output, Pandas Filters & Prompt 3 — Theme Report (Pandas + Groq API):**
   - Computes theme frequency by `respondent_group` (`pd.crosstab`), theme satisfaction averages, and interactive table filters (by theme, respondent group, and keyword search) strictly in Pandas.
   - Sends Pandas-computed per-theme metrics and up to 4 candidate quotes per theme to Groq to write insights and pick 1 `quote_response_id` per theme, which Python then verifies verbatim against `tagged_df`.
   - Exports both `theme_tagged_responses.csv` and `survey_theme_report.md`.

---

## 3. Model Name Used

- **Model:** `openai/gpt-oss-20b` via the **Groq API** (`groq` Python SDK)
- **Temperatures:** `0.2` for theme discovery and report writing; `0.0` for deterministic batch classification.

---

## 4. Test Results (Pass / Fail)

Full details and exact outputs for all 10 tests are recorded in [`test-log.md`](test-log.md).

- **Summary:** **10 / 10 Passed** on `data/survey_responses.csv` and error-handling inputs:
  - **Normal Pipeline & Topic Checks (Tests 1–5):** Full 150-row run achieved **150 / 150 PASS** (`0` invalid or missing IDs), generated 9 verified report sections (8 discovered themes + `Other`), and accurately classified Academics, Wi-Fi/IT, Canteen, and Library responses.
  - **One-Word Edge Cases (Test 6):** `Good.` (`RESP055`), `Fine.` (`RESP069`), and `Average.` (`RESP132`) all mapped cleanly to `Other`.
  - **Two-Theme Edge Cases (Test 7):** Multi-topic answers (`RESP047`, `RESP043`, `RESP066`) were each assigned to **exactly one** primary approved theme.
  - **Privacy / PII Masking (Test 8):** Synthetic email (`RESP065`) and phone (`RESP143`) were masked to `[EMAIL REMOVED]` and `[PHONE REMOVED]` prior to AI calls and still classified cleanly.
  - **Error Handling (Tests 9–10):** Empty 0-byte CSVs, headers-only CSVs, and CSVs missing required columns (`answer`, `satisfaction`) all triggered clear error messages without crashing.

---

## 5. Improvement & Re-Test

- **Single Prompt Change (`v1` → `v2` in Prompt 2):** Added each approved theme's 1-sentence scope description from Step 1 (plus a clear scope description for `Other`) into `assign_batch_with_groq()`, instructing the model to return only the exact theme name before the colon.
- **Before vs. After (150-Row Run on Fixed 8 Themes):**
  - **Critical Rule Check:** `150 / 150 PASS` in both `v1` and `v2` (`0` invalid/missing fixes).
  - **Repeated-Item Consistency:**
    - `"Drinking water coolers near the main block..."` (10 identical rows): improved from **7 / 10** in `Other` (`v1`) to **10 / 10** (`v2`).
    - `RESP065` (*"Please share exam dates earlier..."*): corrected from `Teaching & Academics` (`v1`) to `Administration & Services` (`v2`).
    - `"Classroom projectors and audio systems..."` (4 rows): improved from **2 / 4** (`v1`) to **3 / 4** (`v2`) in `Teaching & Academics`.
  - **Honest Assessment:** The change improved classification consistency across repeated and boundary responses overall, while keeping the 20-row manual agreement rate at **95% (19 / 20)** in both `v1` and `v2` (`RESP065` improved to an agreement in `v2`, while borderline portal-crash row `RESP045` shifted from `IT & Connectivity` to `Administration & Services` because Step 1's `IT & Connectivity` description focused on Wi-Fi/lab connectivity rather than software portals).

---

## 6. Responsible AI Checks

- **No Real Personal Data:** Uses a 100% synthetic dataset (`generate_data.py`), and `app.py` reminds users never to upload real personal or confidential data.
- **Automatic PII Masking:** Regex sanitization strips email addresses and phone numbers (including international `+` prefixes) before UI preview or Groq API requests.
- **Zero Hallucinated Metrics or Quotes:** All counts, percentages, crosstabs, averages, and table filters are computed in Pandas. Every report quote is selected by `response_id` and verified verbatim against the DataFrame.
- **Minimal Context Sent to LLM:** Never pastes the whole CSV into a prompt; discovery uses ≤40 `answer` strings, classification sends only `response_id` + `answer` in batches, and reporting sends only aggregate Pandas stats + ≤4 candidate quotes per theme.
- **Manual Agreement Audit:** Manually reviewed **20 stratified rows** (all 7 topic areas + one-word, two-theme, and PII edge cases) — measured agreement rate: **19 / 20 (95%)**. See [`test-log.md`](test-log.md).

---

## 7. Live App Link & Local Setup

- **Live Streamlit Community Cloud App:** https://myaiportfolio44110597-kkkak2z5paodr2apkwdzfo.streamlit.app/

### Run Locally

1. Install dependencies:
   ```bash
   pip install -r requirements.txt
   ```
2. Configure `GROQ_API_KEY` using **either** `.env` (see `.env.example`) **or** `.streamlit/secrets.toml`:
   ```toml
   # .streamlit/secrets.toml
   GROQ_API_KEY = "your_groq_api_key_here"
   ```
   *(Never commit `.env` or `.streamlit/secrets.toml` — both are excluded by `.gitignore`.)*
3. Launch the app:
   ```bash
   streamlit run app.py
   ```

### Deploy to Streamlit Community Cloud

1. Push this repository to GitHub (confirm `.streamlit/secrets.toml` and `.env` are not tracked).
2. Create a new app on Streamlit Community Cloud with the main file path set to `1-prompt-template/Survey-Response-Theme-Analyzer/app.py` (`requirements.txt` and `data/survey_responses.csv` live alongside it and resolve relative to `app.py`).
3. In **App Settings → Secrets**, add `GROQ_API_KEY = "your_actual_groq_key"`.
