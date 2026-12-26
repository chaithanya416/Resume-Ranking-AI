# AI Resume Screening and Candidate Ranking System

A Flask + MySQL full-stack implementation based on the supplied MCA project report.

## Included features
- Batch PDF/DOCX resume upload and text extraction
- Basic candidate profile extraction: name, email, skills, education, certifications, projects and experience estimate
- Job description skill extraction
- Sentence-BERT semantic skill comparison (`all-MiniLM-L6-v2`); TF-IDF fallback if model loading fails
- Configurable weighted score: skills, experience, education, certifications and projects
- Ranked candidate results with score breakdown, strengths and missing skills
- Recruiter shortlist toggle and CSV export

## Requirements
- Python 3.10 or newer
- MySQL Server 8.x
- VS Code (recommended)

## Step 1: Create the database
1. Start MySQL Server.
2. Open MySQL Workbench or the VS Code MySQL extension.
3. Run all statements in `schema.sql`.

## Step 2: Open the project
Extract the ZIP file and open the `ai_resume_screening_fullstack` folder in VS Code.

## Step 3: Create and activate a virtual environment
Windows PowerShell:
```powershell
py -m venv venv
.\venv\Scripts\Activate.ps1
```
If PowerShell blocks activation, run:
```powershell
Set-ExecutionPolicy -Scope Process -ExecutionPolicy Bypass
.\venv\Scripts\Activate.ps1
```

## Step 4: Install packages
```powershell
python -m pip install --upgrade pip
pip install -r requirements.txt
```
Sentence-Transformers downloads its pretrained model on first use. The first screening may take longer. If model download is unavailable, the app uses a TF-IDF fallback.

## Step 5: Configure MySQL
1. Copy `.env.example` and rename the copy to `.env`.
2. Set `DB_USER=root` if you use the MySQL root account.
3. Set `DB_PASSWORD` to the password you created for MySQL Server. Do not put the word `root` as the password unless that is actually your password.
4. Keep `DB_NAME=resume_screening`.
5. Change `FLASK_SECRET_KEY` to a private random value.

## Step 6: Run the application
```powershell
python app.py
```
Open `http://127.0.0.1:5000` in your browser.

## Step 7: Test the workflow
1. Click **New screening**.
2. Enter a job title and paste a job description containing clear skills (e.g. Python, Flask, MySQL, AWS).
3. Set minimum experience if applicable.
4. Upload one or more text-based PDF/DOCX resumes.
5. Keep the default weights initially (50/15/10/10/15).
6. Click **Analyze and rank resumes**.
7. Review each candidate's score breakdown, matched skills and missing requirements.
8. Add suitable candidates to the shortlist and export the CSV.

## Important implementation notes
- The supplied report proposes semantic matching, weighted ranking and explanations. This code provides a working prototype of those functions.
- Skill extraction uses a starter vocabulary in `SKILL_TERMS` inside `app.py`. Add domain-specific terms for your target roles.
- Resume name, education, certification, project and experience extraction are heuristic. Validate extracted data before relying on it.
- Scanned/image-only PDFs are not OCR-processed in this version; use text-based PDFs or add an OCR module.
- Experience is estimated from phrases such as "2 years"; date-range calculation is not yet implemented.
- Scores are decision-support signals, not hiring decisions. Do not use protected attributes (age, gender, religion, caste, photo, etc.) in ranking. Recruiters must review results and audit for bias.
- For a production deployment, add authentication/role-based access, CSRF protection, encrypted storage, retention/deletion controls, malware scanning, audit logs and secure secret management. Do not expose this development server publicly.
