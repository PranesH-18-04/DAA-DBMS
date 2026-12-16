"""
Deterministic SAMPLE data seeder for PlaceWise.

Creates clearly flagged SAMPLE records (is_sample=True) with fixed RNG seed=42:
- 2 faculty accounts
- 30 sample student accounts + profiles, skills, courses, projects, target roles
- 24 skills
- 12 companies & 25 roles with required skills & weighted related_roles edges
- 180 placement_records over 3 academic years (~35% unselected, ~65% selected)
  each storing an anonymized feature_snapshot for global LogisticRegression training
- 50 interview_experiences (44 approved, 4 pending with raw_submission, 2 rejected)
- default system_settings (show_student_names_public = false)
"""
from __future__ import annotations

import random
import uuid
from datetime import UTC, datetime

import bcrypt
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.db.models import (
    Company,
    InterviewExperience,
    PlacementRecord,
    RelatedRole,
    Role,
    RoleRequiredSkill,
    Skill,
    StudentCourseGrade,
    StudentProfile,
    StudentProject,
    StudentSkill,
    StudentTargetRole,
    SystemSetting,
    User,
)
from app.db.session import SessionLocal
from app.services.anonymizer import scrub_experience_fields
from app.services.embeddings import get_shared_embedding_provider
from app.services.profile_validation import validate_project_tech_tags

SEED_VALUE = 42

SKILLS_DATA = [
    ("Python", "Languages", "Build a CLI log analyzer and REST client in Python with pytest coverage."),
    ("Java", "Languages", "Implement a multi-threaded order matching engine using Java collections."),
    ("C++", "Languages", "Write a memory-efficient graph shortest-path library with STL benchmarks."),
    ("TypeScript", "Languages", "Create a type-safe Kanban API client with React and strict tsconfig."),
    ("Data Structures & Algorithms", "CS Core", "Solve 60+ curated graph, DP, and heap problems with complexity notes."),
    ("SQL & Relational DB", "Data & DB", "Design a normalized 3NF schema with indexed analytical queries and EXPLAIN plans."),
    ("System Design", "Backend & Systems", "Design a rate-limited URL shortener with caching and replication notes."),
    ("FastAPI / REST APIs", "Backend & Systems", "Build a JWT-authenticated microservice with OpenAPI docs and integration tests."),
    ("Docker & Linux", "Cloud & DevOps", "Containerize a multi-service web app with healthchecks and non-root images."),
    ("Kubernetes", "Cloud & DevOps", "Deploy a stateless API on kind/minikube with readiness probes and HPA."),
    ("Computer Networks", "Security & Networking", "Build a packet-header parser and TCP congestion simulator."),
    ("Network Security", "Security & Networking", "Configure firewall rules, TLS cert rotation, and IDS alert rules in a lab."),
    ("Application Security", "Security & Networking", "Audit an OWASP Juice Shop instance and patch XSS/SQLi/CSRF flaws."),
    ("Cloud Security", "Security & Networking", "Implement least-privilege IAM policies and secret scanning in CI."),
    ("Machine Learning", "Data & AI", "Train and calibrate a scikit-learn classifier with cross-validation and error analysis."),
    ("Deep Learning / NLP", "Data & AI", "Build a compact semantic search ranker with embedding evaluation."),
    ("Data Engineering", "Data & AI", "Create an idempotent ETL pipeline with schema validation and partitioned parquet."),
    ("React / Next.js", "Frontend", "Build an accessible responsive dashboard with server/client boundaries."),
    ("Embedded C", "Core & Embedded", "Write interrupt-driven UART/SPI drivers on an STM32 or QEMU target."),
    ("RTOS", "Core & Embedded", "Implement priority-ceiling task scheduling and semaphore diagnostics in FreeRTOS."),
    ("Digital Electronics & VLSI", "Core & Embedded", "Simulate a pipelined RISC-V ALU in Verilog with testbenches."),
    ("Analog Circuit Design", "Core & Embedded", "Design and simulate a low-noise op-amp stage in SPICE."),
    ("CI/CD & Observability", "Cloud & DevOps", "Set up GitHub Actions lint/test gates and structured OpenTelemetry traces."),
    ("Product Analytics", "Analytics", "Run funnel cohort queries in SQL and design an A/B experiment readout."),
]

COMPANIES_DATA = [
    ("Atlassian", "Collaboration Software", "https://example.com/atlassian-sample"),
    ("Microsoft", "Cloud & Productivity", "https://example.com/microsoft-sample"),
    ("Texas Instruments", "Semiconductors", "https://example.com/ti-sample"),
    ("CrowdStrike", "Cybersecurity", "https://example.com/crowdstrike-sample"),
    ("Cisco", "Networking & Security", "https://example.com/cisco-sample"),
    ("Razorpay", "FinTech", "https://example.com/razorpay-sample"),
    ("Qualcomm", "Wireless & Silicon", "https://example.com/qualcomm-sample"),
    ("Zscaler", "Zero Trust Cloud Security", "https://example.com/zscaler-sample"),
    ("Databricks", "Data & AI Platform", "https://example.com/databricks-sample"),
    ("Bosch", "Mobility & Embedded", "https://example.com/bosch-sample"),
    ("Flipkart", "E-Commerce", "https://example.com/flipkart-sample"),
    ("NVIDIA", "Accelerated Computing", "https://example.com/nvidia-sample"),
]

# (company_name, title, domain, min_cgpa, max_backlogs, branches, ctc_min, ctc_max, seats, req_skills)
ROLES_DATA = [
    ("Atlassian", "Software Engineer", "Backend & Fullstack", 7.5, 0, ["CSE", "IT", "ECE"], 28.0, 34.0, 6,
     [("Data Structures & Algorithms", 4, 0.35), ("Java", 3, 0.25), ("System Design", 3, 0.25), ("SQL & Relational DB", 3, 0.15)]),
    ("Atlassian", "Site Reliability Engineer", "Cloud & DevOps", 7.2, 0, ["CSE", "IT", "ECE"], 24.0, 30.0, 3,
     [("Docker & Linux", 4, 0.30), ("Kubernetes", 3, 0.25), ("System Design", 3, 0.25), ("CI/CD & Observability", 3, 0.20)]),
    ("Microsoft", "Software Development Engineer", "Backend & Systems", 7.5, 0, ["CSE", "IT", "ECE"], 26.0, 32.0, 8,
     [("Data Structures & Algorithms", 4, 0.40), ("C++", 3, 0.25), ("System Design", 3, 0.20), ("SQL & Relational DB", 3, 0.15)]),
    ("Microsoft", "Cloud Security Engineer", "Cybersecurity", 7.2, 0, ["CSE", "IT", "ECE"], 22.0, 27.0, 4,
     [("Cloud Security", 4, 0.35), ("Application Security", 3, 0.25), ("Network Security", 3, 0.20), ("Python", 3, 0.20)]),
    ("Texas Instruments", "Analog Design Engineer", "Core Electronics", 7.5, 0, ["ECE", "EEE"], 18.0, 23.0, 5,
     [("Analog Circuit Design", 4, 0.45), ("Digital Electronics & VLSI", 3, 0.30), ("Python", 2, 0.25)]),
    ("Texas Instruments", "Embedded Firmware Engineer", "Embedded Systems", 7.0, 0, ["ECE", "EEE", "CSE"], 17.0, 21.0, 5,
     [("Embedded C", 4, 0.40), ("RTOS", 3, 0.30), ("C++", 3, 0.15), ("Computer Networks", 2, 0.15)]),
    ("CrowdStrike", "Cyber Security Analyst", "Cybersecurity", 7.0, 0, ["CSE", "IT", "ECE"], 18.0, 24.0, 4,
     [("Application Security", 4, 0.35), ("Network Security", 4, 0.30), ("Python", 3, 0.20), ("Docker & Linux", 3, 0.15)]),
    ("CrowdStrike", "Threat Detection Engineer", "Cybersecurity", 7.3, 0, ["CSE", "IT"], 20.0, 25.0, 3,
     [("Python", 4, 0.30), ("Network Security", 4, 0.30), ("Machine Learning", 3, 0.20), ("Docker & Linux", 3, 0.20)]),
    ("Cisco", "Network Security Engineer", "Networking & Security", 6.8, 1, ["CSE", "IT", "ECE", "EEE"], 15.0, 20.0, 6,
     [("Computer Networks", 4, 0.35), ("Network Security", 4, 0.35), ("Python", 3, 0.15), ("Docker & Linux", 3, 0.15)]),
    ("Cisco", "Network Software Engineer", "Networking & Systems", 7.0, 0, ["CSE", "IT", "ECE"], 16.0, 21.0, 5,
     [("C++", 4, 0.30), ("Computer Networks", 4, 0.35), ("Data Structures & Algorithms", 3, 0.20), ("Docker & Linux", 3, 0.15)]),
    ("Razorpay", "Backend Engineer", "FinTech Backend", 7.0, 0, ["CSE", "IT", "ECE"], 20.0, 26.0, 6,
     [("Data Structures & Algorithms", 4, 0.30), ("FastAPI / REST APIs", 4, 0.25), ("SQL & Relational DB", 4, 0.25), ("System Design", 3, 0.20)]),
    ("Razorpay", "Frontend Engineer", "Web Frontend", 6.8, 1, ["CSE", "IT", "ECE"], 16.0, 21.0, 4,
     [("React / Next.js", 4, 0.40), ("TypeScript", 4, 0.35), ("Data Structures & Algorithms", 3, 0.25)]),
    ("Qualcomm", "VLSI & SoC Engineer", "Semiconductors", 7.5, 0, ["ECE", "EEE"], 21.0, 26.0, 5,
     [("Digital Electronics & VLSI", 4, 0.45), ("Embedded C", 3, 0.30), ("Python", 3, 0.25)]),
    ("Qualcomm", "Modem Software Engineer", "Embedded & Wireless", 7.2, 0, ["ECE", "CSE", "EEE"], 19.0, 24.0, 4,
     [("C++", 4, 0.35), ("Embedded C", 4, 0.30), ("Computer Networks", 3, 0.20), ("RTOS", 3, 0.15)]),
    ("Zscaler", "Security Cloud Engineer", "Cybersecurity", 7.0, 0, ["CSE", "IT", "ECE"], 18.0, 23.0, 4,
     [("Cloud Security", 4, 0.35), ("Network Security", 4, 0.30), ("Computer Networks", 3, 0.20), ("Kubernetes", 3, 0.15)]),
    ("Zscaler", "Platform Backend Engineer", "Cloud Systems", 7.2, 0, ["CSE", "IT"], 19.0, 24.0, 4,
     [("Python", 4, 0.30), ("Docker & Linux", 4, 0.25), ("System Design", 3, 0.25), ("Data Structures & Algorithms", 3, 0.20)]),
    ("Databricks", "Data Engineer", "Data & AI", 7.5, 0, ["CSE", "IT", "ECE"], 25.0, 31.0, 4,
     [("Data Engineering", 4, 0.35), ("SQL & Relational DB", 4, 0.25), ("Python", 4, 0.25), ("System Design", 3, 0.15)]),
    ("Databricks", "Machine Learning Engineer", "Data & AI", 7.8, 0, ["CSE", "IT"], 27.0, 34.0, 3,
     [("Machine Learning", 4, 0.35), ("Deep Learning / NLP", 4, 0.30), ("Python", 4, 0.20), ("Data Engineering", 3, 0.15)]),
    ("Bosch", "Automotive Embedded Engineer", "Embedded Systems", 6.5, 1, ["ECE", "EEE", "ME"], 9.0, 13.0, 8,
     [("Embedded C", 4, 0.40), ("RTOS", 3, 0.30), ("C++", 3, 0.30)]),
    ("Bosch", "Data & Telematics Engineer", "Connected Mobility", 6.8, 1, ["CSE", "IT", "ECE", "ME"], 10.0, 14.0, 5,
     [("Python", 3, 0.35), ("SQL & Relational DB", 3, 0.30), ("Machine Learning", 3, 0.20), ("Data Engineering", 2, 0.15)]),
    ("Flipkart", "SDE-1", "E-Commerce Backend", 7.0, 0, ["CSE", "IT", "ECE"], 22.0, 28.0, 7,
     [("Data Structures & Algorithms", 4, 0.40), ("Java", 4, 0.25), ("System Design", 3, 0.20), ("SQL & Relational DB", 3, 0.15)]),
    ("Flipkart", "Product Analyst", "Analytics", 6.8, 1, ["CSE", "IT", "ECE", "EEE", "ME"], 13.0, 17.0, 5,
     [("Product Analytics", 4, 0.40), ("SQL & Relational DB", 4, 0.35), ("Python", 3, 0.25)]),
    ("NVIDIA", "Systems Software Engineer", "Accelerated Computing", 7.8, 0, ["CSE", "ECE"], 28.0, 35.0, 4,
     [("C++", 5, 0.40), ("Data Structures & Algorithms", 4, 0.30), ("Docker & Linux", 3, 0.15), ("Embedded C", 3, 0.15)]),
    ("NVIDIA", "Applied AI Engineer", "Data & AI", 7.8, 0, ["CSE", "IT", "ECE"], 27.0, 34.0, 3,
     [("Deep Learning / NLP", 4, 0.35), ("Machine Learning", 4, 0.30), ("Python", 4, 0.20), ("C++", 3, 0.15)]),
    ("NVIDIA", "ASIC Verification Engineer", "Semiconductors", 7.4, 0, ["ECE", "EEE"], 22.0, 27.0, 4,
     [("Digital Electronics & VLSI", 4, 0.45), ("Python", 3, 0.30), ("C++", 3, 0.25)]),
]

RELATED_ROLE_EDGES = [
    (("CrowdStrike", "Cyber Security Analyst"), ("Cisco", "Network Security Engineer"), 0.88,
     "Strong overlap in Network Security, packet analysis, and Linux defense tooling."),
    (("CrowdStrike", "Cyber Security Analyst"), ("Zscaler", "Security Cloud Engineer"), 0.84,
     "Shared security fundamentals shifting from endpoint/app defense to zero-trust cloud controls."),
    (("CrowdStrike", "Cyber Security Analyst"), ("Microsoft", "Cloud Security Engineer"), 0.80,
     "Transfers application & network security skills toward cloud IAM and posture hardening."),
    (("Cisco", "Network Security Engineer"), ("Zscaler", "Security Cloud Engineer"), 0.82,
     "Direct overlap in routing, TLS, firewall policies, and enterprise network security."),
    (("Razorpay", "Backend Engineer"), ("Atlassian", "Software Engineer"), 0.85,
     "Shared DSA, relational databases, and distributed backend API design."),
    (("Razorpay", "Backend Engineer"), ("Atlassian", "Site Reliability Engineer"), 0.72,
     "Backend system design and SQL performance pair well with container reliability."),
    (("Atlassian", "Software Engineer"), ("Flipkart", "SDE-1"), 0.90,
     "Nearly identical DSA, Java, SQL, and high-scale backend system design expectations."),
    (("Databricks", "Data Engineer"), ("Databricks", "Machine Learning Engineer"), 0.78,
     "Python and data pipeline mastery bridges naturally into applied ML engineering."),
    (("Texas Instruments", "Embedded Firmware Engineer"), ("Bosch", "Automotive Embedded Engineer"), 0.86,
     "Both rely heavily on Embedded C, RTOS scheduling, and low-level hardware interfaces."),
    (("Qualcomm", "VLSI & SoC Engineer"), ("NVIDIA", "ASIC Verification Engineer"), 0.83,
     "Shared digital logic, RTL verification, and scripting workflows."),
]


def _hash_pw(plain: str) -> str:
    return bcrypt.hashpw(plain.encode("utf-8"), bcrypt.gensalt()).decode("utf-8")


def build_seed_summary(db: Session) -> dict:
    return {
        "users": db.scalar(select(func.count(User.id))) or 0,
        "students": db.scalar(select(func.count(StudentProfile.id))) or 0,
        "skills": db.scalar(select(func.count(Skill.id))) or 0,
        "companies": db.scalar(select(func.count(Company.id))) or 0,
        "roles": db.scalar(select(func.count(Role.id))) or 0,
        "placement_records": db.scalar(select(func.count(PlacementRecord.id))) or 0,
        "interview_experiences": db.scalar(select(func.count(InterviewExperience.id))) or 0,
    }


def run_seed(db: Session, *, refresh_sample_placements: bool = False) -> dict:
    """Idempotent deterministic seed. Returns record counts."""
    existing_sample_companies = db.scalar(
        select(func.count(Company.id)).where(Company.is_sample.is_(True))
    )
    if existing_sample_companies and existing_sample_companies >= 12 and not refresh_sample_placements:
        return build_seed_summary(db)

    rng = random.Random(SEED_VALUE)
    faculty_pw = _hash_pw("FacultyDemo123!")
    student_pw = _hash_pw("StudentDemo123!")

    # 1. System settings
    if not db.get(SystemSetting, "show_student_names_public"):
        db.add(SystemSetting(key="show_student_names_public", value={"enabled": False}))

    # 2. Faculty users
    faculty_specs = [
        ("faculty@placewise.edu", "Dr. Ananya Rao"),
        ("tpo@placewise.edu", "Prof. Vikram Menon"),
    ]
    faculty_users: list[User] = []
    for email, name in faculty_specs:
        user = db.scalar(select(User).where(User.email == email))
        if not user:
            user = User(
                id=uuid.uuid5(uuid.NAMESPACE_DNS, f"placewise:{email}"),
                email=email,
                password_hash=faculty_pw,
                role="faculty",
                full_name=name,
                is_active=True,
            )
            db.add(user)
        faculty_users.append(user)
    db.flush()

    # 3. Skills
    skill_map: dict[str, Skill] = {}
    for name, category, template in SKILLS_DATA:
        sk = db.scalar(select(Skill).where(Skill.name == name))
        if not sk:
            sk = Skill(name=name, category=category, suggested_project_template=template)
            db.add(sk)
            db.flush()
        skill_map[name] = sk

    # 4. Companies & Roles
    company_map: dict[str, Company] = {}
    for cname, industry, website in COMPANIES_DATA:
        comp = db.scalar(select(Company).where(Company.name == cname))
        if not comp:
            comp = Company(name=cname, industry=industry, website=website, is_sample=True)
            db.add(comp)
            db.flush()
        company_map[cname] = comp

    role_map: dict[tuple[str, str], Role] = {}
    for (cname, title, domain, min_cgpa, max_backlogs, branches, ctc_min, ctc_max, seats, reqs) in ROLES_DATA:
        comp = company_map[cname]
        role = db.scalar(select(Role).where(Role.company_id == comp.id, Role.title == title))
        if not role:
            role = Role(
                company_id=comp.id,
                title=title,
                domain=domain,
                min_cgpa=min_cgpa,
                max_backlogs=max_backlogs,
                allowed_branches=branches,
                ctc_min_lpa=ctc_min,
                ctc_max_lpa=ctc_max,
                open_seats=seats,
                is_sample=True,
            )
            db.add(role)
            db.flush()
            for sname, min_lvl, weight in reqs:
                db.add(
                    RoleRequiredSkill(
                        role_id=role.id,
                        skill_id=skill_map[sname].id,
                        min_level=min_lvl,
                        weight=weight,
                    )
                )
        role_map[(cname, title)] = role
    db.flush()

    # 5. Related roles
    for src_key, dst_key, rweight, reason in RELATED_ROLE_EDGES:
        src = role_map[src_key]
        dst = role_map[dst_key]
        exists = db.scalar(
            select(RelatedRole).where(
                RelatedRole.source_role_id == src.id, RelatedRole.target_role_id == dst.id
            )
        )
        if not exists:
            db.add(
                RelatedRole(
                    source_role_id=src.id,
                    target_role_id=dst.id,
                    relation_weight=rweight,
                    reason=reason,
                )
            )

    # 6. 30 SAMPLE Students
    branches_pool = ["CSE", "CSE", "IT", "ECE", "ECE", "EEE", "ME"]
    interests_pool = [
        ["Backend & Systems", "Cloud & DevOps"],
        ["Cybersecurity", "Networking & Security"],
        ["Data & AI", "Analytics"],
        ["Embedded Systems", "Core Electronics"],
        ["Web Frontend", "Backend & Fullstack"],
    ]
    courses_pool = [
        ("CS301", "Data Structures & Algorithms", "Data Structures & Algorithms"),
        ("CS302", "Database Management Systems", "SQL & Relational DB"),
        ("CS304", "Computer Networks", "Computer Networks"),
        ("CS401", "Operating Systems & Linux", "Docker & Linux"),
        ("CS412", "Machine Learning Foundations", "Machine Learning"),
        ("EC305", "Embedded Systems & RTOS", "Embedded C"),
    ]
    first_names = [
        "Aarav", "Diya", "Rohan", "Sneha", "Karthik", "Meera", "Vivaan", "Anika", "Siddharth", "Pooja",
        "Nikhil", "Ishita", "Aditya", "Tanvi", "Pranav", "Kavya", "Harsh", "Riya", "Varun", "Nandini",
        "Dev", "Shruti", "Manish", "Neha", "Kunal", "Swati", "Tarun", "Bhavna", "Yash", "Aishwarya",
    ]
    last_names = ["Sharma", "Nair", "Patel", "Reddy", "Iyer", "Verma", "Kulkarni", "Joshi", "Gupta", "Das"]

    skill_names_list = list(skill_map.keys())
    role_list = list(role_map.values())
    sample_students: list[StudentProfile] = []

    for i in range(1, 31):
        email = f"student{i:02d}@placewise.edu"
        full_name = f"{first_names[i - 1]} {last_names[(i - 1) % len(last_names)]}"
        user = db.scalar(select(User).where(User.email == email))
        if not user:
            user = User(
                id=uuid.uuid5(uuid.NAMESPACE_DNS, f"placewise:{email}"),
                email=email,
                password_hash=student_pw,
                role="student",
                full_name=full_name,
                is_active=True,
            )
            db.add(user)
            db.flush()

        profile = db.scalar(select(StudentProfile).where(StudentProfile.user_id == user.id))
        if not profile:
            branch = branches_pool[(i - 1) % len(branches_pool)]
            cgpa = round(rng.uniform(6.2, 9.5), 2)
            backlogs = 0 if rng.random() > 0.2 else rng.choice([1, 2])
            profile = StudentProfile(
                id=uuid.uuid5(uuid.NAMESPACE_DNS, f"placewise:profile:{email}"),
                user_id=user.id,
                roll_number=f"22{branch}{i:03d}",
                branch=branch,
                graduation_year=2026,
                cgpa=cgpa,
                active_backlogs=backlogs,
                interests=interests_pool[(i - 1) % len(interests_pool)],
                is_sample=True,
            )
            db.add(profile)
            db.flush()

            chosen_skills = rng.sample(skill_names_list, k=7)
            for sname in chosen_skills:
                db.add(
                    StudentSkill(
                        student_id=profile.id,
                        skill_id=skill_map[sname].id,
                        level=rng.randint(2, 5),
                    )
                )

            for code, cname, tag in rng.sample(courses_pool, k=4):
                db.add(
                    StudentCourseGrade(
                        student_id=profile.id,
                        course_code=code,
                        course_name=cname,
                        related_skill_id=skill_map[tag].id,
                        grade_points=round(min(10.0, max(5.5, cgpa + rng.uniform(-0.8, 0.8))), 2),
                    )
                )

            validated_tags = validate_project_tech_tags(db, [chosen_skills[0], chosen_skills[1], chosen_skills[2]])
            db.add(
                StudentProject(
                    student_id=profile.id,
                    title=f"{chosen_skills[0]} Capstone Project (Sample)",
                    summary=f"Implemented a modular solution using {chosen_skills[0]} and {chosen_skills[1]}.",
                    tech_tags=validated_tags,
                )
            )

            for target_role in rng.sample(role_list, k=2):
                db.add(StudentTargetRole(student_id=profile.id, role_id=target_role.id))

        sample_students.append(profile)
    db.flush()

    # 7. 180 SAMPLE Placement Records (35% unselected, 65% selected)
    # Generate candidate pre-outcome features first, then derive realistic selection
    # outcomes with unobserved interview-day noise so CV ROC-AUC sits around 0.75-0.85.
    if refresh_sample_placements:
        db.query(PlacementRecord).filter(PlacementRecord.is_sample.is_(True)).delete(
            synchronize_session=False
        )
        db.flush()

    existing_records = db.scalar(select(func.count(PlacementRecord.id))) or 0
    if existing_records == 0:
        years = [2024, 2025, 2026]
        candidates = []
        for idx in range(180):
            role = role_list[idx % len(role_list)]
            branch = rng.choice(role.allowed_branches)
            fit_score = round(rng.uniform(0.35, 0.94), 3)
            coverage = round(min(1.0, max(0.20, fit_score + rng.uniform(-0.10, 0.10))), 3)
            cgpa = round(rng.uniform(6.1, 9.5), 2)
            backlogs = 0 if rng.random() > 0.18 else 1
            pkg = round(rng.uniform(role.ctc_min_lpa, role.ctc_max_lpa), 2)
            # Latent score combines observable fit/CGPA/backlogs with unobserved interview noise
            latent = (
                2.4 * (fit_score - 0.65)
                + 1.2 * ((cgpa / 10.0) - 0.78)
                - 0.7 * backlogs
                + rng.gauss(0.0, 0.42)
            )
            candidates.append(
                (idx, role, branch, fit_score, coverage, cgpa, backlogs, pkg, latent)
            )

        # Top 117 by latent score -> selected (65%), bottom 63 -> unselected (35%)
        ranked_indices = {
            c[0]
            for c in sorted(candidates, key=lambda item: item[8], reverse=True)[:117]
        }

        for idx, role, branch, fit_score, coverage, cgpa, backlogs, pkg, _ in candidates:
            is_selected = idx in ranked_indices
            consent = is_selected and (rng.random() < 0.25)
            display_name = f"Sample Graduate #{idx + 1:03d}" if consent else None
            roll_label = f"21{branch}{(idx % 90) + 10:02d}" if consent else None

            db.add(
                PlacementRecord(
                    company_id=role.company_id,
                    role_id=role.id,
                    academic_year=years[idx % len(years)],
                    branch=branch,
                    package_lpa=pkg,
                    selected=is_selected,
                    feature_snapshot={
                        "cgpa": cgpa,
                        "backlogs": backlogs,
                        "branch": branch,
                        "skill_fit_score": fit_score,
                        "skill_coverage": coverage,
                    },
                    student_display_name=display_name,
                    student_roll_label=roll_label,
                    consent_given=consent,
                    is_sample=True,
                )
            )
    db.flush()

    # 8. 50 SAMPLE Interview Experiences (44 approved, 4 pending with raw_submission, 2 rejected)
    existing_exp = db.scalar(select(func.count(InterviewExperience.id))) or 0
    if existing_exp == 0:
        topic_bank = [
            ["Arrays", "Graphs", "SQL Joins", "REST APIs"],
            ["Dynamic Programming", "System Design", "Caching", "Concurrency"],
            ["TCP/IP", "Firewalls", "TLS Handshake", "OWASP Top 10"],
            ["RTOS Scheduling", "Interrupts", "Pointers", "UART/SPI"],
            ["Feature Engineering", "Logistic Regression", "Transformers", "SQL"],
        ]
        tech_bank = [
            ["Python", "PostgreSQL", "FastAPI"],
            ["Java", "Spring Boot", "Redis"],
            ["C++", "Linux", "Wireshark"],
            ["Embedded C", "FreeRTOS", "CAN"],
            ["Python", "scikit-learn", "Spark"],
        ]
        difficulties = ["easy", "medium", "hard"]
        now = datetime.now(UTC)
        emb_provider = get_shared_embedding_provider(get_settings().EMBEDDING_MODEL)

        for idx in range(50):
            role = role_list[idx % len(role_list)]
            topics = topic_bank[idx % len(topic_bank)]
            techs = tech_bank[idx % len(tech_bank)]
            diff = difficulties[idx % len(difficulties)]
            author = sample_students[idx % len(sample_students)].user_id

            raw_rounds = [
                {"round_number": 1, "round_type": "OA", "summary": f"Online assessment on {topics[0]} and {topics[1]}."},
                {"round_number": 2, "round_type": "Technical", "summary": f"Deep dive into {techs[0]} internals, {topics[2]}, and {topics[3]}."},
                {"round_number": 3, "round_type": "HR", "summary": "Project ownership, conflict resolution, and role motivation."},
            ]
            raw_tech_qs = [
                f"Explain {topics[2]} and optimize a real query/workflow using {techs[0]}.",
                f"Solve a medium problem involving {topics[0]} and {topics[1]} with O(n log n) target.",
            ]
            raw_hr_qs = [
                "Tell me about a time you debugged a failure under deadline.",
                f"Why are you interested in {role.title}?",
            ]

            if idx < 44:
                status = "approved"
                raw_notes = f"[SAMPLE] Focus on {topics[0]}, {topics[2]}, and hands-on {techs[0]} projects."
                scrubbed, sanitized = scrub_experience_fields(
                    role_title=role.title,
                    technologies=techs,
                    rounds=raw_rounds,
                    topics=topics,
                    technical_questions=raw_tech_qs,
                    hr_questions=raw_hr_qs,
                    preparation_notes=raw_notes,
                )
                raw_sub = None
                mod_by = faculty_users[0].id
                mod_note = "Verified sample entry."
                app_at = now
                emb, emb_model, _ = emb_provider.embed_with_metadata(sanitized)
                tsv = func.to_tsvector("english", sanitized)
            elif idx < 48:
                status = "pending"
                raw_notes = (
                    f"Hi, my name is Sample Student. Reach me at demo{idx}@placewise.edu "
                    f"or +91-9876500{idx:03d} (Roll 22CSE{idx:03d}). "
                    f"[SAMPLE] Focus on {topics[0]}, {topics[2]}, and hands-on {techs[0]} projects."
                )
                raw_tech_with_pii = [*raw_tech_qs, f"Contact demo{idx}@placewise.edu for my GitHub https://github.com/sample{idx}"]
                scrubbed, sanitized = scrub_experience_fields(
                    role_title=role.title,
                    technologies=techs,
                    rounds=raw_rounds,
                    topics=topics,
                    technical_questions=raw_tech_with_pii,
                    hr_questions=raw_hr_qs,
                    preparation_notes=raw_notes,
                )
                raw_sub = {
                    "technologies": techs,
                    "rounds": raw_rounds,
                    "topics": topics,
                    "technical_questions": raw_tech_with_pii,
                    "hr_questions": raw_hr_qs,
                    "preparation_notes": raw_notes,
                }
                mod_by = None
                mod_note = None
                app_at = None
                emb = None
                emb_model = None
                tsv = None
            else:
                status = "rejected"
                raw_notes = f"[SAMPLE] Short submission for {role.title}."
                scrubbed, sanitized = scrub_experience_fields(
                    role_title=role.title,
                    technologies=techs,
                    rounds=raw_rounds,
                    topics=topics,
                    technical_questions=raw_tech_qs,
                    hr_questions=raw_hr_qs,
                    preparation_notes=raw_notes,
                )
                raw_sub = None
                mod_by = faculty_users[1].id
                mod_note = "Rejected sample: insufficient question detail."
                app_at = None
                emb = None
                emb_model = None
                tsv = None

            db.add(
                InterviewExperience(
                    author_student_id=author,
                    company_id=role.company_id,
                    role_id=role.id,
                    technologies=scrubbed["technologies"],
                    rounds=scrubbed["rounds"],
                    topics=scrubbed["topics"],
                    technical_questions=scrubbed["technical_questions"],
                    hr_questions=scrubbed["hr_questions"],
                    difficulty=diff,
                    preparation_notes=scrubbed["preparation_notes"],
                    sanitized_content=sanitized,
                    raw_submission=raw_sub,
                    status=status,
                    moderated_by=mod_by,
                    moderation_note=mod_note,
                    search_tsv=tsv,
                    embedding=emb,
                    embedding_model=emb_model,
                    is_sample=True,
                    approved_at=app_at,
                )
            )

    db.commit()
    return build_seed_summary(db)


def main() -> None:
    import sys

    refresh = "--refresh-placements" in sys.argv
    with SessionLocal() as db:
        summary = run_seed(db, refresh_sample_placements=refresh)
        print("PlaceWise SAMPLE seed complete:", summary)


if __name__ == "__main__":
    main()
