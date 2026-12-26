CREATE DATABASE IF NOT EXISTS resume_screening
  CHARACTER SET utf8mb4 COLLATE utf8mb4_unicode_ci;
USE resume_screening;

CREATE TABLE IF NOT EXISTS jobs (
  id INT AUTO_INCREMENT PRIMARY KEY,
  title VARCHAR(200) NOT NULL,
  description LONGTEXT NOT NULL,
  required_skills TEXT,
  min_experience DECIMAL(4,1) DEFAULT 0,
  created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
);

CREATE TABLE IF NOT EXISTS candidates (
  id INT AUTO_INCREMENT PRIMARY KEY,
  job_id INT NOT NULL,
  name VARCHAR(200) NOT NULL,
  email VARCHAR(255),
  filename VARCHAR(255) NOT NULL,
  stored_path VARCHAR(500) NOT NULL,
  resume_text LONGTEXT,
  education TEXT,
  skills TEXT,
  certifications TEXT,
  projects TEXT,
  experience_years DECIMAL(4,1) DEFAULT 0,
  skill_score DECIMAL(6,2) DEFAULT 0,
  experience_score DECIMAL(6,2) DEFAULT 0,
  education_score DECIMAL(6,2) DEFAULT 0,
  certification_score DECIMAL(6,2) DEFAULT 0,
  project_score DECIMAL(6,2) DEFAULT 0,
  total_score DECIMAL(6,2) DEFAULT 0,
  matched_skills TEXT,
  missing_skills TEXT,
  shortlisted TINYINT(1) DEFAULT 0,
  created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
  CONSTRAINT fk_candidate_job FOREIGN KEY (job_id) REFERENCES jobs(id)
    ON DELETE CASCADE
);
