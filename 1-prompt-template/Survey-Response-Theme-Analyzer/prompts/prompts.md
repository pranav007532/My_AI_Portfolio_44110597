# AI Prompts Used in app.py

- **Model Used:** `openai/gpt-oss-20b` via Groq API
- **Data Rule:** Only the minimal required fields are sent to the LLM (never the full CSV). All counts, percentages, and averages are computed in Pandas.

---

## Prompt 1: Theme Discovery (AI Step 1)
**Purpose:** Read a small sample of up to 40 anonymized survey answers (`answer` column only) and propose 5 to 8 distinct, non-overlapping themes in strict JSON.

### System Prompt
> You are an expert survey analyst. Your job is to discover clear, distinct themes from open-ended survey responses. Return ONLY valid JSON with no extra text before or after.

### User Prompt
> Read this sample of {sample_size} open-ended survey answers and propose between 5 and 8 clear, distinct, non-overlapping themes.
>
> Rules:
> 1. Propose at least 5 and at most 8 themes.
> 2. Each theme name must be short (2 to 4 words), clear, and specific (for example: "Teaching & Academics", "Campus Wi-Fi & IT").
> 3. Do NOT include "Other" as one of the themes (we add "Other" automatically later).
> 4. Include a brief 1-sentence description for each theme.
> 5. Return STRICT valid JSON matching this exact format:
> {
>   "themes": [
>     {"name": "Theme Name", "description": "Short 1-sentence description of what belongs here."}
>   ]
> }
>
> Sample survey answers:
> {numbered_sample}

---

## Prompt 2: Batch Theme Assignment (AI Step 2)
**Purpose:** Classify survey responses in small batches (sending ONLY `response_id` and `answer`) so every answer gets exactly one approved theme or `"Other"`.

### System Prompt
> You are a strict survey response classifier. Assign every single response_id to EXACTLY ONE theme from the approved list. Never invent new theme names and never skip any response_id. Return ONLY valid JSON with no extra text.

### User Prompt (v2)
> Assign each survey response below to EXACTLY ONE theme from the Approved Themes list.
>
> Approved Themes with scope descriptions (return ONLY the exact theme name before the colon):
> {themes_bullet_list}
>
> Rules:
> 1. Every response_id in the input MUST appear once in your JSON output.
> 2. Use ONLY an exact theme name from the Approved Themes list above (never include the description).
> 3. If an answer mentions two topics, choose the single primary/most emphasized theme.
> 4. If an answer is vague, one word (like "Good." or "Fine."), empty, or does not fit any specific theme, assign "Other".
> 5. Return STRICT valid JSON in this exact format:
> {
>   "assignments": [
>     {"response_id": "RESP001", "theme": "Exact Theme Name"}
>   ]
> }
>
> Responses to classify (only response_id and answer):
> {batch_json_text}

---

## Prompt 3: Theme Report & Representative Quote Selection (AI Step 3)
**Purpose:** Write a concise theme report using Pandas-computed summary metrics and pick one `quote_response_id` per theme from up to 4 candidate answers (which Python then verifies verbatim against the DataFrame).

### System Prompt
> You are an expert survey report writer. Write clear, honest theme insights using ONLY the Pandas-computed statistics and candidate quotes provided. Never change any numbers and never invent quotes or response_ids. Return ONLY valid JSON with no extra text.

### User Prompt
> Create a concise Survey Theme Report based strictly on the Pandas-computed theme summaries below.
>
> Overall Survey Metrics (computed by Pandas):
> - Total Responses: {total_responses}
> - Overall Average Satisfaction: {overall_avg} / 5
>
> Rules:
> 1. Write a 2-3 sentence "executive_summary" highlighting the top themes and overall satisfaction.
> 2. For EVERY theme in the input list, include one entry in "theme_sections" using the EXACT theme name.
> 3. For each theme, write:
>    - "insight": 1-2 sentences summarizing what respondents said.
>    - "quote_response_id": pick the single most representative response_id from that theme's "candidate_quotes".
>    - "recommended_action": 1 short, practical suggestion for survey owners.
> 4. Do NOT invent any response_id or change any numbers.
> 5. Return STRICT valid JSON matching this exact format:
> {
>   "executive_summary": "2-3 sentence overall summary.",
>   "theme_sections": [
>     {
>       "theme": "Exact Theme Name",
>       "insight": "1-2 sentence takeaway.",
>       "quote_response_id": "RESP001",
>       "recommended_action": "1 practical next step."
>     }
>   ]
> }
>
> Theme summaries and candidate quotes:
> {payload_text}

---

## Prompt Change Log (v1 → v2)
- **Target Prompt:** Prompt 2 (`assign_batch_with_groq`)
- **Single Change Made:** Included each approved theme's 1-sentence scope description (from Step 1) and an explicit scope description for `"Other"` inside the `Approved Themes` bullet list (`- Theme Name: description`), instructing the classifier to return only the exact theme name before the colon.
- **Why:** In v1 baseline testing, Prompt 2 only passed bare theme names without scope definitions, causing boundary inconsistencies (e.g., exam-date communication going to `Teaching & Academics` instead of `Administration & Services`, and classroom projector feedback splitting across `Teaching & Academics` and `IT & Connectivity`).