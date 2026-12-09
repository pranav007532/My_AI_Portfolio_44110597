import os
import random
import pandas as pd

# Fix the random seed so we get the same clean dataset every time we run this
random.seed(42)

# Make sure the "data" folder exists relative to this script
BASE_DIR = os.path.dirname(os.path.abspath(__file__))
os.makedirs(os.path.join(BASE_DIR, "data"), exist_ok=True)

# Survey questions used across responses
QUESTIONS = [
    "What should the college improve most this semester?",
    "Share your feedback about campus facilities, classes, or services.",
    "What is working well, and what needs attention on campus?",
]

# Realistic synthetic survey answers grouped by natural topics
# Format: (answer_text, allowed_groups, satisfaction_range)
TOPIC_SAMPLES = [
    # Topic 1: Teaching & Academics
    ("Professors explain core concepts clearly, but we need more hands-on lab sessions.", ["Student", "Parent"], (3, 4)),
    ("The updated curriculum and practical mini-projects are helping students prepare for placements.", ["Student", "Staff", "Parent"], (4, 5)),
    ("Some lectures move too fast and notes are uploaded very late before exams.", ["Student"], (1, 2)),
    ("Faculty members are approachable and always willing to clear doubts after class.", ["Student", "Parent"], (4, 5)),
    ("We need more modern lab equipment and updated software tools for practical courses.", ["Student", "Staff"], (2, 3)),
    ("Guest lectures from industry experts were very useful this semester.", ["Student", "Staff"], (4, 5)),
    ("Internal assignment deadlines often clash with each other in the same week.", ["Student"], (2, 3)),

    # Topic 2: Campus Wi-Fi & IT Systems
    ("Campus Wi-Fi disconnects frequently in the lab block during online quizzes.", ["Student", "Staff"], (1, 2)),
    ("The student portal crashes whenever exam results or timetables are published.", ["Student", "Parent"], (1, 2)),
    ("Classroom projectors and audio systems work smoothly in most rooms now.", ["Student", "Staff"], (4, 5)),
    ("High-speed internet is needed in the hostel study rooms for coding assignments.", ["Student"], (2, 3)),
    ("IT support resolved my projector and login issue within ten minutes.", ["Staff"], (4, 5)),
    ("Wi-Fi login keeps asking for a password every hour, which interrupts research work.", ["Student", "Staff"], (2, 3)),

    # Topic 3: Canteen & Food Quality
    ("The canteen food is hygienic and affordable, though the lunch queue gets too long.", ["Student", "Staff"], (3, 4)),
    ("Please add healthier breakfast options and fresh fruits in the campus cafeteria.", ["Student", "Staff", "Parent"], (3, 4)),
    ("Canteen seating is insufficient during peak lunch hours between 12 and 1 PM.", ["Student"], (2, 3)),
    ("Food taste in the mess has improved a lot compared to last semester.", ["Student", "Parent"], (4, 5)),
    ("Drinking water coolers near the main block need regular cleaning and maintenance.", ["Student", "Staff", "Parent"], (1, 2)),
    ("Snacks are reasonably priced and the dining area is kept neat.", ["Student", "Staff"], (4, 5)),

    # Topic 4: Hostel & Transport
    ("College buses are usually on time, which gives parents peace of mind.", ["Parent", "Student"], (4, 5)),
    ("Morning bus route 4 is overcrowded and needs an extra shuttle during peak hours.", ["Student", "Parent"], (1, 2)),
    ("Hostel rooms are comfortable, but hot water supply fails on rainy mornings.", ["Student"], (2, 3)),
    ("Parking near the east gate gets chaotic when everyone arrives at 8:30 AM.", ["Student", "Staff"], (2, 3)),
    ("Transport staff are polite and follow safety rules strictly.", ["Parent", "Staff"], (4, 5)),
    ("Hostel maintenance requests for fans and lights take too many days to fix.", ["Student", "Parent"], (1, 2)),

    # Topic 5: Library & Study Spaces
    ("The central library is peaceful and well-organized for exam preparation.", ["Student", "Staff"], (4, 5)),
    ("Please extend library hours until 9 PM during end-semester exams.", ["Student"], (3, 4)),
    ("More copies of standard engineering reference books should be available to borrow.", ["Student", "Staff"], (2, 3)),
    ("Group discussion rooms in the library are great for working on team projects.", ["Student"], (4, 5)),
    ("Library air conditioning is often too weak on hot afternoons.", ["Student", "Staff"], (2, 3)),
    ("Online journal access from the library has been very helpful for final-year projects.", ["Student", "Staff"], (4, 5)),

    # Topic 6: Administration & Communication
    ("Exam schedules should be shared at least three weeks in advance so families can plan.", ["Parent", "Student"], (2, 3)),
    ("The online fee payment receipt system is smooth and saves a lot of time.", ["Parent", "Staff"], (4, 5)),
    ("Getting bonafide certificates from the admin office takes too many visits.", ["Student"], (1, 2)),
    ("Regular SMS and email updates on attendance keep parents well informed.", ["Parent"], (4, 5)),
    ("Clearer communication is needed whenever holiday or event dates change.", ["Student", "Staff", "Parent"], (2, 3)),
    ("The administrative staff helped us quickly during semester registration.", ["Student", "Parent"], (4, 5)),

    # Topic 7: Other / Extracurricular & Campus Environment
    ("The sports ground and basketball court are well maintained for evening practice.", ["Student"], (4, 5)),
    ("More cultural clubs and hackathons would make campus life even more engaging.", ["Student"], (3, 4)),
    ("Planting more shade trees along the main walkway made the campus look lovely.", ["Student", "Staff", "Parent"], (5, 5)),
    ("We need better medical first-aid availability near the sports complex.", ["Student", "Staff", "Parent"], (2, 3)),
]

# Extra sentence endings to create natural variety across 150 rows
EXTRA_NOTES = [
    "",
    "",
    " Overall, this matters a lot to us.",
    " Hope the management looks into this soon.",
    " Please keep up the good effort.",
    " Many of us noticed this during the semester.",
    " This would make daily campus life much smoother.",
]

# Guaranteed edge cases required for AI-37 testing (one-word, two-theme, and fake contact info)
EDGE_CASES = [
    # One-word answers
    ("Student", "Good.", 4),
    ("Parent", "Fine.", 3),
    ("Staff", "Average.", 3),
    # Answers fitting TWO themes at once
    ("Student", "The canteen lunch queue is too long and the campus Wi-Fi keeps disconnecting in the labs.", 2),
    ("Parent", "College buses are punctual, and the online fee payment portal is also very easy to use.", 5),
    ("Staff", "Library hours should be extended during exams, and lab computers need faster internet.", 3),
    # Fake synthetic contact info (zero real personal data) to test our privacy cleaner later
    ("Parent", "Please share exam dates earlier; you can reach me at demo.parent@example.com for feedback.", 2),
    ("Student", "Hostel water cooler on floor 2 is leaking, call 555-019-2834 for exact room details.", 1),
]

rows = []

# 1. Add the guaranteed edge cases
for group, answer_text, score in EDGE_CASES:
    rows.append({
        "respondent_group": group,
        "question": random.choice(QUESTIONS),
        "answer": answer_text,
        "satisfaction": score,
    })

# 2. Generate the remaining rows up to 150 total
while len(rows) < 150:
    base_answer, allowed_groups, (low, high) = random.choice(TOPIC_SAMPLES)
    group = random.choice(allowed_groups)
    score = random.randint(low, high)
    suffix = random.choice(EXTRA_NOTES)
    rows.append({
        "respondent_group": group,
        "question": random.choice(QUESTIONS),
        "answer": base_answer + suffix,
        "satisfaction": score,
    })

# Shuffle so edge cases and groups are mixed naturally
random.shuffle(rows)

# Add unique response_id from RESP001 to RESP150
final_records = []
for idx, row in enumerate(rows, start=1):
    final_records.append({
        "response_id": f"RESP{idx:03d}",
        "respondent_group": row["respondent_group"],
        "question": row["question"],
        "answer": row["answer"],
        "satisfaction": row["satisfaction"],
    })

# Save to data/survey_responses.csv
df = pd.DataFrame(final_records)
output_path = os.path.join(BASE_DIR, "data", "survey_responses.csv")
df.to_csv(output_path, index=False, encoding="utf-8")

print("Success! Created:", output_path)
print("Total rows:", len(df))
print("Columns:", list(df.columns))
print("\nCount by respondent_group:")
print(df["respondent_group"].value_counts().to_string())