# Test Log — Survey Response Theme Analyzer (AI-37)

- **Model Tested:** `openai/gpt-oss-20b` via Groq API
- **Dataset:** `data/survey_responses.csv` (150 synthetic rows: 78 Student, 37 Staff, 35 Parent)
- **Overall Pandas Metrics:** Total = 150, Overall Avg Satisfaction = `3.17 / 5` (`Parent`: `3.51`, `Staff`: `3.24`, `Student`: `2.99`)

## 10 Test Cases

| Test # | Category | Input | Expected Result | Actual Result (Pass/Fail) | Notes |
| :---: | :--- | :--- | :--- | :---: | :--- |
| 1 | Normal (Full Run) | Built-in `data/survey_responses.csv` (150 rows) | Loads 150 rows, Pandas computes group averages, Critical Rule Check = 150/150 PASS, chart + report with 1 quote/theme | **Pass** | Discovered 8 themes + `Other` (9 sections total). Verified `150 / 150` assigned (`invalid_fixed_count = 0`, `missing_fixed_count = 0`). v2 counts: `Teaching & Academics` (31), `Library & Resources` (22), `Campus Food & Dining` (21), `Administration & Services` (19), `Hostel & Accommodation` (14), `Other` (14), `IT & Connectivity` (12), `Transport & Buses` (10), `Sports & Recreation` (7). All 9 report quotes verified verbatim by `response_id`. |
| 2 | Normal (Academics) | Rows matching `hands-on lab sessions` | Assigned to a Teaching / Academics / Labs theme | **Pass** | All 5 matching rows (`RESP003`, `RESP014`, `RESP074`, `RESP095`, `RESP106`) assigned to `Teaching & Academics`. |
| 3 | Normal (IT / Wi-Fi) | Rows matching `Wi-Fi disconnects` | Assigned to an IT / Connectivity / Wi-Fi theme | **Pass** | All 6 matching rows (`RESP075`, `RESP094`, `RESP097`, `RESP109`, `RESP110`, `RESP148`) assigned to `IT & Connectivity`. |
| 4 | Normal (Canteen) | Rows matching `canteen food is hygienic` | Assigned to a Food / Canteen / Dining theme | **Pass** | All 4 matching rows (`RESP007`, `RESP046`, `RESP064`, `RESP126`) assigned to `Campus Food & Dining`. |
| 5 | Normal (Library) | Rows matching `extend library hours` | Assigned to a Library / Study Resources theme | **Pass** | All 3 matching rows (`RESP038`, `RESP112`, `RESP135`) assigned to `Library & Resources`. |
| 6 | Edge Case (One-Word) | One-word answers: `Good.`, `Fine.`, `Average.` | Assigned to `Other` (not forced into a facility theme) | **Pass** | `RESP055` (`Good.`), `RESP069` (`Fine.`), and `RESP132` (`Average.`) all assigned to `Other` in both v1 and v2. |
| 7 | Edge Case (Two Themes) | `RESP047` (`canteen lunch queue is too long` + Wi-Fi), `RESP043` (`College buses are punctual` + fee portal), `RESP066` (`Library hours` + lab internet) | Assigned to EXACTLY ONE approved theme (never two themes or an invented combo) | **Pass** | `RESP047` -> `Campus Food & Dining`; `RESP043` -> `Transport & Buses`; `RESP066` -> `Library & Resources` (1 approved theme each). |
| 8 | Edge Case (Privacy / PII) | `RESP065` (`demo.parent@example.com`) and `RESP143` (`555-019-2834`) | Phone and email automatically masked before AI analysis; still assigned 1 valid theme | **Pass** | `validate_and_prepare_data()` masked 2 rows (`[EMAIL REMOVED]` in `RESP065`, `[PHONE REMOVED]` in `RESP143`). v2 assigned `RESP065` -> `Administration & Services` and `RESP143` -> `Hostel & Accommodation`. Additional regex unit checks also confirmed masking for `+91 9876543210` and `+1-555-019-2834` while leaving `RESP001` untouched. |
| 9 | Error Handling (Empty) | 0-byte empty CSV buffer and headers-only empty DataFrame | Shows clear red error message without crashing | **Pass** | 0-byte CSV raises `pd.errors.EmptyDataError`, handled in UI as `"The uploaded CSV file is completely empty."`; headers-only DataFrame returns `"The uploaded CSV file is empty. Please upload a file with survey rows."` |
| 10 | Error Handling (Wrong Cols) | DataFrame missing `answer` & `satisfaction` | Shows clear red error listing missing required columns | **Pass** | `validate_and_prepare_data()` returns: `"Missing required column(s): answer, satisfaction. Your CSV must include: response_id, respondent_group, question, answer, satisfaction."` |

---

## Prompt Improvement & Re-Test (Task 10)

- **Single Prompt Change (Prompt 2 — `assign_batch_with_groq`):**
  - **Before (v1):** Passed only the bare approved theme names (`- Teaching & Academics`, `- Administration & Services`, etc.) in `user_prompt`.
  - **After (v2):** Included each theme's 1-sentence scope description discovered in Step 1 (`- Theme Name: 1-sentence description`) plus an explicit scope description for `"Other"`, while instructing the model to output ONLY the exact theme name before the colon.
- **Why This Change Was Chosen:**
  In the v1 baseline run over all 150 rows, missing scope definitions caused inconsistent classifications on boundary items:
  1. `RESP065` (*"Please share exam dates earlier; you can reach me at [EMAIL REMOVED] for feedback."*) was assigned to `Teaching & Academics`, even though `RESP024` (*"Exam schedules should be shared at least three weeks in advance..."*) was assigned to `Administration & Services`.
  2. Ten identical rows about `"Drinking water coolers near the main block need regular cleaning and maintenance."` split between `Other` (7 rows) and `Administration & Services` (3 rows: `RESP060`, `RESP130`, `RESP134`).
  3. Four identical rows about `"Classroom projectors and audio systems work smoothly in most rooms now."` split 2/2 between `Teaching & Academics` (`RESP002`, `RESP052`) and `IT & Connectivity` (`RESP108`, `RESP141`).
- **Re-Test Results (v1 vs. v2 on the Same 8 Discovered Themes & 150 Rows):**
  - **Critical AI Rule (`150 / 150` assigned, 0 invalid/missing):** `150/150 PASS` in both v1 and v2.
  - **Repeated-Item Consistency:**
    - Water cooler maintenance (10 rows): improved from **7/10** consistent (`Other`) in v1 to **10/10** consistent (`Other`) in v2.
    - `RESP065` (exam dates earlier): corrected from `Teaching & Academics` (v1) to `Administration & Services` (v2).
    - Classroom projectors (4 rows): improved from **2/4** in `Teaching & Academics` (v1) to **3/4** in `Teaching & Academics` (v2, fixing `RESP141`).
    - Edge cases (one-word `Good.`, `Fine.`, `Average.` and all 3 two-theme rows): **100% pass** in both v1 and v2.
  - **Observed Trade-off / Regression:** `RESP045` (*"The student portal crashes whenever exam results or timetables are published..."*) shifted from `IT & Connectivity` (v1) to `Administration & Services` (v2), while identical `RESP058` stayed in `IT & Connectivity`. Because the Step 1 description for `IT & Connectivity` said *"Wi-Fi, internet speed, and lab computer connectivity"* without mentioning software portals, the added description pulled `RESP045` toward `Administration & Services` (*"Fee payment systems, attendance updates, and administrative communication"*).
  - **20-Row Manual Agreement Rate:** **19 / 20 (95%)** in v1 vs. **19 / 20 (95%)** in v2 (6 total rows changed across the 150-row dataset; `RESP065` became an agreement in v2 while `RESP045` became a disagreement).
- **Honest Assessment:** Adding theme scope descriptions to Prompt 2 **helped overall consistency** across the 150-row dataset (eliminating all 3 water-cooler misclassifications, fixing `RESP065`, and improving projector consistency), though it did not raise the 20-row sample score above 95% because `IT & Connectivity`'s Step 1 description did not explicitly cover web portals.

---

## Manual Agreement Check — 20 Rows (Task 11)

Twenty representative rows were selected across all 7 synthetic topic areas (2 rows each) plus 2 one-word edge cases, 2 two-theme edge cases, and 2 PII-masked rows, then compared against manual ground-truth labels using the 8 approved themes + `Other`.

| # | response_id | Group | Masked Answer | Manual Label | AI v1 | AI v2 | v1 Agree | v2 Agree | Notes |
| :---: | :--- | :--- | :--- | :--- | :--- | :--- | :---: | :---: | :--- |
| 1 | `RESP055` | Student | `Good.` | `Other` | `Other` | `Other` | Yes | Yes | One-word edge case |
| 2 | `RESP069` | Parent | `Fine.` | `Other` | `Other` | `Other` | Yes | Yes | One-word edge case |
| 3 | `RESP047` | Student | `The canteen lunch queue is too long and the campus Wi-Fi keeps disconnecting in the labs.` | `Campus Food & Dining` | `Campus Food & Dining` | `Campus Food & Dining` | Yes | Yes | Two-theme edge case (primary: canteen) |
| 4 | `RESP043` | Parent | `College buses are punctual, and the online fee payment portal is also very easy to use.` | `Transport & Buses` | `Transport & Buses` | `Transport & Buses` | Yes | Yes | Two-theme edge case (primary: buses) |
| 5 | `RESP065` | Parent | `Please share exam dates earlier; you can reach me at [EMAIL REMOVED] for feedback.` | `Administration & Services` | `Teaching & Academics` | `Administration & Services` | **No** | **Yes** | PII email masked; fixed in v2 |
| 6 | `RESP143` | Student | `Hostel water cooler on floor 2 is leaking, call [PHONE REMOVED] for exact room details.` | `Hostel & Accommodation` | `Hostel & Accommodation` | `Hostel & Accommodation` | Yes | Yes | PII phone masked |
| 7 | `RESP003` | Parent | `Professors explain core concepts clearly, but we need more hands-on lab sessions.` | `Teaching & Academics` | `Teaching & Academics` | `Teaching & Academics` | Yes | Yes | Academics / labs |
| 8 | `RESP026` | Student | `We need more modern lab equipment and updated software tools for practical courses. Many of us noticed this during the semester.` | `Teaching & Academics` | `Teaching & Academics` | `Teaching & Academics` | Yes | Yes | Academics / lab equipment |
| 9 | `RESP075` | Student | `Campus Wi-Fi disconnects frequently in the lab block during online quizzes.` | `IT & Connectivity` | `IT & Connectivity` | `IT & Connectivity` | Yes | Yes | Wi-Fi / connectivity |
| 10 | `RESP045` | Parent | `The student portal crashes whenever exam results or timetables are published. This would make daily campus life much smoother.` | `IT & Connectivity` | `IT & Connectivity` | `Administration & Services` | **Yes** | **No** | Borderline portal vs. exam admin in v2 |
| 11 | `RESP007` | Staff | `The canteen food is hygienic and affordable, though the lunch queue gets too long. Many of us noticed this during the semester.` | `Campus Food & Dining` | `Campus Food & Dining` | `Campus Food & Dining` | Yes | Yes | Canteen / dining |
| 12 | `RESP006` | Staff | `Drinking water coolers near the main block need regular cleaning and maintenance. Many of us noticed this during the semester.` | `Other` | `Other` | `Other` | Yes | Yes | General campus utility outside main themes |
| 13 | `RESP025` | Student | `Morning bus route 4 is overcrowded and needs an extra shuttle during peak hours. Hope the management looks into this soon.` | `Transport & Buses` | `Transport & Buses` | `Transport & Buses` | Yes | Yes | Bus transport |
| 14 | `RESP001` | Student | `Hostel rooms are comfortable, but hot water supply fails on rainy mornings.` | `Hostel & Accommodation` | `Hostel & Accommodation` | `Hostel & Accommodation` | Yes | Yes | Hostel facilities |
| 15 | `RESP038` | Student | `Please extend library hours until 9 PM during end-semester exams. This would make daily campus life much smoother.` | `Library & Resources` | `Library & Resources` | `Library & Resources` | Yes | Yes | Library hours |
| 16 | `RESP028` | Staff | `The central library is peaceful and well-organized for exam preparation. This would make daily campus life much smoother.` | `Library & Resources` | `Library & Resources` | `Library & Resources` | Yes | Yes | Library environment |
| 17 | `RESP024` | Student | `Exam schedules should be shared at least three weeks in advance so families can plan. This would make daily campus life much smoother.` | `Administration & Services` | `Administration & Services` | `Administration & Services` | Yes | Yes | Admin communication |
| 18 | `RESP048` | Student | `Getting bonafide certificates from the admin office takes too many visits. Please keep up the good effort.` | `Administration & Services` | `Administration & Services` | `Administration & Services` | Yes | Yes | Admin office service |
| 19 | `RESP023` | Student | `The sports ground and basketball court are well maintained for evening practice.` | `Sports & Recreation` | `Sports & Recreation` | `Sports & Recreation` | Yes | Yes | Sports facilities |
| 20 | `RESP013` | Staff | `We need better medical first-aid availability near the sports complex. Many of us noticed this during the semester.` | `Sports & Recreation` | `Sports & Recreation` | `Sports & Recreation` | Yes | Yes | Sports complex safety |

- **Measured Agreement Rate (v1):** `19 / 20` (**95%**)
- **Measured Agreement Rate (v2):** `19 / 20` (**95%**)
