import json
import os
import re
import time
import pandas as pd
import streamlit as st
from groq import Groq

# -----------------------------
# 1. Page Setup & Constants
# -----------------------------
st.set_page_config(
    page_title="Survey Response Theme Analyzer",
    page_icon="📊",
    layout="wide",
)

MODEL_NAME = "openai/gpt-oss-20b"

REQUIRED_COLUMNS = [
    "response_id",
    "respondent_group",
    "question",
    "answer",
    "satisfaction",
]

BASE_DIR = os.path.dirname(os.path.abspath(__file__))
SAMPLE_CSV_PATH = os.path.join(BASE_DIR, "data", "survey_responses.csv")


# -----------------------------
# 2. Helper Functions
# -----------------------------
def get_groq_api_key() -> str | None:
    """Safely read GROQ_API_KEY from Streamlit secrets, .env, or environment variables."""
    try:
        secret_key = st.secrets.get("GROQ_API_KEY")
        if secret_key:
            return str(secret_key).strip()
    except Exception:
        pass

    try:
        from dotenv import load_dotenv
        load_dotenv(os.path.join(BASE_DIR, ".env"))
        load_dotenv()
    except ImportError:
        env_path = os.path.join(BASE_DIR, ".env")
        if os.path.exists(env_path):
            with open(env_path, encoding="utf-8") as f:
                for raw_line in f:
                    line = raw_line.strip()
                    if not line or line.startswith("#") or "=" not in line:
                        continue
                    k, v = line.split("=", 1)
                    k = k.strip()
                    v = v.strip().strip('"').strip("'")
                    if k and k not in os.environ:
                        os.environ[k] = v

    env_key = os.getenv("GROQ_API_KEY")
    if env_key:
        return env_key.strip()
    return None


def mask_identifying_details(text: str) -> tuple[str, bool]:
    """Hide email addresses and phone numbers so personal info is never sent to AI."""
    original_text = str(text)

    cleaned = re.sub(
        r"\b[\w\.-]+@[\w\.-]+\.\w+\b",
        "[EMAIL REMOVED]",
        original_text,
    )

    cleaned = re.sub(
        r"(?<!\w)(?:\+\d{1,3}[-.\s]?)?(?:\(\d{3}\)|\d{3})[-.\s]?\d{3}[-.\s]?\d{4}\b",
        "[PHONE REMOVED]",
        cleaned,
    )

    was_modified = cleaned != original_text
    return cleaned, was_modified


def validate_and_prepare_data(df: pd.DataFrame) -> tuple[pd.DataFrame | None, str | None, int]:
    """Check required columns, clean empty spaces, and remove identifying details."""
    if df is None or df.empty:
        return None, "The uploaded CSV file is empty. Please upload a file with survey rows.", 0

    df.columns = [str(col).strip() for col in df.columns]

    missing_cols = [col for col in REQUIRED_COLUMNS if col not in df.columns]
    if missing_cols:
        return (
            None,
            f"Missing required column(s): {', '.join(missing_cols)}. "
            f"Your CSV must include: {', '.join(REQUIRED_COLUMNS)}.",
            0,
        )

    clean_df = df.copy()
    clean_df["response_id"] = clean_df["response_id"].fillna("").astype(str).str.strip()
    if (clean_df["response_id"] == "").any():
        return (
            None,
            "Blank values found in 'response_id'. Every survey row must have a non-empty unique response_id.",
            0,
        )
    clean_df["respondent_group"] = clean_df["respondent_group"].fillna("Unknown").astype(str).str.strip()
    clean_df["question"] = clean_df["question"].fillna("").astype(str).str.strip()
    clean_df["answer"] = clean_df["answer"].fillna("").astype(str).str.strip()
    clean_df["satisfaction"] = pd.to_numeric(clean_df["satisfaction"], errors="coerce")

    if clean_df["satisfaction"].isna().all():
        return None, "The 'satisfaction' column must contain numeric scores from 1 to 5.", 0

    # Ensure every response_id is unique so counts and lookups never collide
    if clean_df["response_id"].duplicated().any():
        return (
            None,
            "Duplicate values found in 'response_id'. Every survey row must have a unique response_id.",
            0,
        )

    masked_count = 0
    cleaned_answers = []
    for ans in clean_df["answer"]:
        cleaned_text, changed = mask_identifying_details(ans)
        cleaned_answers.append(cleaned_text)
        if changed:
            masked_count += 1

    clean_df["answer"] = cleaned_answers
    return clean_df, None, masked_count


def extract_json_from_text(raw_text: str) -> dict:
    """Safely pull a valid JSON object out of the AI's reply."""
    text = raw_text.strip()

    if text.startswith("```"):
        text = re.sub(r"^```(?:json)?\s*", "", text)
        text = re.sub(r"\s*```$", "", text)

    try:
        return json.loads(text)
    except json.JSONDecodeError:
        start = text.find("{")
        end = text.rfind("}")
        if start != -1 and end != -1 and end > start:
            return json.loads(text[start : end + 1])
        raise ValueError("The AI did not return valid JSON.")


def discover_themes_with_groq(client: Groq, sample_answers: list[str]) -> list[dict]:
    """AI Step 1: Ask Groq to propose 5 to 8 distinct themes from a sample of answers."""
    numbered_sample = "\n".join(
        f"{idx}. {ans}" for idx, ans in enumerate(sample_answers, start=1)
    )

    system_prompt = (
        "You are an expert survey analyst. "
        "Your job is to discover clear, distinct themes from open-ended survey responses. "
        "Return ONLY valid JSON with no extra text before or after."
    )

    user_prompt = f"""Read this sample of {len(sample_answers)} open-ended survey answers and propose between 5 and 8 clear, distinct, non-overlapping themes.

Rules:
1. Propose at least 5 and at most 8 themes.
2. Each theme name must be short (2 to 4 words), clear, and specific (for example: "Teaching & Academics", "Campus Wi-Fi & IT").
3. Do NOT include "Other" as one of the themes (we add "Other" automatically later).
4. Include a brief 1-sentence description for each theme.
5. Return STRICT valid JSON matching this exact format:
{{
  "themes": [
    {{"name": "Theme Name", "description": "Short 1-sentence description of what belongs here."}}
  ]
}}

Sample survey answers:
{numbered_sample}
"""

    response = client.chat.completions.create(
        model=MODEL_NAME,
        temperature=0.2,
        messages=[
            {"role": "system", "content": system_prompt},
            {"role": "user", "content": user_prompt},
        ],
    )

    raw_reply = response.choices[0].message.content or ""
    parsed = extract_json_from_text(raw_reply)

    themes = parsed.get("themes", [])
    if not isinstance(themes, list) or len(themes) == 0:
        raise ValueError("The AI returned JSON, but the 'themes' list was empty.")

    clean_themes = []
    seen_names = set()
    for item in themes:
        if isinstance(item, dict) and item.get("name"):
            name = str(item["name"]).strip()
            desc = str(item.get("description", "")).strip()
            if name and name.lower() != "other" and name.lower() not in seen_names:
                seen_names.add(name.lower())
                clean_themes.append({"name": name, "description": desc})

    if not clean_themes:
        raise ValueError("The AI returned no valid themes after filtering.")

    return clean_themes[:8]


def assign_batch_with_groq(
    client: Groq,
    batch_items: list[dict],
    allowed_themes: list[str],
    theme_descriptions: dict[str, str] | None = None,
) -> dict[str, str]:
    """AI Step 2: Assign exactly one approved theme (or 'Other') to every row in a batch."""
    desc_map = dict(theme_descriptions or {})
    desc_map.setdefault(
        "Other",
        "Vague, one-word, empty, or does not fit any specific theme above.",
    )
    themes_bullet_list = "\n".join(
        f"- {t}: {desc_map[t]}" if desc_map.get(t) else f"- {t}"
        for t in allowed_themes
    )
    batch_json_text = json.dumps(batch_items, ensure_ascii=False, indent=2)

    system_prompt = (
        "You are a strict survey response classifier. "
        "Assign every single response_id to EXACTLY ONE theme from the approved list. "
        "Never invent new theme names and never skip any response_id. "
        "Return ONLY valid JSON with no extra text."
    )

    user_prompt = f"""Assign each survey response below to EXACTLY ONE theme from the Approved Themes list.

Approved Themes with scope descriptions (return ONLY the exact theme name before the colon):
{themes_bullet_list}

Rules:
1. Every response_id in the input MUST appear once in your JSON output.
2. Use ONLY an exact theme name from the Approved Themes list above (never include the description).
3. If an answer mentions two topics, choose the single primary/most emphasized theme.
4. If an answer is vague, one word (like "Good." or "Fine."), empty, or does not fit any specific theme, assign "Other".
5. Return STRICT valid JSON in this exact format:
{{
  "assignments": [
    {{"response_id": "RESP001", "theme": "Exact Theme Name"}}
  ]
}}

Responses to classify (only response_id and answer):
{batch_json_text}
"""

    last_error = None
    for attempt in range(2):
        try:
            response = client.chat.completions.create(
                model=MODEL_NAME,
                temperature=0.0,
                messages=[
                    {"role": "system", "content": system_prompt},
                    {"role": "user", "content": user_prompt},
                ],
            )
            raw_reply = response.choices[0].message.content or ""
            parsed = extract_json_from_text(raw_reply)
            assignments_list = parsed.get("assignments", [])

            if not isinstance(assignments_list, list):
                raise ValueError("AI JSON did not contain an 'assignments' list.")

            batch_map = {}
            for entry in assignments_list:
                if isinstance(entry, dict) and entry.get("response_id"):
                    rid = str(entry["response_id"]).strip()
                    theme_val = str(entry.get("theme", "Other")).strip()
                    batch_map[rid] = theme_val
            return batch_map
        except Exception as e:
            last_error = e
            if attempt == 0:
                time.sleep(2.0)

    raise RuntimeError(f"Batch classification failed after retry: {last_error}")


def assign_all_responses_in_batches(
    client: Groq,
    df: pd.DataFrame,
    approved_themes: list[str],
    batch_size: int,
    theme_descriptions: dict[str, str] | None = None,
) -> tuple[pd.DataFrame, dict]:
    """Run batch assignment across the whole DataFrame and verify every single row in Python."""
    allowed_themes = approved_themes + ["Other"]
    allowed_lookup = {t.lower(): t for t in allowed_themes}

    total_rows = len(df)
    total_batches = (total_rows + batch_size - 1) // batch_size

    progress_bar = st.progress(0.0, text="Starting batch classification...")
    raw_assignments: dict[str, str] = {}

    for batch_idx in range(total_batches):
        start_i = batch_idx * batch_size
        end_i = min(start_i + batch_size, total_rows)
        batch_slice = df.iloc[start_i:end_i]

        batch_items = [
            {"response_id": row["response_id"], "answer": row["answer"]}
            for _, row in batch_slice.iterrows()
        ]

        progress_bar.progress(
            batch_idx / total_batches,
            text=f"Classifying batch {batch_idx + 1} of {total_batches} (rows {start_i + 1}–{end_i})...",
        )

        batch_result = assign_batch_with_groq(
            client, batch_items, allowed_themes, theme_descriptions=theme_descriptions
        )
        raw_assignments.update(batch_result)

        if batch_idx < total_batches - 1:
            time.sleep(0.5)

    progress_bar.progress(1.0, text="All batches classified! Running Python verification...")

    verified_themes = []
    invalid_fixed_count = 0
    missing_fixed_count = 0

    for rid in df["response_id"]:
        if rid not in raw_assignments:
            verified_themes.append("Other")
            missing_fixed_count += 1
        else:
            candidate = raw_assignments[rid].strip()
            matched_theme = allowed_lookup.get(candidate.lower())
            if matched_theme is not None:
                verified_themes.append(matched_theme)
            else:
                verified_themes.append("Other")
                invalid_fixed_count += 1

    tagged_df = df.copy()
    tagged_df["assigned_theme"] = verified_themes

    uploaded_count = len(df)
    assigned_count = int(tagged_df["assigned_theme"].notna().sum())
    all_valid = bool(tagged_df["assigned_theme"].isin(allowed_themes).all())

    verification_stats = {
        "uploaded_count": uploaded_count,
        "assigned_count": assigned_count,
        "all_valid": all_valid,
        "counts_match": uploaded_count == assigned_count,
        "invalid_fixed_count": invalid_fixed_count,
        "missing_fixed_count": missing_fixed_count,
        "allowed_themes": allowed_themes,
    }

    return tagged_df, verification_stats


def generate_theme_report_with_groq(
    client: Groq,
    tagged_df: pd.DataFrame,
) -> tuple[dict, str]:
    """AI Step 3: Build a Pandas-backed theme report with 1 verified real quote per theme."""
    total_responses = len(tagged_df)
    overall_avg = round(float(tagged_df["satisfaction"].mean()), 2)

    # 1. Compute ALL theme statistics strictly with Pandas before calling Groq
    theme_order = tagged_df["assigned_theme"].value_counts().index.tolist()
    theme_payload = []
    theme_lookup_rows: dict[str, dict[str, dict]] = {}

    for theme in theme_order:
        subset = tagged_df[tagged_df["assigned_theme"] == theme]
        count = int(len(subset))
        pct = round((count / total_responses) * 100, 1)
        avg_val = subset["satisfaction"].mean()
        avg_sat = round(float(avg_val), 2) if pd.notna(avg_val) else 0.0
        group_counts = subset["respondent_group"].value_counts().to_dict()

        # Pick up to 4 non-empty candidate quotes (never send the entire CSV!)
        non_empty_subset = subset[subset["answer"].str.len() > 0]
        candidates_df = non_empty_subset.head(4) if not non_empty_subset.empty else subset.head(1)

        candidates_list = []
        valid_id_map = {}
        for _, r in candidates_df.iterrows():
            rid = str(r["response_id"])
            item = {
                "response_id": rid,
                "respondent_group": str(r["respondent_group"]),
                "answer": str(r["answer"]),
            }
            candidates_list.append(item)
            valid_id_map[rid] = item

        theme_lookup_rows[theme] = valid_id_map
        theme_payload.append(
            {
                "theme": theme,
                "response_count": count,
                "percentage": pct,
                "avg_satisfaction": avg_sat,
                "group_counts": group_counts,
                "candidate_quotes": candidates_list,
            }
        )

    payload_text = json.dumps(theme_payload, ensure_ascii=False, indent=2)

    system_prompt = (
        "You are an expert survey report writer. "
        "Write clear, honest theme insights using ONLY the Pandas-computed statistics and candidate quotes provided. "
        "Never change any numbers and never invent quotes or response_ids. "
        "Return ONLY valid JSON with no extra text."
    )

    user_prompt = f"""Create a concise Survey Theme Report based strictly on the Pandas-computed theme summaries below.

Overall Survey Metrics (computed by Pandas):
- Total Responses: {total_responses}
- Overall Average Satisfaction: {overall_avg} / 5

Rules:
1. Write a 2-3 sentence "executive_summary" highlighting the top themes and overall satisfaction.
2. For EVERY theme in the input list, include one entry in "theme_sections" using the EXACT theme name.
3. For each theme, write:
   - "insight": 1-2 sentences summarizing what respondents said.
   - "quote_response_id": pick the single most representative response_id from that theme's "candidate_quotes".
   - "recommended_action": 1 short, practical suggestion for survey owners.
4. Do NOT invent any response_id or change any numbers.
5. Return STRICT valid JSON matching this exact format:
{{
  "executive_summary": "2-3 sentence overall summary.",
  "theme_sections": [
    {{
      "theme": "Exact Theme Name",
      "insight": "1-2 sentence takeaway.",
      "quote_response_id": "RESP001",
      "recommended_action": "1 practical next step."
    }}
  ]
}}

Theme summaries and candidate quotes:
{payload_text}
"""

    response = client.chat.completions.create(
        model=MODEL_NAME,
        temperature=0.2,
        messages=[
            {"role": "system", "content": system_prompt},
            {"role": "user", "content": user_prompt},
        ],
    )

    raw_reply = response.choices[0].message.content or ""
    parsed = extract_json_from_text(raw_reply)

    exec_summary = str(parsed.get("executive_summary", "")).strip()
    ai_sections = parsed.get("theme_sections", [])
    ai_by_theme = {}
    if isinstance(ai_sections, list):
        for sec in ai_sections:
            if isinstance(sec, dict) and sec.get("theme"):
                ai_by_theme[str(sec["theme"]).strip().lower()] = sec

    # 2. Strict Python Verification: pull every quote verbatim from Pandas using verified response_id
    verified_sections = []
    for item in theme_payload:
        theme_name = item["theme"]
        ai_sec = ai_by_theme.get(theme_name.lower(), {})
        chosen_id = str(ai_sec.get("quote_response_id", "")).strip()
        valid_map = theme_lookup_rows[theme_name]

        # Verify ID exists inside this exact theme; if AI hallucinated, fall back to first genuine row
        if chosen_id in valid_map:
            verified_quote_row = valid_map[chosen_id]
        else:
            verified_quote_row = next(iter(valid_map.values()))

        verified_sections.append(
            {
                "theme": theme_name,
                "response_count": item["response_count"],
                "percentage": item["percentage"],
                "avg_satisfaction": item["avg_satisfaction"],
                "group_counts": item["group_counts"],
                "insight": str(ai_sec.get("insight", "Summary generated from assigned survey responses.")).strip(),
                "quote_response_id": verified_quote_row["response_id"],
                "quote_group": verified_quote_row["respondent_group"],
                "quote_text": verified_quote_row["answer"],
                "recommended_action": str(ai_sec.get("recommended_action", "Review responses in this theme for follow-up.")).strip(),
            }
        )

    report_data = {
        "total_responses": total_responses,
        "overall_avg": overall_avg,
        "executive_summary": exec_summary,
        "sections": verified_sections,
    }

    # 3. Build a clean downloadable Markdown report using verified Pandas numbers & quotes
    md_lines = [
        "# Survey Response Theme Report",
        "",
        f"- **Total Responses Analyzed:** {total_responses}",
        f"- **Overall Average Satisfaction:** {overall_avg} / 5",
        f"- **Model Used:** `{MODEL_NAME}` via Groq API",
        "",
        "## Executive Summary",
        exec_summary,
        "",
        "## Theme Breakdown & Representative Quotes",
        "",
    ]

    for sec in verified_sections:
        group_str = ", ".join(f"{k}: {v}" for k, v in sec["group_counts"].items())
        md_lines.extend(
            [
                f"### {sec['theme']} ({sec['response_count']} responses | {sec['percentage']}% | Avg Satisfaction: {sec['avg_satisfaction']}/5)",
                f"- **By Group:** {group_str}",
                f"- **Insight:** {sec['insight']}",
                f"- **Representative Quote ({sec['quote_response_id']} — {sec['quote_group']}):** \"{sec['quote_text']}\"",
                f"- **Suggested Action:** {sec['recommended_action']}",
                "",
            ]
        )

    md_lines.extend(
        [
            "---",
            "*Note: All counts, percentages, and satisfaction averages were computed strictly with Pandas. "
            "Every representative quote was verified by response_id directly against the uploaded dataset.*",
        ]
    )

    return report_data, "\n".join(md_lines)


# -----------------------------
# 3. Main User Interface
# -----------------------------
st.title("📊 Survey Response Theme Analyzer")
st.write(
    "Upload open-ended survey responses in CSV format to view satisfaction scores, "
    "discover key themes with AI, and generate a structured theme report."
)

api_key = get_groq_api_key()
if not api_key:
    st.error(
        "GROQ_API_KEY not found! Please add it to `.streamlit/secrets.toml` or `.env` locally, "
        "or to Streamlit Community Cloud App Secrets."
    )
    st.stop()

client = Groq(api_key=api_key)

st.divider()
st.subheader("Step 1: Load Survey CSV")

col_upload, col_sample = st.columns([2, 1])

with col_upload:
    uploaded_file = st.file_uploader(
        "Upload your survey CSV file",
        type=["csv"],
        help="Required columns: response_id, respondent_group, question, answer, satisfaction",
    )

with col_sample:
    st.write("")
    use_sample = st.checkbox(
        "Use built-in sample CSV (data/survey_responses.csv)",
        value=True,
    )

raw_df = None
data_source_name = ""

if uploaded_file is not None:
    try:
        raw_df = pd.read_csv(uploaded_file)
        data_source_name = uploaded_file.name
    except pd.errors.EmptyDataError:
        st.error("The uploaded CSV file is completely empty.")
        st.stop()
    except Exception as e:
        st.error(f"Could not read the uploaded CSV file. Details: {e}")
        st.stop()
elif use_sample:
    if os.path.exists(SAMPLE_CSV_PATH):
        try:
            raw_df = pd.read_csv(SAMPLE_CSV_PATH)
            data_source_name = "data/survey_responses.csv"
        except Exception as e:
            st.error(f"Could not read the sample CSV file. Details: {e}")
            st.stop()
    else:
        st.error(
            f"Sample file not found at '{SAMPLE_CSV_PATH}'. "
            "Please run generate_data.py or upload your own CSV."
        )
        st.stop()
else:
    st.info("Please upload a CSV file or tick the checkbox to load the sample dataset.")
    st.stop()

df, error_message, masked_count = validate_and_prepare_data(raw_df)

if error_message:
    st.error(error_message)
    st.stop()

# Reset saved AI outputs if the user loads a different dataset
dataset_signature = f"{data_source_name}_{len(df)}"
if st.session_state.get("dataset_signature") != dataset_signature:
    st.session_state["dataset_signature"] = dataset_signature
    st.session_state["discovered_themes"] = []
    st.session_state["approved_themes"] = []
    st.session_state["tagged_df"] = None
    st.session_state["verification_stats"] = None
    st.session_state["theme_report_data"] = None
    st.session_state["theme_report_md"] = ""
    st.session_state["themes_version"] = st.session_state.get("themes_version", 0) + 1

st.success(f"Loaded **{len(df)}** survey responses from `{data_source_name}`.")

if masked_count > 0:
    st.info(
        f"🔒 Privacy Protection: Automatically removed email/phone details from "
        f"**{masked_count}** answer(s) before displaying or sending to AI."
    )

st.subheader("Data Preview")
st.dataframe(df)

# -----------------------------
# 4. Pandas Satisfaction Summary
# -----------------------------
st.divider()
st.subheader("Step 2: Satisfaction Averages by Group (Computed with Pandas)")

overall_avg = df["satisfaction"].mean()
total_responses = len(df)
num_groups = df["respondent_group"].nunique()

m1, m2, m3 = st.columns(3)
m1.metric("Total Responses", total_responses)
m2.metric("Overall Avg Satisfaction", f"{overall_avg:.2f} / 5")
m3.metric("Respondent Groups", num_groups)

group_summary = (
    df.groupby("respondent_group", as_index=False)
    .agg(
        Response_Count=("response_id", "count"),
        Avg_Satisfaction=("satisfaction", "mean"),
    )
    .sort_values(by="Avg_Satisfaction", ascending=False)
)
group_summary["Avg_Satisfaction"] = group_summary["Avg_Satisfaction"].round(2)

col_table, col_chart = st.columns(2)
with col_table:
    st.write("**Group Breakdown Table**")
    st.dataframe(group_summary)

with col_chart:
    st.write("**Average Satisfaction by Group**")
    st.bar_chart(group_summary.set_index("respondent_group")["Avg_Satisfaction"])

# -----------------------------
# 5. AI Step 1: Discover Themes
# -----------------------------
st.divider()
st.subheader("Step 3: Discover 5–8 Themes with Groq AI")
st.write(
    "Click the button below to send a small sample of non-empty answers to Groq "
    f"(`{MODEL_NAME}`) and propose 5 to 8 main themes."
)

non_empty_answers = df[df["answer"].str.len() > 0]["answer"]
max_sample = min(40, len(non_empty_answers))

if max_sample == 0:
    st.warning("No non-empty text answers were found in the CSV to analyze.")
    st.stop()

if max_sample <= 10:
    sample_size = max_sample
    st.caption(f"Using all {sample_size} non-empty answers as the discovery sample.")
else:
    sample_size = st.slider(
        "Sample size to send to AI for theme discovery (never sends the whole CSV):",
        min_value=10,
        max_value=max_sample,
        value=min(35, max_sample),
    )

if st.button("🔍 Discover Themes with AI", type="primary"):
    with st.spinner("Asking Groq AI to read the sample and propose 5–8 themes..."):
        try:
            sampled_list = non_empty_answers.sample(
                n=sample_size, random_state=42
            ).tolist()
            themes_found = discover_themes_with_groq(client, sampled_list)
            st.session_state["discovered_themes"] = themes_found
            st.session_state["themes_version"] = st.session_state.get("themes_version", 0) + 1
            st.session_state["tagged_df"] = None
            st.session_state["verification_stats"] = None
            st.session_state["theme_report_data"] = None
            st.session_state["theme_report_md"] = ""
            if len(themes_found) < 5:
                st.warning(
                    f"AI returned {len(themes_found)} themes (fewer than 5). "
                    "You can add more lines below before running Step 4."
                )
            else:
                st.success(f"Discovered **{len(themes_found)}** themes from {sample_size} sample answers!")
        except Exception as e:
            st.error(f"Could not discover themes from Groq API. Details: {e}")

if st.session_state.get("discovered_themes"):
    st.write("**Proposed Themes (AI Output):**")
    themes_df = pd.DataFrame(st.session_state["discovered_themes"])
    st.dataframe(themes_df)

    default_theme_text = "\n".join(
        t["name"] for t in st.session_state["discovered_themes"]
    )
    edited_themes_text = st.text_area(
        "Approved Theme List (one theme per line — you can edit, rename, or remove lines before Step 4; 'Other' is added automatically):",
        value=default_theme_text,
        height=180,
        key=f"themes_editor_{st.session_state.get('themes_version', 0)}",
    )

    approved_themes = [
        line.strip()
        for line in edited_themes_text.splitlines()
        if line.strip() and line.strip().lower() != "other"
    ]
    st.session_state["approved_themes"] = approved_themes
    st.caption(
        f"Approved themes ready for Step 4 ({len(approved_themes)} + 'Other'): "
        + ", ".join(approved_themes + ["Other"])
    )

# -----------------------------
# 6. AI Step 2: Batch Theme Assignment & Strict Verification
# -----------------------------
if st.session_state.get("approved_themes"):
    st.divider()
    st.subheader("Step 4: Assign Every Answer to One Theme (Batches + Count Check)")
    st.write(
        "Groq will classify every survey response in small batches (sending ONLY `response_id` "
        "and `answer`). Python/Pandas will then verify that every single row has 1 valid theme."
    )

    batch_size = st.slider(
        "Batch size (answers per Groq request):",
        min_value=10,
        max_value=30,
        value=25,
        step=5,
    )

    if st.button("🏷️ Assign Themes to All Answers", type="primary"):
        try:
            theme_descriptions = {
                t["name"]: t.get("description", "")
                for t in st.session_state.get("discovered_themes", [])
            }
            tagged_df, stats = assign_all_responses_in_batches(
                client=client,
                df=df,
                approved_themes=st.session_state["approved_themes"],
                batch_size=batch_size,
                theme_descriptions=theme_descriptions,
            )
            st.session_state["tagged_df"] = tagged_df
            st.session_state["verification_stats"] = stats
            st.session_state["theme_report_data"] = None
            st.session_state["theme_report_md"] = ""
        except Exception as e:
            st.error(f"Batch theme assignment failed. Details: {e}")

if st.session_state.get("tagged_df") is not None:
    tagged_df = st.session_state["tagged_df"]
    stats = st.session_state["verification_stats"]

    v1, v2, v3 = st.columns(3)
    v1.metric("Uploaded Answers", stats["uploaded_count"])
    v2.metric("Assigned Answers", stats["assigned_count"])
    v3.metric(
        "Critical Rule Check",
        "PASS ✅" if (stats["counts_match"] and stats["all_valid"]) else "FAIL ❌",
    )

    if stats["counts_match"] and stats["all_valid"]:
        st.success(
            f"Verified by Python/Pandas: All **{stats['assigned_count']} / {stats['uploaded_count']}** "
            "answers are assigned to exactly one approved theme or 'Other'."
        )
    else:
        st.error("Verification mismatch detected! Please re-run theme assignment.")

    if stats["invalid_fixed_count"] > 0 or stats["missing_fixed_count"] > 0:
        st.warning(
            f"Auto-correction applied: {stats['invalid_fixed_count']} invalid theme name(s) "
            f"and {stats['missing_fixed_count']} missing ID(s) were safely mapped to 'Other'."
        )

    # -----------------------------
    # 7. Output & Display: Theme Frequency Chart by Group
    # -----------------------------
    st.divider()
    st.subheader("Step 5: Theme Frequency by Respondent Group (Computed with Pandas)")

    theme_counts = (
        tagged_df.groupby("assigned_theme", as_index=False)
        .agg(
            Response_Count=("response_id", "count"),
            Avg_Satisfaction=("satisfaction", "mean"),
        )
        .sort_values(by="Response_Count", ascending=False)
    )
    theme_counts["Avg_Satisfaction"] = theme_counts["Avg_Satisfaction"].round(2)

    # Crosstab counts how many answers each respondent group gave per theme
    theme_by_group = pd.crosstab(
        tagged_df["assigned_theme"],
        tagged_df["respondent_group"],
    )
    theme_by_group = theme_by_group.loc[theme_counts["assigned_theme"]]

    col_freq_chart, col_freq_table = st.columns([3, 2])
    with col_freq_chart:
        st.write("**Theme Frequency Chart by Respondent Group**")
        st.bar_chart(theme_by_group)

    with col_freq_table:
        st.write("**Theme Counts & Satisfaction Summary**")
        st.dataframe(theme_counts)

    with st.expander("View Exact Theme × Group Count Table"):
        st.dataframe(theme_by_group)

    st.write("**Theme-Tagged Responses Table (Pandas Filters):**")
    f_col1, f_col2, f_col3 = st.columns(3)
    with f_col1:
        theme_options = sorted(tagged_df["assigned_theme"].unique().tolist())
        selected_themes = st.multiselect(
            "Filter by Theme:",
            options=theme_options,
            default=theme_options,
        )
    with f_col2:
        group_options = sorted(tagged_df["respondent_group"].unique().tolist())
        selected_groups = st.multiselect(
            "Filter by Respondent Group:",
            options=group_options,
            default=group_options,
        )
    with f_col3:
        keyword_query = st.text_input(
            "Search answer text:",
            placeholder="e.g. Wi-Fi, canteen, Good.",
        )

    filtered_df = tagged_df[
        tagged_df["assigned_theme"].isin(selected_themes)
        & tagged_df["respondent_group"].isin(selected_groups)
    ]
    if keyword_query.strip():
        filtered_df = filtered_df[
            filtered_df["answer"].str.contains(
                keyword_query.strip(), case=False, na=False, regex=False
            )
        ]

    st.caption(f"Showing **{len(filtered_df)}** of **{len(tagged_df)}** responses (filtered with Pandas).")
    st.dataframe(filtered_df)

    # Download button for the full Theme-Tagged CSV
    csv_bytes = tagged_df.to_csv(index=False).encode("utf-8")
    st.download_button(
        label="⬇️ Download Full Theme-Tagged CSV",
        data=csv_bytes,
        file_name="theme_tagged_responses.csv",
        mime="text/csv",
    )

    # -----------------------------
    # 8. AI Step 3: Theme Report with 1 Verified Quote per Theme
    # -----------------------------
    st.divider()
    st.subheader("Step 6: Generate Theme Report with Representative Quotes")
    st.write(
        "Groq will write a summary report using our Pandas counts and select **one representative "
        "quote per theme**, which Python verifies directly against your dataset."
    )

    if st.button("📝 Generate Theme Report", type="primary"):
        with st.spinner("Generating theme report and verifying quotes with Pandas..."):
            try:
                report_data, report_md = generate_theme_report_with_groq(client, tagged_df)
                st.session_state["theme_report_data"] = report_data
                st.session_state["theme_report_md"] = report_md
                st.success("Theme report generated and every quote verified against the dataset!")
            except Exception as e:
                st.error(f"Could not generate theme report. Details: {e}")

    if st.session_state.get("theme_report_data"):
        report_data = st.session_state["theme_report_data"]
        report_md = st.session_state["theme_report_md"]

        st.info(f"**Executive Summary:** {report_data['executive_summary']}")

        # Display clean result cards for every theme
        for sec in report_data["sections"]:
            with st.container(border=True):
                c1, c2 = st.columns([3, 1])
                with c1:
                    st.markdown(f"#### {sec['theme']}")
                with c2:
                    st.markdown(
                        f"**{sec['response_count']} responses** ({sec['percentage']}%) | "
                        f"Avg: **{sec['avg_satisfaction']}/5**"
                    )
                st.write(sec["insight"])
                st.markdown(
                    f"> *\"{sec['quote_text']}\"*  \n"
                    f"— **{sec['quote_response_id']}** ({sec['quote_group']})"
                )
                st.caption(f"Suggested Action: {sec['recommended_action']}")

        st.download_button(
            label="⬇️ Download Theme Report (.md)",
            data=report_md.encode("utf-8"),
            file_name="survey_theme_report.md",
            mime="text/markdown",
        )

# -----------------------------
# 9. Responsible AI Note
# -----------------------------
st.divider()
st.caption(
    "Responsible AI Note: Do not upload real personal or confidential data. "
    "All counts, percentages, and satisfaction averages are calculated directly in Python/Pandas, "
    "only minimal required columns are sent to Groq in batches, contact details are automatically "
    "masked before AI analysis, and every report quote is verified by response_id against the CSV."
)