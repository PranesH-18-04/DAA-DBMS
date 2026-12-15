"""Deliberately messy, seeded raw data generator for students_raw.csv and openings_raw.json."""
import csv
import json
import random
from pathlib import Path

from core.config import BRANCHES, COURSES, DOMAINS, RAW_DIR, SKILLS

PROJECT_TITLES_BY_SKILL: dict[str, list[str]] = {
    "python": ["Automated Log Parser", "Campus CLI Scheduler", "Resume Keyword Extractor"],
    "java": ["Library Inventory System", "Campus Bus Tracker", "Thread-Safe Cache Engine"],
    "c++": ["Graph Flow Simulator", "In-Memory Key-Value Store", "Packet Buffer Allocator"],
    "sql": ["Placement Analytics DB", "Hostel Mess Billing Schema", "Course Prerequisite Engine"],
    "dsa": ["Bipartite Matcher Visualizer", "Shortest Path Campus Map", "Trie Autocomplete Service"],
    "machine learning": ["Placement Readiness Predictor", "Spam Filter Classifier", "Student Churn Model"],
    "web development": ["Student Portfolio Portal", "Event Registration App", "Realtime Notice Board"],
    "embedded": ["ESP32 Air Quality Node", "RTOS Motor Controller", "Smart Door Lock Firmware"],
    "verilog": ["4-Stage Pipelined ALU", "UART Transceiver RTL", "SPI Controller Testbench"],
    "networking": ["TCP/IP Packet Sniffer", "Mininet SDN Topology", "Campus Firewall Simulator"],
    "cloud": ["Dockerized Microservice API", "Serverless Image Resizer", "CI/CD Pipeline Runner"],
    "data analysis": ["Placement Trend Dashboard", "Cohort GPA Explorer", "Survey Insights Notebook"],
    "iot": ["MQTT Smart Greenhouse", "BLE Attendance Beacon", "Solar Telemetry Gateway"],
    "signal processing": ["Audio Noise Suppressor", "ECG Peak Detector", "FFT Spectrum Analyzer"],
}

DOMAIN_BY_SKILL: dict[str, str] = {
    "python": "Software Engineering",
    "java": "Software Engineering",
    "c++": "Software Engineering",
    "dsa": "Software Engineering",
    "sql": "Data Science & ML",
    "machine learning": "Data Science & ML",
    "data analysis": "Data Science & ML",
    "web development": "Web & Full-Stack",
    "cloud": "Cloud & DevOps",
    "networking": "Network Engineering",
    "embedded": "Embedded & IoT",
    "iot": "Embedded & IoT",
    "verilog": "VLSI & Hardware",
    "signal processing": "VLSI & Hardware",
}

PLACEMENT_COMPANIES = [
    "Google", "Microsoft", "Amazon", "Flipkart", "Adobe India", "Qualcomm",
    "Texas Instruments", "Zoho", "Freshworks", "Deloitte", "Accenture",
    "Cognizant", "Capgemini", "HCLTech", "Tech Mahindra", "Infosys",
    "TCS", "Wipro", "Bosch", "Paytm",
]

INTERNSHIP_ORGS = [
    "Google STEP", "Microsoft Explore", "Intel Labs", "NVIDIA",
    "Samsung R&D", "Razorpay", "Swiggy", "Zomato",
    "PhonePe", "ISRO IIRS", "DRDO", "Siemens",
]

PROJECT_GUIDES = [
    ("Prof Rao", "IoT Smart Agriculture"),
    ("Prof Menon", "FPGA Image Processing"),
    ("Prof Iyer", "Federated Learning for Health"),
    ("Prof Nair", "5G Network Slicing"),
    ("Prof Das", "LLM Powered Campus Assistant"),
    ("Prof Kapoor", "Drone Swarm Routing"),
    ("Prof Singh", "Smart Grid Analytics"),
    ("Prof Bose", "Edge AI on ESP32"),
    ("Prof Pillai", "Blockchain Certificates"),
    ("Prof Reddy", "Speech Recognition for Indic Languages"),
]

FIRST_NAMES = [
    "Aarav", "Vivaan", "Aditya", "Arjun", "Sai", "Ishaan", "Rohan", "Karthik",
    "Vikram", "Rahul", "Ananya", "Diya", "Meera", "Priya", "Sneha", "Kavya",
    "Nisha", "Pooja", "Divya", "Lakshmi", "Harini", "Surya", "Naveen", "Dhruv",
    "Tara", "Riya", "Manoj", "Deepak", "Aishwarya", "Gokul",
]

LAST_NAMES = [
    "Sharma", "Iyer", "Nair", "Reddy", "Kumar", "Menon", "Pillai", "Das",
    "Singh", "Patel", "Krishnan", "Raj", "Gupta", "Bose", "Joshi", "Verma",
    "Narayan", "Subramanian", "Rao", "Mishra",
]

BRANCH_WEIGHTS = {"CSE": 30, "CCE": 30, "ECE": 30, "EEE": 20, "IT": 25, "MECH": 15}
SW_SKILLS = [
    "python", "java", "c++", "sql", "dsa",
    "machine learning", "web development", "cloud", "data analysis",
]
EC_SKILLS = ["embedded", "verilog", "iot", "signal processing", "networking", "python", "c++"]
BRANCH_SKILL_POOL = {
    "CSE": SW_SKILLS,
    "IT": SW_SKILLS,
    "CCE": SW_SKILLS + EC_SKILLS,
    "ECE": EC_SKILLS + ["python"],
    "EEE": EC_SKILLS + ["python"],
    "MECH": ["python", "data analysis", "embedded", "iot", "c++"],
}


def _typo(rng: random.Random, text: str) -> str:
    if len(text) < 6 or rng.random() > 0.15:
        return text
    idx = rng.randrange(1, len(text) - 2)
    if rng.random() < 0.5:
        return text[:idx] + text[idx + 1:]
    return text[:idx] + text[idx + 1] + text[idx] + text[idx + 2:]


def _spell_skill(rng: random.Random, skill: str) -> str:
    return rng.choice(SKILLS[skill])


def _render_prefs(rng: random.Random, names: list[str]) -> str:
    sep = rng.choice([" > ", ", ", "; ", " | ", " -> ", " then "])
    out = []
    for name in names:
        mutated = _typo(rng, name)
        mutated = rng.choice([mutated, mutated, mutated.lower(), mutated.upper()])
        out.append(mutated)
    return sep.join(out)


def _weighted_sample(rng: random.Random, items: list[str], k: int) -> list[str]:
    pool = list(items)
    weights = [1.0 / (i + 1) ** 0.55 for i in range(len(pool))]
    chosen: list[str] = []
    for _ in range(min(k, len(pool))):
        idx = rng.choices(range(len(pool)), weights=weights)[0]
        chosen.append(pool.pop(idx))
        weights.pop(idx)
    return chosen


def generate_openings(seed: int = 42) -> list[dict]:
    """Generate ~42 messy opening records across PLACEMENT, INTERNSHIP, and PROJECT."""
    rng = random.Random(seed)
    aux_rng = random.Random(seed + 100)
    rows: list[dict] = []

    def add_record(
        name: str,
        kind_variants: list[str],
        cap: int,
        min_cgpa: float,
        groups: list[str],
        skills: list[str],
        backlog: int,
        aka: list[str] | None = None,
        title: str | None = None,
    ) -> None:
        variant = rng.choice([0, 1, 2])
        keys = {
            "name": ["company", "Company Name", "org"],
            "kind": ["type", "category", "role_type"],
            "cap": ["openings", "seats", "vacancies"],
            "min": ["min cgpa", "Minimum CGPA", "cgpa_cutoff"],
            "br": ["branches", "eligible branches", "depts"],
            "sk": ["skills_needed", "Required Skills", "skills"],
            "bl": ["backlog_policy", "backlogs allowed", "arrears"],
        }
        rec: dict = {}
        rec[keys["name"][variant]] = name
        rec[keys["kind"][variant]] = rng.choice(kind_variants)
        rec[keys["cap"][variant]] = rng.choice([cap, str(cap), f"{cap} seats", f"{cap:02d}"])
        rec[keys["min"][variant]] = rng.choice([
            f"{min_cgpa}",
            f"{min_cgpa}+",
            f">={min_cgpa}",
            str(min_cgpa).replace(".", ","),
        ])
        if len(groups) == 6 and rng.random() < 0.7:
            rec[keys["br"][variant]] = "all branches"
        else:
            sep = rng.choice(["/", ", ", "; ", " & "])
            rec[keys["br"][variant]] = sep.join(
                rng.choice(BRANCHES[b]) if rng.random() < 0.5 else b for b in groups
            )
        skill_sep = rng.choice([", ", " & ", " / ", "; "])
        rec[keys["sk"][variant]] = skill_sep.join(_spell_skill(rng, s) for s in skills)
        backlog_choices = {
            0: ["no backlogs", "0", "nil"],
            1: ["up to 1", "1 allowed"],
            99: ["any", "no restriction"],
        }
        rec[keys["bl"][variant]] = rng.choice(backlog_choices[backlog])
        if aka:
            rec["aka"] = aka
        if title:
            rec["title"] = title
        inferred_domains: list[str] = []
        for s in skills:
            d = DOMAIN_BY_SKILL.get(s)
            if d and d not in inferred_domains:
                inferred_domains.append(d)
        if not inferred_domains:
            inferred_domains = [aux_rng.choice(DOMAINS)]
        if "networking" in skills or "cloud" in skills:
            if "Network Engineering" not in inferred_domains and aux_rng.random() < 0.6:
                inferred_domains.append("Network Engineering")
        rec["domains"] = inferred_domains[:2]
        rec["min_score"] = aux_rng.choice([50, 55, 60, 65])
        rows.append(rec)

    for idx, company in enumerate(PLACEMENT_COMPANIES):
        sw = rng.random() < 0.7
        groups = (
            rng.choice([["CSE", "IT", "CCE"], ["CSE", "IT", "CCE", "ECE"], list(BRANCH_WEIGHTS)])
            if sw
            else rng.choice([["ECE", "EEE", "CCE"], ["ECE", "EEE", "CCE", "MECH"], list(BRANCH_WEIGHTS)])
        )
        pool = SW_SKILLS if sw else EC_SKILLS
        top_tier = idx < 6
        add_record(
            name=company,
            kind_variants=["placement", "Placement", "Full-time", "FTE"],
            cap=rng.randint(2, 4) if top_tier else rng.randint(4, 9),
            min_cgpa=round(rng.uniform(7.5, 8.5), 1) if top_tier else round(rng.uniform(6.0, 7.5), 1),
            groups=groups,
            skills=rng.sample(pool, rng.randint(2, 4)),
            backlog=rng.choice([0, 0, 1, 99]),
            aka=[company.lower().replace(" ", "")],
            title="Software / Core Engineer" if sw else "Hardware / Systems Engineer",
        )

    for org in INTERNSHIP_ORGS:
        sw = rng.random() < 0.7
        groups = (
            rng.choice([["CSE", "IT", "CCE"], list(BRANCH_WEIGHTS), ["ECE", "EEE", "CCE"]])
            if sw
            else ["ECE", "EEE", "CCE"]
        )
        add_record(
            name=org,
            kind_variants=["internship", "Intern", "Summer Internship"],
            cap=rng.randint(2, 6),
            min_cgpa=round(rng.uniform(6.5, 8.5), 1),
            groups=groups,
            skills=rng.sample(SW_SKILLS if sw else EC_SKILLS, rng.randint(2, 3)),
            backlog=rng.choice([0, 1, 99]),
            title="Summer Intern",
        )

    for guide, title in PROJECT_GUIDES:
        add_record(
            name=guide,
            kind_variants=["project", "Capstone Project", "guide project"],
            cap=rng.randint(3, 5),
            min_cgpa=round(rng.uniform(6.5, 8.0), 1),
            groups=list(BRANCH_WEIGHTS) if rng.random() < 0.4 else ["CCE", "ECE", "CSE", "IT"],
            skills=rng.sample(SW_SKILLS + EC_SKILLS, 2),
            backlog=99,
            aka=[guide.replace("Prof ", "")],
            title=title,
        )

    return rows


def generate_students(n: int = 150, duplicates: int = 8, seed: int = 42) -> list[dict[str, str]]:
    """Generate n deliberately messy student rows plus duplicate rows with degraded resumes."""
    rng = random.Random(seed + 1)
    aux_rng = random.Random(seed + 200)
    branches = rng.choices(list(BRANCH_WEIGHTS), weights=list(BRANCH_WEIGHTS.values()), k=n)
    counter: dict[str, int] = {}
    rows: list[dict[str, str]] = []
    project_names = [guide for guide, _ in PROJECT_GUIDES]

    for b in branches:
        counter[b] = counter.get(b, 0) + 1
        base_roll = f"{b}23{counter[b]:03d}"
        roll = rng.choice([base_roll, base_roll.lower(), f"{b} 23{counter[b]:03d}", base_roll + " "])
        name = f"{rng.choice(FIRST_NAMES)} {rng.choice(LAST_NAMES)}"
        cgpa_val = round(min(9.8, max(5.0, rng.gauss(7.4, 1.0))), 2)
        r = rng.random()
        if r < 0.55:
            cgpa_txt = f"{cgpa_val}"
        elif r < 0.68:
            cgpa_txt = f"{cgpa_val}".replace(".", ",")
        elif r < 0.78:
            cgpa_txt = f"{cgpa_val * 10:.1f}%"
        elif r < 0.88:
            cgpa_txt = f"{cgpa_val * 10:.1f}"
        else:
            cgpa_txt = rng.choice(["N/A", "", "-"])

        bl = rng.choices([0, 1, 2, 3], weights=[80, 12, 5, 3])[0]
        bl_txt = rng.choice(["0", "none", "NIL"]) if bl == 0 else str(bl)

        skills = rng.sample(BRANCH_SKILL_POOL[b], rng.randint(3, min(6, len(BRANCH_SKILL_POOL[b]))))
        decoy = " Familiar with javascript basics." if ("java" not in skills and rng.random() < 0.25) else ""
        templates = [
            f"Skills: {', '.join(_spell_skill(rng, s) for s in skills)}.{decoy}",
            (
                f"Built a mini project using {_spell_skill(rng, skills[0])} and "
                f"{_spell_skill(rng, skills[1])}; comfortable with {_spell_skill(rng, skills[2])}.{decoy}"
            ),
            (
                f"Interested in {_spell_skill(rng, skills[0])}. Worked on "
                f"{' and '.join(_spell_skill(rng, s) for s in skills[1:3])} during a hackathon. "
                f"Also familiar with {', '.join(_spell_skill(rng, s) for s in skills[3:]) or 'git'}.{decoy}"
            ),
        ]
        resume = rng.choice(templates)
        dept = rng.choice(BRANCHES[b])
        dept = rng.choice([dept, dept.upper(), dept + " "])

        # Deterministic courses with grades (including occasional messy grades for ETL repair)
        relevant_courses = [
            cname for cname, cskills in COURSES.items() if any(cs in skills for cs in cskills)
        ]
        if len(relevant_courses) < 3:
            extra_courses = [c for c in COURSES if c not in relevant_courses]
            relevant_courses.extend(aux_rng.sample(extra_courses, min(3 - len(relevant_courses), len(extra_courses))))
        chosen_courses = aux_rng.sample(relevant_courses, min(aux_rng.randint(3, 5), len(relevant_courses)))
        course_entries: list[str] = []
        for cname in chosen_courses:
            base_grade = round(min(98.0, max(42.0, aux_rng.gauss(cgpa_val * 9.5, 8.0))), 1)
            mess = aux_rng.random()
            if mess < 0.04:
                g_txt = f"{round(101.0 + aux_rng.uniform(1, 8), 1)}"
            elif mess < 0.07:
                g_txt = "-5"
            elif mess < 0.16:
                g_txt = f"{base_grade}%"
            elif mess < 0.24:
                g_txt = str(base_grade).replace(".", ",")
            else:
                g_txt = str(base_grade)
            course_entries.append(f"{cname}:{g_txt}")

        # Deterministic 1-3 projects per student with tech_used
        n_projects = aux_rng.randint(1, 3)
        proj_skills = aux_rng.sample(skills, min(n_projects, len(skills)))
        project_entries: list[str] = []
        for ps in proj_skills:
            ptitle = aux_rng.choice(PROJECT_TITLES_BY_SKILL.get(ps, [f"{ps.title()} Capstone"]))
            tech_list = [_spell_skill(aux_rng, ps)]
            if len(skills) > 1 and aux_rng.random() < 0.6:
                second = aux_rng.choice([s for s in skills if s != ps])
                tech_list.append(_spell_skill(aux_rng, second))
            project_entries.append(f"{ptitle} [{', '.join(tech_list)}]")

        # Deterministic 1-2 domain interests (including Cyber Security for a subset)
        student_domains: list[str] = []
        for s in skills:
            d = DOMAIN_BY_SKILL.get(s)
            if d and d not in student_domains:
                student_domains.append(d)
        if not student_domains:
            student_domains = [aux_rng.choice(DOMAINS)]
        interests = aux_rng.sample(student_domains, min(aux_rng.randint(1, 2), len(student_domains)))
        if aux_rng.random() < 0.18 and "Cyber Security" not in interests:
            interests[0] = "Cyber Security"
        interest_entries = [
            aux_rng.choice([d, d.lower(), f" {d} "]) for d in interests
        ]

        rows.append({
            "Roll No": roll,
            "Student Name": name,
            "Dept": dept,
            "CGPA/Percent": cgpa_txt,
            "Backlogs": bl_txt,
            "Resume": resume,
            "Courses": "; ".join(course_entries),
            "Projects": " | ".join(project_entries),
            "Interests": ", ".join(interest_entries),
            "Pref_Placement": _render_prefs(rng, _weighted_sample(rng, PLACEMENT_COMPANIES, rng.randint(4, 8))),
            "Pref_Internship": _render_prefs(rng, _weighted_sample(rng, INTERNSHIP_ORGS, rng.randint(3, 6))),
            "Pref_Project": _render_prefs(rng, _weighted_sample(rng, project_names, rng.randint(3, 5))),
        })

    # Add duplicate rows with whitespace/case variations and truncated resumes
    for src in rng.sample(rows, min(duplicates, len(rows))):
        dup = dict(src)
        dup["Roll No"] = dup["Roll No"].strip().lower()
        dup["Resume"] = dup["Resume"][:20]
        rows.append(dup)

    rng.shuffle(rows)
    return rows


def write_raw_dataset(raw_dir: Path = RAW_DIR, n_students: int = 150, seed: int = 42) -> tuple[Path, Path]:
    """Write openings_raw.json and students_raw.csv into raw_dir."""
    raw_dir.mkdir(parents=True, exist_ok=True)
    openings_path = raw_dir / "openings_raw.json"
    students_path = raw_dir / "students_raw.csv"

    openings = generate_openings(seed=seed)
    with openings_path.open("w", encoding="utf-8") as fh:
        json.dump(openings, fh, indent=2, ensure_ascii=False)

    students = generate_students(n=n_students, seed=seed)
    with students_path.open("w", newline="", encoding="utf-8") as fh:
        writer = csv.DictWriter(fh, fieldnames=list(students[0].keys()))
        writer.writeheader()
        writer.writerows(students)

    return students_path, openings_path


if __name__ == "__main__":
    s_path, o_path = write_raw_dataset()
    print(f"Generated raw dataset -> {s_path} and {o_path}")
