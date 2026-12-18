import re
from pypdf import PdfReader
import docx

SKILL_LIST = ["python","sql","excel","tableau","power bi","pandas","numpy","scikit-learn","tensorflow","pytorch",
  "machine learning","deep learning","nlp","statistics","react","node.js","javascript","typescript","html","css",
  "java","c++","c#","go","rust","django","flask","fastapi","spring","mongodb","postgresql","mysql","aws","azure",
  "gcp","docker","kubernetes","git","linux","rest api","data analysis","data visualization","etl","spark",
  "hadoop","airflow","looker","next.js","tailwind","redux","graphql"]

TITLES = ["data analyst","business analyst","data scientist","machine learning engineer","software engineer",
  "software developer","web developer","frontend developer","backend developer","full stack developer","ml engineer"]

def extract_text(path: str) -> str:
    if path.lower().endswith(".pdf"):
        return "\n".join(p.extract_text() or "" for p in PdfReader(path).pages)
    if path.lower().endswith(".docx"):
        return "\n".join(p.text for p in docx.Document(path).paragraphs)
    return open(path, errors="ignore").read()

def parse(path: str) -> dict:
    text = extract_text(path)
    low = text.lower()
    skills = [s for s in SKILL_LIST if re.search(r"(?<![\w+#])" + re.escape(s) + r"(?![\w+#])", low)]
    titles = [t for t in TITLES if t in low]
    email = re.search(r"[\w.+-]+@[\w-]+\.[\w.]+", text)
    phone = re.search(r"(\+?\d[\d\s-]{8,14}\d)", text)
    return {"skills": skills, "titles": titles, "email": email.group(0) if email else None,
            "phone": phone.group(0) if phone else None, "text": text[:6000]}
