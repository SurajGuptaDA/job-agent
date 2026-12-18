import re

def score(profile: dict, job: dict) -> float:
    """0-100: skill overlap (70%) + title match (30%)."""
    text = f"{job['title']} {job.get('description') or ''}".lower()
    skills = profile["skills"]
    hit = sum(1 for s in skills if re.search(r"(?<![\w+#])" + re.escape(s) + r"(?![\w+#])", text))
    skill_part = min(hit / max(min(len(skills), 8), 1), 1.0)
    title = job["title"].lower()
    title_part = 1.0 if any(t in title for t in profile["titles"]) else 0.0
    return round(100 * (0.7 * skill_part + 0.3 * title_part), 1)
