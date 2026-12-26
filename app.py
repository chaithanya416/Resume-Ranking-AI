import os, re, csv, io
from pathlib import Path
from functools import lru_cache

import fitz
from docx import Document
import pymysql
from pymysql.cursors import DictCursor
from dotenv import load_dotenv
from flask import Flask, render_template, request, redirect, url_for, flash, send_file
from werkzeug.utils import secure_filename

load_dotenv()
app = Flask(__name__)
app.secret_key = os.getenv("FLASK_SECRET_KEY", "replace-this-secret")
UPLOAD_DIR = Path(os.getenv("UPLOAD_FOLDER", "uploads"))
UPLOAD_DIR.mkdir(parents=True, exist_ok=True)
MAX_MB = int(os.getenv("MAX_CONTENT_LENGTH_MB", "10"))
app.config["MAX_CONTENT_LENGTH"] = MAX_MB * 1024 * 1024
ALLOWED = {".pdf", ".docx"}

# Starting weights from the project design. Recruiters can adjust them on the upload page.
DEFAULT_WEIGHTS = {"skill": 50, "experience": 15, "education": 10,
                   "certification": 10, "project": 15}

SKILL_TERMS = [
    "python", "java", "javascript", "typescript", "html", "css", "react",
    "angular", "node.js", "flask", "django", "fastapi", "sql", "mysql",
    "postgresql", "mongodb", "machine learning", "deep learning", "nlp",
    "natural language processing", "tensorflow", "pytorch", "scikit-learn",
    "data analytics", "data analysis", "power bi", "tableau", "excel",
    "aws", "azure", "google cloud", "docker", "kubernetes", "git",
    "rest api", "api development", "communication", "problem solving",
    "pandas", "numpy", "statistics", "cybersecurity", "linux"
]

def db():
    return pymysql.connect(
        host=os.getenv("DB_HOST", "localhost"),
        port=int(os.getenv("DB_PORT", "3306")),
        user=os.getenv("DB_USER", "root"),
        password=os.getenv("DB_PASSWORD", ""),
        database=os.getenv("DB_NAME", "resume_screening"),
        charset="utf8mb4", cursorclass=DictCursor, autocommit=True
    )

def allowed_file(filename):
    return Path(filename).suffix.lower() in ALLOWED

def extract_text(path):
    ext = Path(path).suffix.lower()
    if ext == ".pdf":
        with fitz.open(path) as doc:
            return "\n".join(page.get_text() for page in doc)
    if ext == ".docx":
        doc = Document(path)
        return "\n".join(p.text for p in doc.paragraphs)
    raise ValueError("Only PDF and DOCX files are supported.")

def clean_text(text):
    return re.sub(r"\s+", " ", text or "").strip()

def extract_email(text):
    m = re.search(r"[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}", text)
    return m.group(0) if m else ""

def extract_name(text, filename):
    # Heuristic: use the first non-empty line if it resembles a person's name.
    first = next((x.strip() for x in (text or "").splitlines() if x.strip()), "")
    first = re.sub(r"[^A-Za-z .'-]", "", first).strip()
    if 2 <= len(first) <= 60 and len(first.split()) <= 5:
        return first
    return Path(filename).stem.replace("_", " ").replace("-", " ").title()

def find_skills(text):
    low = clean_text(text).lower()
    found = []
    for term in SKILL_TERMS:
        pattern = r"(?<![a-z0-9])" + re.escape(term.lower()) + r"(?![a-z0-9])"
        if re.search(pattern, low):
            found.append(term)
    return sorted(set(found))

def extract_section(text, headings):
    lines = [x.strip() for x in (text or "").splitlines() if x.strip()]
    active, out = False, []
    stop = {"skills", "technical skills", "education", "experience", "work experience",
            "projects", "certifications", "achievements", "summary", "objective"}
    for line in lines:
        low = line.lower().strip(" :")
        if any(h in low for h in headings):
            active = True
            continue
        if active and low in stop:
            break
        if active:
            out.append(line)
    return " ".join(out)[:3000]

def extract_experience(text):
    low = (text or "").lower()
    values = [float(x) for x in re.findall(r"(\d+(?:\.\d+)?)\s*\+?\s*years?", low)]
    return max(values) if values else 0.0

def get_embedder():
    try:
        from sentence_transformers import SentenceTransformer
        return SentenceTransformer("all-MiniLM-L6-v2")
    except Exception:
        return None

@lru_cache(maxsize=1)
def embedder():
    return get_embedder()

def semantic_similarity(a, b):
    """Cosine similarity using Sentence-BERT; TF-IDF fallback if model unavailable."""
    a, b = clean_text(a), clean_text(b)
    if not a or not b:
        return 0.0
    model = embedder()
    if model:
        from sklearn.metrics.pairwise import cosine_similarity
        vecs = model.encode([a, b], normalize_embeddings=True)
        return max(0.0, min(1.0, float(vecs[0] @ vecs[1])))
    from sklearn.feature_extraction.text import TfidfVectorizer
    from sklearn.metrics.pairwise import cosine_similarity
    try:
        mat = TfidfVectorizer(ngram_range=(1, 2)).fit_transform([a, b])
        return float(cosine_similarity(mat[0:1], mat[1:2])[0][0])
    except ValueError:
        return 0.0

def skill_match(candidate_skills, required_skills):
    if not required_skills:
        return 0.0, [], []
    matched, missing = [], []
    for req in required_skills:
        if any(req.lower() == s.lower() for s in candidate_skills):
            matched.append(req)
            continue
        # Semantic match lets related phrases be considered; threshold is configurable in code.
        best = max([semantic_similarity(req, s) for s in candidate_skills] or [0])
        (matched if best >= 0.72 else missing).append(req)
    score = 100 * len(matched) / len(required_skills)
    return score, matched, missing

def calculate_scores(text, skills, required_skills, min_exp, weights):
    skill_score, matched, missing = skill_match(skills, required_skills)
    years = extract_experience(text)
    exp_score = 100 if min_exp <= 0 else min(100, (years / float(min_exp)) * 100)
    low = text.lower()
    education_score = 100 if any(x in low for x in ["bachelor", "bca", "b.e", "be ", "b.tech", "master", "mca", "m.tech", "degree"]) else 0
    cert_score = 100 if any(x in low for x in ["certification", "certified", "certificate"]) else 0
    project_text = extract_section(text, ["projects", "academic projects", "project"])
    project_score = min(100, 30 + len(project_text) / 20) if project_text else 0

    components = {"skill": skill_score, "experience": exp_score,
                  "education": education_score, "certification": cert_score,
                  "project": project_score}
    total_weight = sum(weights.values()) or 1
    total = sum(components[k] * weights[k] for k in components) / total_weight
    return components, round(total, 2), matched, missing, years, project_text

@app.route("/")
def index():
    conn = db()
    try:
        with conn.cursor() as cur:
            cur.execute("SELECT * FROM jobs ORDER BY id DESC")
            jobs = cur.fetchall()
            cur.execute("SELECT COUNT(*) AS n FROM candidates")
            candidate_count = cur.fetchone()["n"]
            cur.execute("SELECT COUNT(*) AS n FROM candidates WHERE shortlisted=1")
            shortlisted_count = cur.fetchone()["n"]
        return render_template("index.html", jobs=jobs, candidate_count=candidate_count,
                               shortlisted_count=shortlisted_count)
    finally:
        conn.close()

@app.route("/screen", methods=["GET", "POST"])
def screen():
    if request.method == "GET":
        return render_template("screen.html", weights=DEFAULT_WEIGHTS)
    title = request.form.get("job_title", "").strip()
    description = request.form.get("job_description", "").strip()
    if not title or not description:
        flash("Enter both job title and job description.", "error")
        return redirect(url_for("screen"))
    required_skills = find_skills(description)
    if not required_skills:
        flash("No known skills were detected. Add explicit skills such as Python, SQL or AWS to the job description.", "error")
        return redirect(url_for("screen"))
    try:
        weights = {k: max(0, float(request.form.get("w_" + k, DEFAULT_WEIGHTS[k])))
                   for k in DEFAULT_WEIGHTS}
        if sum(weights.values()) <= 0:
            raise ValueError()
    except ValueError:
        flash("Weights must be valid non-negative numbers and at least one must be greater than zero.", "error")
        return redirect(url_for("screen"))

    files = request.files.getlist("resumes")
    if not files or not any(f.filename for f in files):
        flash("Choose at least one resume.", "error")
        return redirect(url_for("screen"))

    conn = db()
    try:
        with conn.cursor() as cur:
            cur.execute("INSERT INTO jobs(title,description,required_skills,min_experience) VALUES(%s,%s,%s,%s)",
                        (title, description, ", ".join(required_skills),
                         float(request.form.get("min_experience", 0) or 0)))
            job_id = cur.lastrowid
            for f in files:
                if not f.filename:
                    continue
                if not allowed_file(f.filename):
                    flash(f"Skipped {f.filename}: only PDF and DOCX are supported.", "error")
                    continue
                safe = secure_filename(f.filename)
                stored_name = f"{job_id}_{os.urandom(5).hex()}_{safe}"
                path = UPLOAD_DIR / stored_name
                f.save(path)
                try:
                    raw = extract_text(path)
                    if len(clean_text(raw)) < 30:
                        raise ValueError("No readable text found. Scanned PDFs need OCR, which is not included in this version.")
                    skills = find_skills(raw)
                    components, total, matched, missing, years, projects = calculate_scores(
                        raw, skills, required_skills, float(request.form.get("min_experience", 0) or 0), weights)
                    name, email = extract_name(raw, safe), extract_email(raw)
                    education = extract_section(raw, ["education", "academic background"])
                    certifications = extract_section(raw, ["certifications", "certificates"])
                    cur.execute("""INSERT INTO candidates
                        (job_id,name,email,filename,stored_path,resume_text,education,skills,
                         certifications,projects,experience_years,skill_score,experience_score,
                         education_score,certification_score,project_score,total_score,matched_skills,missing_skills)
                         VALUES (%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s)""",
                        (job_id, name, email, safe, str(path), raw, education,
                         ", ".join(skills), certifications, projects, years,
                         components["skill"], components["experience"], components["education"],
                         components["certification"], components["project"], total,
                         ", ".join(matched), ", ".join(missing)))
                except Exception as e:
                    if path.exists():
                        path.unlink()
                    flash(f"Could not process {safe}: {e}", "error")
        flash("Screening completed. Review the ranked candidates below.", "success")
        return redirect(url_for("results", job_id=job_id))
    finally:
        conn.close()

@app.route("/results/<int:job_id>")
def results(job_id):
    conn = db()
    try:
        with conn.cursor() as cur:
            cur.execute("SELECT * FROM jobs WHERE id=%s", (job_id,))
            job = cur.fetchone()
            if not job:
                return "Job not found", 404
            cur.execute("SELECT * FROM candidates WHERE job_id=%s ORDER BY total_score DESC, id ASC", (job_id,))
            candidates = cur.fetchall()
        return render_template("results.html", job=job, candidates=candidates)
    finally:
        conn.close()

@app.post("/shortlist/<int:candidate_id>")
def shortlist(candidate_id):
    conn = db()
    try:
        with conn.cursor() as cur:
            cur.execute("UPDATE candidates SET shortlisted=1-shortlisted WHERE id=%s", (candidate_id,))
        flash("Shortlist status updated.", "success")
    finally:
        conn.close()
    return redirect(request.referrer or url_for("index"))

@app.route("/export/<int:job_id>")
def export(job_id):
    conn = db()
    try:
        with conn.cursor() as cur:
            cur.execute("""SELECT name,email,total_score,skill_score,experience_score,education_score,
                           certification_score,project_score,matched_skills,missing_skills
                           FROM candidates WHERE job_id=%s AND shortlisted=1 ORDER BY total_score DESC""", (job_id,))
            rows = cur.fetchall()
        output = io.StringIO()
        writer = csv.writer(output)
        writer.writerow(["Candidate", "Email", "Total score", "Skill", "Experience", "Education",
                         "Certification", "Project", "Matched skills", "Missing skills"])
        for r in rows:
            writer.writerow([r[k] for k in ["name","email","total_score","skill_score","experience_score",
                            "education_score","certification_score","project_score","matched_skills","missing_skills"]])
        mem = io.BytesIO(output.getvalue().encode("utf-8-sig"))
        mem.seek(0)
        return send_file(mem, mimetype="text/csv", as_attachment=True,
                         download_name=f"shortlist_job_{job_id}.csv")
    finally:
        conn.close()

@app.errorhandler(413)
def too_large(_):
    flash(f"Upload too large. Maximum total request size is {MAX_MB} MB.", "error")
    return redirect(url_for("screen"))

if __name__ == "__main__":
    app.run(debug=True)
