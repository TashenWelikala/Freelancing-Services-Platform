"""Safely prepare or populate fictional coursework data in FreelanceDB.

Default mode is read-only. Applying changes requires --apply and the explicit
--confirm-target FreelanceDB flag. Apply mode backs up the database first and
uses one transaction for all subsequent inserts and updates. No rows are
deleted. New account passwords are generated securely and stored only as
Werkzeug hashes. A local credential sheet is excluded from Git and restricted
to the current Windows user.
"""

from __future__ import annotations

import argparse
import hashlib
import os
import secrets
import subprocess
import sys
import tempfile
from datetime import date, datetime, timedelta, timezone
from decimal import Decimal
from pathlib import Path

from werkzeug.security import generate_password_hash

REPOSITORY_ROOT = Path(__file__).resolve().parents[1]
DEMO_CREDENTIALS_PATH = Path(__file__).resolve().with_name("demo_accounts.local.txt")
LOCAL_BACKUP_DIR = Path.home() / "Documents" / "FreelanceDBBackups"
MANUAL_BACKUP_PATH = "/var/opt/mssql/data/FreelanceDB_ManualBackup_01.bak"
if str(REPOSITORY_ROOT) not in sys.path:
    sys.path.insert(0, str(REPOSITORY_ROOT))

from db import get_connection  # noqa: E402


TARGETS = {
    "Users": 21,
    "Clients": 10,
    "Freelancers": 10,
    "Skills": 15,
    "Services": 10,
    "FreelancerSkills": 30,
    "FreelancerServices": 25,
    "Projects": 20,
    "ProjectRequirements": 40,
    "Proposals": 35,
    "Assignments": 15,
    "Payments": 10,
    "Reviews": 20,
}


SKILLS = [
    ("Python Machine Learning", "Python model development, evaluation, and deployment."),
    ("Computer Vision", "Image, video, and visual recognition systems."),
    ("Natural Language Processing", "Text analytics, search, translation, and language models."),
    ("Generative AI and LLM Integration", "Grounded language model applications and evaluation."),
    ("Time Series Forecasting", "Demand, capacity, and operational forecasting."),
    ("MLOps and Model Deployment", "Reliable model serving, monitoring, and release workflows."),
    ("Cloud AI Architecture", "Secure cloud architecture for data and AI workloads."),
    ("Robotics and ROS", "Robotics software, ROS integration, and perception workflows."),
    ("OCR and Document AI", "Document classification, extraction, and verification."),
    ("Recommendation Systems", "Personalized ranking and product recommendation."),
    ("Data Engineering", "Data pipelines, quality controls, and warehouse integration."),
    ("IoT Sensor Analytics", "Telemetry processing and sensor-based anomaly detection."),
    ("Responsible AI Evaluation", "Model quality, fairness, safety, and explainability."),
    ("Vector Search", "Semantic retrieval, embeddings, and retrieval-augmented generation."),
    ("AI Workflow Automation", "Human-reviewed automation for business operations."),
]


CLIENTS = [
    ("Nadeesha Jayawardena", "Individual"),
    ("Lanka Harvest Foods (Pvt) Ltd", "Organization"),
    ("Ruwan Abeysekera", "Individual"),
    ("Serendib Retail Group (Pvt) Ltd", "Organization"),
    ("Maya Fernando", "Individual"),
    ("Ceylon Mobility Labs (Pvt) Ltd", "Organization"),
    ("Ishara Wijesinghe", "Individual"),
    ("BlueKite Logistics Lanka (Pvt) Ltd", "Organization"),
    ("Kavindu Dias", "Individual"),
]


FREELANCERS = [
    (
        "Aarav Senanayake",
        "Machine Learning Engineer",
        "Designs forecasting and classification systems for operational data, with careful validation and maintainable Python services.",
        Decimal("14500.00"),
    ),
    (
        "Mina Okafor",
        "Computer Vision Specialist",
        "Builds image and video understanding pipelines for search, quality inspection, and safety monitoring across varied camera environments.",
        Decimal("17800.00"),
    ),
    (
        "Ravi Subramaniam",
        "AI Solutions Architect",
        "Plans secure AI platforms from data ingestion through deployment, observability, governance, and human review.",
        Decimal("22000.00"),
    ),
    (
        "Amara Mensah",
        "Data Scientist",
        "Turns commercial and operational datasets into measurable experiments, interpretable forecasts, and decision-ready dashboards.",
        Decimal("15800.00"),
    ),
    (
        "Tharushi Liyanage",
        "NLP Engineer",
        "Develops multilingual search, document processing, and conversational systems with evaluation tailored to local language needs.",
        Decimal("16500.00"),
    ),
    (
        "Daniel Kimani",
        "Generative AI Developer",
        "Creates grounded assistant experiences using retrieval, access controls, quality evaluation, and clear escalation paths.",
        Decimal("19000.00"),
    ),
]


EXISTING_CLEANUPS = [
    {
        "table": "Skills",
        "key": "SkillID=1",
        "current": "gesgfg — shfdc",
        "replacement": "Python Machine Learning — Python model development, evaluation, and deployment.",
    },
    {
        "table": "Skills",
        "key": "SkillID=2",
        "current": "dsjfglfdfsds — rjtyuio;likujhjygftfdrseawS",
        "replacement": "Computer Vision — Image, video, and visual recognition systems.",
    },
    {
        "table": "FreelancerSkills",
        "key": "FreelancerID=1003, SkillID=2",
        "current": "Expert, 60 years of experience",
        "replacement": "Expert, 7 years of experience",
    },
    {
        "table": "Projects",
        "key": "ProjectID=1",
        "current": "idk; gibberish description; LKR 100,000,000; deadline 2089-04-03",
        "replacement": "Intelligent CCTV Video Search Engine; detailed brief; LKR 5,800,000.",
    },
    {
        "table": "Projects",
        "key": "ProjectID=2",
        "current": "shut the world; gibberish description; LKR 2,240,000,000; deadline 2099-09-08",
        "replacement": "Multilingual AI Assistant; detailed brief; LKR 2,500,000.",
    },
    {
        "table": "Projects",
        "key": "ProjectID=3",
        "current": "game; gibberish description; deadline 2045-07-08",
        "replacement": "Retail Product Recommendation Engine; detailed brief; LKR 1,400,000.",
    },
    {
        "table": "Proposals",
        "key": "ProposalID=1 (ProjectID=1)",
        "current": "gibberish cover letter; 10 delivery days; accepted bid LKR 5,000,000",
        "replacement": "professional cover letter; 45 delivery days; preserve accepted bid and linked payment.",
    },
    {
        "table": "Proposals",
        "key": "ProposalID=2 (ProjectID=2)",
        "current": "ahahahahahahaha; 600 delivery days; accepted bid LKR 2,000",
        "replacement": "professional cover letter; 45 delivery days; LKR 1,850,000.",
    },
    {
        "table": "ProjectRequirements",
        "key": "ProjectID=2, SkillID=2",
        "current": "Expert Computer Vision requirement on a multilingual assistant project",
        "replacement": "Intermediate Natural Language Processing requirement.",
    },
]


PROJECT_SPECS = [
    ("Intelligent Inventory Management", "An AI inventory planning workflow for a Colombo distributor. Combine point-of-sale history, supplier lead times, and seasonal patterns to forecast reorder quantities, flag stock-out risk, and explain recommendations to purchasing staff. Include a review queue and CSV export.", Decimal("4200000"), "AI Automation", ["Python Machine Learning", "Time Series Forecasting", "Data Engineering"]),
    ("Smart Food Waste Monitoring System", "Create a food waste monitoring pilot for a hotel kitchen. Use labelled weigh-station events and menu context to identify recurring waste patterns, estimate avoidable cost, and provide weekly recommendations. Include a simple dashboard and a documented approach to data quality.", Decimal("3150000"), "Computer Vision", ["Computer Vision", "Data Engineering"]),
    ("Customer Support AI Chatbot for Travel Services", "Build a retrieval-grounded support assistant for a Sri Lankan travel operator. The system should answer from approved policy documents, support English and Sinhala content, cite its source passages, and hand uncertain or sensitive questions to a human agent.", Decimal("3800000"), "Chatbot Development", ["Natural Language Processing", "Generative AI and LLM Integration"]),
    ("Retail Demand Forecasting System", "Develop store-level demand forecasts for a regional retailer using sales, promotions, holidays, and stock availability. Compare a baseline with candidate models, document forecast error by category, and provide a repeatable monthly refresh process.", Decimal("4600000"), "Machine Learning", ["Python Machine Learning", "Time Series Forecasting"]),
    ("Automated Invoice Recognition for SMEs", "Create an invoice intake service that classifies supplier documents, extracts key fields, and flags low-confidence values for review. Include an evaluation set, audit-friendly corrections, and export to a standard accounting import format.", Decimal("2850000"), "AI Development", ["OCR and Document AI", "AI Workflow Automation"]),
    ("Product Recommendation Engine for E-commerce", "Design a product ranking prototype for a growing online store. Combine catalogue attributes and anonymized interaction events, provide a cold-start fallback, and report ranking quality using an agreed offline evaluation set.", Decimal("5200000"), "Generative AI", ["Recommendation Systems", "Python Machine Learning"]),
    ("Traffic Monitoring System for Kandy", "Prototype a traffic monitoring pipeline from fixed-camera video. Estimate vehicle counts and queue length by time interval, blur identifiable faces where practical, and publish aggregate results to a review dashboard rather than tracking individuals.", Decimal("6100000"), "Computer Vision", ["Computer Vision", "Cloud AI Architecture"]),
    ("Predictive Maintenance Platform for Manufacturing", "Use machine telemetry and maintenance history to surface early warning signals for production equipment. Include a baseline anomaly model, alert thresholds that operators can tune, and a clear maintenance-event feedback loop.", Decimal("5450000"), "Data Analytics", ["IoT Sensor Analytics", "Python Machine Learning"]),
    ("Generative AI Knowledge Assistant for Legal Services", "Build an internal document assistant that answers from an approved knowledge collection, links to source passages, respects access boundaries, and records unanswered questions for content owners. Use synthetic documents only for the coursework demonstration.", Decimal("4900000"), "Generative AI", ["Generative AI and LLM Integration", "Vector Search"]),
    ("Robotics Vision for Warehouse Sorting", "Develop a perception prototype for sorting parcels by visible label and package class. Include a camera calibration note, representative lighting tests, ROS integration guidance, and a safe manual override for uncertain detections.", Decimal("7300000"), "Computer Vision", ["Robotics and ROS", "Computer Vision"]),
    ("Multilingual Public Service Information Assistant", "Create an evaluated information assistant for public service FAQs in English, Sinhala, and Tamil. It should use an approved content set, show citations, avoid inventing eligibility rules, and route ambiguous questions to a support officer.", Decimal("5750000"), "Natural Language Processing", ["Natural Language Processing", "Responsible AI Evaluation"]),
    ("AI-Based SME Loan Document Triage", "Build a document triage workflow that classifies a synthetic application pack, extracts required fields, and highlights missing evidence. Recommendations must remain advisory, explain their basis, and keep a human reviewer in control.", Decimal("4400000"), "AI Consulting", ["OCR and Document AI", "Responsible AI Evaluation"]),
    ("Predictive Energy Use for Commercial Buildings", "Forecast daily energy demand for a small commercial property portfolio using meter readings, weather summaries, and operating schedules. Deliver interpretable drivers, anomaly alerts, and a practical model monitoring plan.", Decimal("3650000"), "Data Analytics", ["Time Series Forecasting", "IoT Sensor Analytics"]),
    ("AI Workflow Automation for Insurance Claims", "Automate intake and routing for a synthetic claims dataset. Extract document metadata, prioritize incomplete submissions, and preserve an audit trail of staff corrections without making claim approval decisions.", Decimal("4250000"), "AI Automation", ["AI Workflow Automation", "OCR and Document AI"]),
    ("Responsible AI Model Evaluation Toolkit", "Prepare a reusable evaluation harness for a customer-facing classifier. Report performance by agreed test slices, document limitations, and add a release checklist covering privacy, robustness, and human escalation.", Decimal("2950000"), "AI Consulting", ["Responsible AI Evaluation", "MLOps and Model Deployment"]),
    ("Semantic Search for a Research Library", "Build semantic discovery for a small research library with filters, keyword fallback, and relevance feedback. Use a synthetic document collection, document embedding refresh steps, and provide clear source links in results.", Decimal("3350000"), "Natural Language Processing", ["Vector Search", "Natural Language Processing"]),
    ("Computer Vision Quality Inspection Pilot", "Prototype a visual inspection workflow for packaged goods. Compare image capture conditions, classify a small set of visible defects, and provide confidence-based escalation instead of silently rejecting uncertain items.", Decimal("5700000"), "Computer Vision", ["Computer Vision", "MLOps and Model Deployment"]),
]


PROJECT_CLEAN_REPLACEMENTS = {
    1: {
        "ProjectTitle": "Intelligent CCTV Video Search Engine",
        "Description": "Create a privacy-aware search prototype for a retail security team. Index approved CCTV clips by time, camera, and visual event so staff can find relevant footage without manually reviewing entire recordings. Include an operator review step, access logging, and documented retention assumptions.\n\nCoursework demonstration brief; all organizations and activity are fictional. Demo reference: FAI-CLEAN-P01.",
        "Budget": Decimal("5800000.00"),
        "Deadline": date(2027, 1, 31),
    },
    2: {
        "ProjectTitle": "Multilingual AI Assistant",
        "Description": "Develop a grounded information assistant for a regional travel service. Support English, Sinhala, and Tamil questions using approved itinerary and policy documents, cite supporting passages, and escalate uncertain answers to staff. The demonstration should use fictional content and include a small quality evaluation.\n\nCoursework demonstration brief; no real service or customer records are involved. Demo reference: FAI-CLEAN-P02.",
        "Budget": Decimal("2500000.00"),
        "Deadline": date(2027, 4, 30),
    },
    3: {
        "ProjectTitle": "Retail Product Recommendation Engine",
        "Description": "Prototype personalized product discovery for a fictional online retailer. Combine product attributes with synthetic browsing events, include a cold-start strategy, and compare ranking quality against a simple popularity baseline. Provide an explanation of privacy-safe event handling.\n\nCoursework demonstration brief; all catalogue and interaction data are synthetic. Demo reference: FAI-CLEAN-P03.",
        "Budget": Decimal("1400000.00"),
        "Deadline": date(2027, 5, 31),
    },
}


EXISTING_PROPOSAL_REPLACEMENTS = {
    1: {
        "project_id": 1,
        "old_cover": "biscufv;uqweqavbf;uqevbaUO'CBCVUI;Wbvbdcvbhae hvbjkvbAB:UOjabfvobv'ouabvabqOBObOBoaebiAVBUICB[O",
        "cover": "I would begin with a short discovery phase to confirm camera formats, search filters, and privacy constraints. I can deliver a searchable clip-index prototype, measure retrieval quality on an agreed synthetic evaluation set, and document operator review and access logging. The demonstration will not use real CCTV footage.",
        "delivery": 45,
    },
    2: {
        "project_id": 2,
        "old_cover": "ahahahahahahaha",
        "cover": "I would structure the assistant around an approved multilingual knowledge set, then evaluate answer grounding and escalation behavior in English, Sinhala, and Tamil. The handoff includes a source-linked prototype, a test report, and practical notes for updating content safely.",
        "delivery": 45,
        "bid": Decimal("1850000.00"),
    },
}


REVIEW_TEXT = {
    "Client": [
        "The prototype made the review workflow easier to follow and included clear notes on uncertain results.",
        "Communication was consistent, and the evaluation summary helped us understand the model's limits.",
        "The delivery included a useful handover, documented assumptions, and practical next steps.",
        "The solution was organized around our synthetic requirements and was straightforward to demonstrate.",
        "The freelancer handled edge cases carefully and explained where a human review remains important.",
        "The final walkthrough was clear, with reproducible examples and a thoughtful quality checklist.",
        "The work was delivered professionally and included clear guidance for future iteration.",
        "The team appreciated the careful treatment of low-confidence results and transparent reporting.",
        "The implementation was well scoped and the supporting notes made the demonstration convincing.",
    ],
    "Freelancer": [
        "The client provided clear acceptance criteria and timely feedback throughout the demonstration.",
        "Requirements were well organized, which made it easier to focus on evaluation and handover.",
        "The review process was constructive and gave useful direction for the final iteration.",
        "The client responded promptly to questions and helped keep the scope realistic.",
        "Collaboration was professional, and the synthetic examples were available when needed.",
        "Feedback was specific and practical, with a smooth final review meeting.",
        "The client kept decisions timely and made the coursework demonstration easy to complete.",
        "The engagement was clearly scoped and communication remained respectful.",
        "The client reviewed milestones carefully and provided helpful follow-up notes.",
    ],
}


def _count(cursor, table):
    cursor.execute(f"SELECT COUNT_BIG(*) FROM dbo.[{table}]")
    return int(cursor.fetchone()[0])


def _lookup(cursor, table, column, value):
    cursor.execute(f"SELECT [{column}] FROM dbo.[{table}] WHERE [{column}] = ?", value)
    record = cursor.fetchone()
    return record[0] if record else None


def _table_counts(cursor):
    return {table: _count(cursor, table) for table in TARGETS}


def _show_plan(cursor):
    counts = _table_counts(cursor)
    print("READ-ONLY PLAN — no database rows will be changed")
    print("Expected live target: FreelanceDB")
    print("Current counts and minimum targets:")
    for table, target in TARGETS.items():
        planned = max(0, target - counts[table])
        print(f"  {table}: {counts[table]} / {target} (minimum); up to {planned} new rows")
    print("Existing records proposed for content updates (IDs retained):")
    for item in EXISTING_CLEANUPS:
        print(f"  {item['table']} {item['key']}: {item['current']} -> {item['replacement']}")
    print("Existing freelancer login/profile rows with placeholder-looking fields (preserved; no email, name, or profile update is planned):")
    cursor.execute(
        """
        SELECT u.UserID, u.Email, f.FullName, f.ProfileTitle,
               (SELECT COUNT(*) FROM dbo.Proposals p WHERE p.FreelancerID = f.FreelancerID) AS ProposalCount,
               (SELECT COUNT(*) FROM dbo.Assignments a JOIN dbo.Proposals p ON p.ProposalID = a.ProposalID WHERE p.FreelancerID = f.FreelancerID) AS AssignmentCount
        FROM dbo.Users u
        JOIN dbo.Freelancers f ON f.UserID = u.UserID
        WHERE u.UserID IN (3, 4, 1002, 1003)
        ORDER BY u.UserID
        """
    )
    for account in cursor.fetchall():
        print(
            f"  UserID={account.UserID}; {account.Email}; {account.FullName}; "
            f"profile={account.ProfileTitle}; proposals={account.ProposalCount}; "
            f"assignments={account.AssignmentCount}"
        )
    print("All existing login emails and display names, including the administrator, are preserved.")
    print("No record deletions are planned.")
    print("New payments will be coursework simulations; no money will be transferred.")


def _update_record(cursor, table, key_column, key, expected, desired):
    columns = list(dict.fromkeys([*expected.keys(), *desired.keys()]))
    select = ", ".join(f"[{column}]" for column in columns)
    cursor.execute(
        f"SELECT {select} FROM dbo.[{table}] WHERE [{key_column}] = ?",
        key,
    )
    record = cursor.fetchone()
    if record is None:
        raise RuntimeError(f"Expected existing {table}.{key_column}={key} was not found.")
    current = dict(zip(columns, record))
    if all(current[column] == desired[column] for column in desired):
        return False
    if not all(current[column] == value for column, value in expected.items()):
        raise RuntimeError(
            f"Existing {table}.{key_column}={key} changed since audit; refusing an unsafe update."
        )
    assignments = ", ".join(f"[{column}] = ?" for column in desired)
    values = [*desired.values(), key]
    cursor.execute(
        f"UPDATE dbo.[{table}] SET {assignments} WHERE [{key_column}] = ?",
        values,
    )
    return True


def _clean_audited_content(cursor, skill_ids):
    updated = 0
    cursor.execute(
        "SELECT ProficiencyLevel, YearsOfExperience FROM dbo.FreelancerSkills WHERE FreelancerID = 1003 AND SkillID = 2"
    )
    experience = cursor.fetchone()
    if experience:
        if experience.ProficiencyLevel == "Expert" and experience.YearsOfExperience == 60:
            cursor.execute(
                "UPDATE dbo.FreelancerSkills SET YearsOfExperience = 7 WHERE FreelancerID = 1003 AND SkillID = 2 AND YearsOfExperience = 60"
            )
            updated += 1
        elif experience.ProficiencyLevel != "Expert" or experience.YearsOfExperience != 7:
            raise RuntimeError("The audited 60-year skill record changed; refusing an unsafe update.")
    for project_id, desired in PROJECT_CLEAN_REPLACEMENTS.items():
        old_titles = {1: "idk", 2: "shut the world", 3: "game"}
        updated += _update_record(
            cursor,
            "Projects",
            "ProjectID",
            project_id,
            {"ProjectTitle": old_titles[project_id]},
            desired,
        )

    updated += _update_record(
        cursor,
        "Proposals",
        "ProposalID",
        1,
        {"ProjectID": 1, "ProposalStatus": "Accepted", "CoverLetter": EXISTING_PROPOSAL_REPLACEMENTS[1]["old_cover"]},
        {"CoverLetter": EXISTING_PROPOSAL_REPLACEMENTS[1]["cover"], "DeliveryDays": 45},
    )
    updated += _update_record(
        cursor,
        "Proposals",
        "ProposalID",
        2,
        {"ProjectID": 2, "ProposalStatus": "Accepted", "CoverLetter": EXISTING_PROPOSAL_REPLACEMENTS[2]["old_cover"]},
        {"CoverLetter": EXISTING_PROPOSAL_REPLACEMENTS[2]["cover"], "DeliveryDays": 45, "BidAmount": Decimal("1850000.00")},
    )

    nlp_skill_id = skill_ids["Natural Language Processing"]
    cursor.execute(
        "SELECT RequiredLevel, Notes FROM dbo.ProjectRequirements WHERE ProjectID = 2 AND SkillID = 2"
    )
    current = cursor.fetchone()
    if current:
        cursor.execute(
            "UPDATE dbo.ProjectRequirements SET SkillID = ?, RequiredLevel = ?, Notes = ? WHERE ProjectID = 2 AND SkillID = 2 AND RequiredLevel = ?",
            (nlp_skill_id, "Intermediate", "Language understanding and retrieval quality.", current.RequiredLevel),
        )
        if cursor.rowcount == 0:
            raise RuntimeError("Existing Project 2 skill requirement changed; refusing an unsafe update.")
        updated += 1
    else:
        cursor.execute(
            "SELECT 1 FROM dbo.ProjectRequirements WHERE ProjectID = 2 AND SkillID = ?",
            nlp_skill_id,
        )
        if not cursor.fetchone():
            raise RuntimeError("Expected Project 2 requirement was not found.")
    return updated


def _ensure_skills(cursor):
    ids = {}
    inserted = 0
    updated = 0
    for name, description in SKILLS:
        cursor.execute("SELECT SkillID FROM dbo.Skills WHERE SkillName = ?", name)
        record = cursor.fetchone()
        if record:
            ids[name] = record[0]
            continue
        audited_id = 1 if name == SKILLS[0][0] else 2 if name == SKILLS[1][0] else None
        audited_values = {
            1: ("gesgfg", "shfdc"),
            2: ("dsjfglfdfsds", "rjtyuio;likujhjygftfdrseawS"),
        }
        if audited_id is not None:
            cursor.execute(
                "SELECT SkillName, Description FROM dbo.Skills WHERE SkillID = ?",
                audited_id,
            )
            old = cursor.fetchone()
            if old and (old.SkillName, old.Description) == audited_values[audited_id]:
                cursor.execute(
                    "UPDATE dbo.Skills SET SkillName = ?, Description = ? WHERE SkillID = ?",
                    (name, description, audited_id),
                )
                ids[name] = audited_id
                updated += 1
                continue
            if old and old.SkillName == name:
                ids[name] = audited_id
                continue
            if old:
                raise RuntimeError(
                    f"Audited SkillID {audited_id} changed since review; refusing an unsafe catalog update."
                )
        cursor.execute(
            "INSERT INTO dbo.Skills (SkillName, Description) OUTPUT INSERTED.SkillID VALUES (?, ?)",
            (name, description),
        )
        ids[name] = cursor.fetchone()[0]
        inserted += 1
    return ids, inserted, updated


def _ensure_profiles(cursor, password_hash):
    inserted_users = 0
    inserted_clients = 0
    inserted_freelancers = 0

    def account_id(email, role):
        nonlocal inserted_users
        cursor.execute("SELECT UserID, Role FROM dbo.Users WHERE Email = ?", email)
        account = cursor.fetchone()
        if account:
            if account.Role != role:
                raise RuntimeError(f"Demo email {email} already exists with a different role.")
            return account.UserID
        cursor.execute(
            "INSERT INTO dbo.Users (Email, PasswordHash, Role, IsActive) OUTPUT INSERTED.UserID VALUES (?, ?, ?, 1)",
            (email, password_hash, role),
        )
        inserted_users += 1
        return cursor.fetchone()[0]

    cursor.execute("SELECT COUNT_BIG(*) FROM dbo.Clients")
    client_count = int(cursor.fetchone()[0])
    for index, (name, client_type) in enumerate(CLIENTS, start=1):
        if client_count >= TARGETS["Clients"]:
            break
        email = f"client{index:02d}@example.com"
        user_id = account_id(email, "Client")
        cursor.execute("SELECT ClientID FROM dbo.Clients WHERE UserID = ?", user_id)
        if not cursor.fetchone():
            cursor.execute(
                "INSERT INTO dbo.Clients (UserID, ClientName, ClientType) VALUES (?, ?, ?)",
                (user_id, name, client_type),
            )
            inserted_clients += 1
            client_count += 1

    cursor.execute("SELECT COUNT_BIG(*) FROM dbo.Freelancers")
    freelancer_count = int(cursor.fetchone()[0])
    for index, (name, title, bio, rate) in enumerate(FREELANCERS, start=1):
        if freelancer_count >= TARGETS["Freelancers"]:
            break
        email = f"freelancer{index:02d}@example.com"
        user_id = account_id(email, "Freelancer")
        cursor.execute("SELECT FreelancerID FROM dbo.Freelancers WHERE UserID = ?", user_id)
        if not cursor.fetchone():
            cursor.execute(
                "INSERT INTO dbo.Freelancers (UserID, FullName, ProfileTitle, Bio, HourlyRate, Status) VALUES (?, ?, ?, ?, ?, 'Active')",
                (user_id, name, title, bio, rate),
            )
            inserted_freelancers += 1
            freelancer_count += 1

    cursor.execute("SELECT ClientID, UserID FROM dbo.Clients ORDER BY ClientID")
    clients = cursor.fetchall()
    cursor.execute("SELECT FreelancerID, UserID, FullName, ProfileTitle FROM dbo.Freelancers ORDER BY FreelancerID")
    freelancers = cursor.fetchall()
    return clients, freelancers, (inserted_users, inserted_clients, inserted_freelancers)


def _ensure_services(cursor):
    cursor.execute("SELECT ServiceID, ServiceName FROM dbo.Services")
    found = {record.ServiceName: record.ServiceID for record in cursor.fetchall()}
    required = [
        "AI Development", "Chatbot Development", "Data Analytics", "Machine Learning",
        "Computer Vision", "AI Automation", "Natural Language Processing", "AI Consulting",
        "Model Training", "Generative AI",
    ]
    missing = [name for name in required if name not in found]
    if missing:
        raise RuntimeError(f"Required service categories are missing: {', '.join(missing)}")
    return found


def _ensure_freelancer_catalog_links(cursor, freelancers, services, skills):
    skills_by_index = [skills[name] for name, _ in SKILLS]
    skill_sets = [
        (0, 2, 6), (1, 0, 9), (2, 3, 7), (1, 5, 8), (2, 10, 11),
        (5, 6, 13), (7, 12, 14), (8, 11, 4), (9, 0, 14), (10, 3, 12),
    ]
    skill_inserted = 0
    for index, freelancer in enumerate(freelancers):
        chosen = skill_sets[index % len(skill_sets)]
        for offset, skill_index in enumerate(chosen):
            skill_id = skills_by_index[skill_index]
            cursor.execute(
                "SELECT 1 FROM dbo.FreelancerSkills WHERE FreelancerID = ? AND SkillID = ?",
                (freelancer.FreelancerID, skill_id),
            )
            if cursor.fetchone():
                continue
            level = ("Advanced", "Expert", "Intermediate")[(index + offset) % 3]
            experience = 3 + ((index * 2 + offset) % 9)
            cursor.execute(
                "INSERT INTO dbo.FreelancerSkills (FreelancerID, SkillID, ProficiencyLevel, YearsOfExperience) VALUES (?, ?, ?, ?)",
                (freelancer.FreelancerID, skill_id, level, experience),
            )
            skill_inserted += 1

    service_values = list(services.values())
    service_inserted = 0
    for index, freelancer in enumerate(freelancers):
        service_count = 2 if index < 5 else 3
        for offset in range(service_count):
            service_id = service_values[(index + offset) % len(service_values)]
            cursor.execute(
                "SELECT 1 FROM dbo.FreelancerServices WHERE FreelancerID = ? AND ServiceID = ?",
                (freelancer.FreelancerID, service_id),
            )
            if cursor.fetchone():
                continue
            rate = Decimal(12500 + index * 950 + offset * 1700).quantize(Decimal("0.01"))
            availability = "Unavailable" if (index + offset) % 7 == 0 else "Available"
            cursor.execute(
                "INSERT INTO dbo.FreelancerServices (FreelancerID, ServiceID, ServiceRate, AvailabilityStatus) VALUES (?, ?, ?, ?)",
                (freelancer.FreelancerID, service_id, rate, availability),
            )
            service_inserted += 1
    return skill_inserted, service_inserted


def _ensure_projects(cursor, clients, services, skills):
    client_ids = [record.ClientID for record in clients]
    project_ids = []
    inserted_projects = 0
    inserted_requirements = 0
    for index, (title, description, budget, service_name, required_skills) in enumerate(PROJECT_SPECS, start=1):
        reference = f"FAI-DEMO-P{index:02d}"
        cursor.execute(
            "SELECT ProjectID FROM dbo.Projects WHERE Description LIKE ?",
            f"%Demo reference: {reference}.%",
        )
        existing = cursor.fetchone()
        if existing:
            project_id = existing.ProjectID
        else:
            initial_status = "Cancelled" if index in (14, 15) else "Open"
            deadline = date(2027, 3, 1) if index % 2 else date(2027, 5, 31)
            cursor.execute(
                "INSERT INTO dbo.Projects (ClientID, ServiceID, ProjectTitle, Description, Budget, Deadline, Status) OUTPUT INSERTED.ProjectID VALUES (?, ?, ?, ?, ?, ?, ?)",
                (
                    client_ids[(index - 1) % len(client_ids)],
                    services[service_name],
                    title,
                    f"{description}\n\nCoursework demonstration brief; all parties and data are fictional. Demo reference: {reference}.",
                    budget,
                    deadline,
                    initial_status,
                ),
            )
            project_id = cursor.fetchone()[0]
            inserted_projects += 1

        project_ids.append(project_id)
        for skill_name in required_skills:
            skill_id = skills[skill_name]
            cursor.execute(
                "SELECT 1 FROM dbo.ProjectRequirements WHERE ProjectID = ? AND SkillID = ?",
                (project_id, skill_id),
            )
            if cursor.fetchone():
                continue
            level = "Advanced" if index % 3 == 0 else "Intermediate"
            note = f"Demonstration requirement for {skill_name.lower()}."
            cursor.execute(
                "INSERT INTO dbo.ProjectRequirements (ProjectID, SkillID, RequiredLevel, Notes) VALUES (?, ?, ?, ?)",
                (project_id, skill_id, level, note),
            )
            inserted_requirements += 1
    return project_ids, inserted_projects, inserted_requirements


def _proposal_cover(name, title, project_title):
    return (
        f"I am a {title} and would approach {project_title} in short, reviewable milestones. "
        f"I would first confirm the available synthetic inputs and success measures, then build a baseline, "
        f"evaluate edge cases, and provide a documented handover. I will keep uncertain results visible for human review. "
        f"I would be glad to walk through the evaluation plan with {name}."
    )


def _insert_proposal(cursor, project_id, freelancer, bid, days, project_title):
    cursor.execute(
        "SELECT ProposalID, ProposalStatus FROM dbo.Proposals WHERE ProjectID = ? AND FreelancerID = ?",
        (project_id, freelancer.FreelancerID),
    )
    existing = cursor.fetchone()
    if existing:
        return existing.ProposalID, False
    cover = _proposal_cover(freelancer.FullName, freelancer.ProfileTitle, project_title)
    cursor.execute(
        "INSERT INTO dbo.Proposals (ProjectID, FreelancerID, BidAmount, DeliveryDays, CoverLetter, ProposalStatus) OUTPUT INSERTED.ProposalID VALUES (?, ?, ?, ?, ?, 'Pending')",
        (project_id, freelancer.FreelancerID, bid, days, cover),
    )
    return cursor.fetchone()[0], True


def _ensure_proposals_and_assignments(cursor, project_ids, freelancers, clients):
    inserted_proposals = 0
    inserted_assignments = 0
    new_assignment_specs = []
    accepted_specs = []
    for index in range(13):
        spec = PROJECT_SPECS[index]
        freelancer = freelancers[index % len(freelancers)]
        bid = (spec[2] * Decimal("0.82")).quantize(Decimal("0.01"))
        proposal_id, inserted = _insert_proposal(
            cursor, project_ids[index], freelancer, bid, 24 + (index % 6) * 7, spec[0]
        )
        inserted_proposals += int(inserted)
        cursor.execute("SELECT ProposalStatus FROM dbo.Proposals WHERE ProposalID = ?", proposal_id)
        status = cursor.fetchone()[0]
        cursor.execute("SELECT AssignmentID FROM dbo.Assignments WHERE ProposalID = ?", proposal_id)
        assignment = cursor.fetchone()
        if status == "Pending":
            client_user_id = clients[(index) % len(clients)].UserID
            cursor.execute(
                "EXEC dbo.sp_AcceptProposal @ProjectID = ?, @ProposalID = ?, @UserID = ?",
                (project_ids[index], proposal_id, client_user_id),
            )
        elif status != "Accepted":
            raise RuntimeError(f"Demo proposal {proposal_id} cannot be accepted from status {status}.")
        cursor.execute("SELECT AssignmentID FROM dbo.Assignments WHERE ProposalID = ?", proposal_id)
        assignment = cursor.fetchone()
        if not assignment:
            raise RuntimeError(f"Acceptance procedure did not create an assignment for proposal {proposal_id}.")
        if status == "Pending":
            inserted_assignments += 1
        spec_record = {
            "project_id": project_ids[index],
            "proposal_id": proposal_id,
            "assignment_id": assignment.AssignmentID,
            "client_user_id": clients[index % len(clients)].UserID,
            "project_title": spec[0],
        }
        accepted_specs.append(spec_record)
        new_assignment_specs.append(spec_record)

    open_project_indices = [15, 16]
    inserted_open = 0
    days = [18, 24, 30, 35, 42, 48, 55, 63, 70, 84]
    shares = [Decimal("0.72"), Decimal("0.76"), Decimal("0.79"), Decimal("0.81"), Decimal("0.84"), Decimal("0.86"), Decimal("0.88"), Decimal("0.90"), Decimal("0.93"), Decimal("0.95")]
    for project_index in open_project_indices:
        spec = PROJECT_SPECS[project_index]
        project_id = project_ids[project_index]
        for freelancer_index, freelancer in enumerate(freelancers):
            bid = (spec[2] * shares[freelancer_index]).quantize(Decimal("0.01"))
            _, inserted = _insert_proposal(
                cursor, project_id, freelancer, bid, days[freelancer_index], spec[0]
            )
            inserted_open += int(inserted)
    inserted_proposals += inserted_open
    return inserted_proposals, new_assignment_specs, accepted_specs, inserted_assignments


def _transition_demo_assignments(cursor, assignment_specs):
    completed = []
    for index, item in enumerate(assignment_specs):
        if index < 9:
            new_status = "Completed"
            end_date = date.today()
            completed.append(item)
        elif index == 9:
            new_status = "In Progress"
            end_date = None
        else:
            new_status = "Assigned"
            end_date = None

        cursor.execute("SELECT AssignmentStatus FROM dbo.Assignments WHERE AssignmentID = ?", item["assignment_id"])
        current_assignment = cursor.fetchone()[0]
        cursor.execute("SELECT Status FROM dbo.Projects WHERE ProjectID = ?", item["project_id"])
        current_project = cursor.fetchone()[0]
        if current_assignment == new_status and current_project == new_status:
            continue
        if current_assignment != "Assigned" or current_project != "Assigned":
            raise RuntimeError("Demo assignment state differs from the expected initial state; refusing an unsafe transition.")
        cursor.execute(
            "UPDATE dbo.Assignments SET AssignmentStatus = ?, EndDate = ? WHERE AssignmentID = ?",
            (new_status, end_date, item["assignment_id"]),
        )
        cursor.execute(
            "UPDATE dbo.Projects SET Status = ? WHERE ProjectID = ?",
            (new_status, item["project_id"]),
        )
    return completed


def _ensure_payments(cursor, completed_specs):
    inserted = 0
    methods = ["Bank Transfer", "Credit Card", "Debit Card", "Cash", "Bank Transfer", "Credit Card", "Debit Card", "Cash", "Bank Transfer"]
    for index, item in enumerate(completed_specs):
        cursor.execute("SELECT PaymentID FROM dbo.Payments WHERE AssignmentID = ?", item["assignment_id"])
        if cursor.fetchone():
            continue
        cursor.execute(
            "EXEC dbo.sp_RecordPayment @AssignmentID = ?, @UserID = ?, @PaymentMethod = ?",
            (item["assignment_id"], item["client_user_id"], methods[index % len(methods)]),
        )
        cursor.execute("SELECT PaymentID FROM dbo.Payments WHERE AssignmentID = ?", item["assignment_id"])
        if not cursor.fetchone():
            raise RuntimeError(f"Payment procedure did not record assignment {item['assignment_id']}.")
        inserted += 1
    return inserted


def _ensure_reviews(cursor, completed_specs):
    inserted = 0
    client_ratings = [5, 4, 5, 4, 3, 5, 4, 4, 5]
    freelancer_ratings = [5, 4, 4, 5, 4, 3, 5, 4, 5]
    for index, item in enumerate(completed_specs):
        for role, ratings in (("Client", client_ratings), ("Freelancer", freelancer_ratings)):
            cursor.execute(
                "SELECT ReviewID FROM dbo.Reviews WHERE AssignmentID = ? AND ReviewerRole = ?",
                (item["assignment_id"], role),
            )
            if cursor.fetchone():
                continue
            cursor.execute(
                "INSERT INTO dbo.Reviews (AssignmentID, ReviewerRole, Rating, Comments) VALUES (?, ?, ?, ?)",
                (item["assignment_id"], role, ratings[index], REVIEW_TEXT[role][index]),
            )
            inserted += 1
    return inserted


def _validate(cursor):
    cursor.execute("DBCC CHECKCONSTRAINTS WITH ALL_CONSTRAINTS")
    violations = cursor.fetchall() if cursor.description else []
    if violations:
        raise RuntimeError("SQL Server reported foreign-key or check-constraint violations.")

    counts = _table_counts(cursor)
    missing = [f"{table}={counts[table]}/{target}" for table, target in TARGETS.items() if counts[table] < target]
    if missing:
        raise RuntimeError("Minimum record targets were not met: " + ", ".join(missing))

    cursor.execute(
        """
        SELECT COUNT(*) FROM dbo.Proposals p
        WHERE p.ProposalStatus = 'Accepted'
          AND (SELECT COUNT(*) FROM dbo.Proposals x WHERE x.ProjectID = p.ProjectID AND x.ProposalStatus = 'Accepted') > 1
        """
    )
    if cursor.fetchone()[0]:
        raise RuntimeError("More than one accepted proposal exists for a project.")
    cursor.execute(
        """
        SELECT COUNT(*) FROM dbo.Assignments a
        JOIN dbo.Proposals p ON p.ProposalID = a.ProposalID
        WHERE p.ProposalStatus <> 'Accepted'
        """
    )
    if cursor.fetchone()[0]:
        raise RuntimeError("An assignment references a proposal that is not accepted.")
    cursor.execute(
        """
        SELECT COUNT(*) FROM dbo.Payments pay
        JOIN dbo.Assignments a ON a.AssignmentID = pay.AssignmentID
        JOIN dbo.Proposals pr ON pr.ProposalID = a.ProposalID
        JOIN dbo.Projects p ON p.ProjectID = pr.ProjectID
        WHERE pay.Amount <> pr.BidAmount OR a.AssignmentStatus <> 'Completed'
           OR p.Status <> 'Completed' OR pr.ProposalStatus <> 'Accepted'
        """
    )
    if cursor.fetchone()[0]:
        raise RuntimeError("Payment status or amount does not match completed work.")
    cursor.execute(
        """
        SELECT COUNT(*) FROM dbo.Reviews r
        JOIN dbo.Assignments a ON a.AssignmentID = r.AssignmentID
        JOIN dbo.Proposals pr ON pr.ProposalID = a.ProposalID
        JOIN dbo.Projects p ON p.ProjectID = pr.ProjectID
        WHERE a.AssignmentStatus <> 'Completed' OR p.Status <> 'Completed'
           OR pr.ProposalStatus <> 'Accepted'
        """
    )
    if cursor.fetchone()[0]:
        raise RuntimeError("A review references work that is not completed.")
    return counts


def _backup_database(connection):
    path = MANUAL_BACKUP_PATH
    connection.autocommit = True
    cursor = connection.cursor()
    cursor.execute("EXEC master.dbo.xp_fileexist ?", path)
    file_exists = cursor.fetchone()
    cursor.close()
    if not file_exists or file_exists[0] != 1:
        raise RuntimeError(f"The approved SQL Server backup is missing inside the container: {path}")

    escaped_path = path.replace("'", "''")
    cursor = connection.cursor()
    cursor.execute(f"RESTORE VERIFYONLY FROM DISK = N'{escaped_path}' WITH CHECKSUM")
    cursor.close()
    cursor = connection.cursor()
    cursor.execute(f"RESTORE HEADERONLY FROM DISK = N'{escaped_path}'")
    header = cursor.fetchone()
    columns = [item[0] for item in cursor.description]
    cursor.close()
    if not header:
        raise RuntimeError("The approved backup has no readable SQL Server backup header.")
    metadata = dict(zip(columns, header))
    if metadata.get("DatabaseName") != "FreelanceDB" or metadata.get("BackupType") != 1:
        raise RuntimeError("The approved backup is not a full FreelanceDB database backup.")
    finish_time = metadata.get("BackupFinishDate")
    if not finish_time:
        raise RuntimeError("The approved backup header has no finish time.")
    finish_utc = finish_time.replace(tzinfo=timezone.utc)
    now_utc = datetime.now(timezone.utc)
    if finish_utc > now_utc + timedelta(minutes=10) or now_utc - finish_utc > timedelta(days=7):
        raise RuntimeError("The approved FreelanceDB backup is not recent enough (maximum age: seven days).")

    LOCAL_BACKUP_DIR.mkdir(parents=True, exist_ok=True)
    principal = _current_windows_principal()
    subprocess.run(
        [
            "icacls",
            str(LOCAL_BACKUP_DIR),
            "/inheritance:r",
            "/grant:r",
            f"{principal}:(OI)(CI)F",
            "NT AUTHORITY\\SYSTEM:(OI)(CI)F",
        ],
        capture_output=True,
        text=True,
        check=True,
    )
    local_backup = LOCAL_BACKUP_DIR / Path(path).name
    subprocess.run(
        ["docker", "cp", f"sqlserver:{path}", str(local_backup)],
        capture_output=True,
        text=True,
        check=True,
    )
    _restrict_file_to_current_user(local_backup)
    container_hash = subprocess.run(
        ["docker", "exec", "sqlserver", "sha256sum", path],
        capture_output=True,
        text=True,
        check=True,
    ).stdout.split()[0]
    local_hash = hashlib.sha256(local_backup.read_bytes()).hexdigest()
    if local_hash != container_hash:
        raise RuntimeError("The local backup copy does not match the verified container backup.")

    connection.autocommit = False
    print(
        "Existing backup reverified and copied outside the repository: "
        f"{local_backup}; database=FreelanceDB; finished={finish_time}; SHA-256 matched."
    )


def _load_or_generate_demo_password(cursor):
    cursor.execute(
        "SELECT COUNT_BIG(*) FROM dbo.Users WHERE Email LIKE 'client[0-9][0-9]@example.com' OR Email LIKE 'freelancer[0-9][0-9]@example.com'"
    )
    existing_demo_accounts = int(cursor.fetchone()[0])
    if existing_demo_accounts:
        if not DEMO_CREDENTIALS_PATH.exists():
            raise RuntimeError(
                "Demo accounts already exist but the ignored local credential file is missing; refusing to change their passwords."
            )
        for line in DEMO_CREDENTIALS_PATH.read_text(encoding="utf-8").splitlines():
            if line.startswith("DEMO_PASSWORD="):
                password = line.partition("=")[2]
                if len(password) >= 24:
                    return password, generate_password_hash(password)
        raise RuntimeError("The local demo credential file is invalid; refusing to change existing demo account passwords.")
    password = secrets.token_urlsafe(30)
    return password, generate_password_hash(password)


def _current_windows_principal():
    result = subprocess.run(
        ["whoami"], capture_output=True, text=True, check=True
    )
    return result.stdout.strip()


def _restrict_file_to_current_user(path):
    principal = _current_windows_principal()
    subprocess.run(
        ["icacls", str(path), "/inheritance:r", "/grant:r", f"{principal}:(F)"],
        capture_output=True,
        text=True,
        check=True,
    )


def _write_local_credentials(password):
    lines = [
        "Fictional coursework demo accounts",
        "Do not commit or share this file.",
        "DEMO_PASSWORD=" + password,
        "",
        "Client accounts:",
    ]
    lines.extend(f"client{index:02d}@example.com — {name}" for index, (name, _kind) in enumerate(CLIENTS, start=1))
    lines.extend(["", "Freelancer accounts:"])
    lines.extend(
        f"freelancer{index:02d}@example.com — {record[0]} ({record[1]})"
        for index, record in enumerate(FREELANCERS, start=1)
    )
    content = "\n".join(lines) + "\n"
    temporary_path = None
    try:
        with tempfile.NamedTemporaryFile(
            mode="w",
            encoding="utf-8",
            newline="\n",
            dir=DEMO_CREDENTIALS_PATH.parent,
            prefix=".demo_accounts_",
            suffix=".tmp",
            delete=False,
        ) as temporary:
            temporary.write(content)
            temporary.flush()
            os.fsync(temporary.fileno())
            temporary_path = Path(temporary.name)
        _restrict_file_to_current_user(temporary_path)
        os.replace(temporary_path, DEMO_CREDENTIALS_PATH)
        _restrict_file_to_current_user(DEMO_CREDENTIALS_PATH)
    except Exception:
        if temporary_path and temporary_path.exists():
            temporary_path.unlink(missing_ok=True)
        raise


def _verify_application_login(email, password, expected_endpoint):
    from app import app as flask_app

    old_testing = flask_app.config.get("TESTING")
    old_csrf = flask_app.config.get("WTF_CSRF_ENABLED")
    flask_app.config.update(TESTING=True, WTF_CSRF_ENABLED=False)
    try:
        response = flask_app.test_client().post(
            "/login",
            data={"email": email, "password": password},
            environ_base={"REMOTE_ADDR": "127.0.0.1"},
        )
        return (
            response.status_code == 302
            and response.headers.get("Location", "").endswith(expected_endpoint)
        )
    finally:
        flask_app.config["TESTING"] = old_testing
        flask_app.config["WTF_CSRF_ENABLED"] = old_csrf


def _verify_application_surfaces(admin_user_id, freelancer_email, demo_password):
    from app import app as flask_app

    old_testing = flask_app.config.get("TESTING")
    old_csrf = flask_app.config.get("WTF_CSRF_ENABLED")
    flask_app.config.update(TESTING=True, WTF_CSRF_ENABLED=False)
    try:
        connection = get_connection()
        try:
            cursor = connection.cursor()
            cursor.execute(
                "SELECT MIN(ServiceID) FROM dbo.FreelancerServices WHERE AvailabilityStatus = 'Available'"
            )
            service_id = cursor.fetchone()[0]
        finally:
            connection.close()
        if service_id is None:
            raise RuntimeError("No available demo freelancer service was found for marketplace verification.")

        public_client = flask_app.test_client()
        for path in ("/projects", "/services", "/freelancers"):
            response = public_client.get(path, environ_base={"REMOTE_ADDR": "192.0.2.180"})
            if response.status_code != 200:
                raise RuntimeError(f"Post-population public route check failed for {path}.")
        response = public_client.get(
            f"/services?service_id={service_id}",
            environ_base={"REMOTE_ADDR": "192.0.2.180"},
        )
        if response.status_code != 200:
            raise RuntimeError("Post-population selected service marketplace check failed.")

        freelancer_client = flask_app.test_client()
        response = freelancer_client.post(
            "/login",
            data={"email": freelancer_email, "password": demo_password},
            environ_base={"REMOTE_ADDR": "192.0.2.181"},
        )
        if response.status_code != 302 or not response.headers.get("Location", "").endswith("/freelancer/dashboard"):
            raise RuntimeError("Post-population freelancer route login check failed.")
        for path in ("/freelancer/profile", "/payments"):
            response = freelancer_client.get(path)
            if response.status_code != 200:
                raise RuntimeError(f"Post-population freelancer route check failed for {path}.")

        admin_client = flask_app.test_client()
        with admin_client.session_transaction() as session:
            session["user_id"] = admin_user_id
        # role_required reloads the administrator's active role from SQL Server.
        response = admin_client.get("/reports")
        if response.status_code != 200:
            raise RuntimeError("Post-population Admin Reports route check failed.")
        return True
    finally:
        flask_app.config["TESTING"] = old_testing
        flask_app.config["WTF_CSRF_ENABLED"] = old_csrf


def populate(cursor, password_hash):
    updates = 0
    skills, skill_inserted, skill_updated = _ensure_skills(cursor)
    updates += skill_updated
    updates += _clean_audited_content(cursor, skills)
    clients, freelancers, profile_counts = _ensure_profiles(cursor, password_hash)
    services = _ensure_services(cursor)
    freelancer_skill_inserted, freelancer_service_inserted = _ensure_freelancer_catalog_links(
        cursor, freelancers, services, skills
    )
    project_ids, project_inserted, requirements_inserted = _ensure_projects(
        cursor, clients, services, skills
    )
    proposals_inserted, assignment_specs, _, assignments_inserted = _ensure_proposals_and_assignments(
        cursor, project_ids, freelancers, clients
    )
    completed_specs = _transition_demo_assignments(cursor, assignment_specs)
    payments_inserted = _ensure_payments(cursor, completed_specs)
    reviews_inserted = _ensure_reviews(cursor, completed_specs)
    counts = _validate(cursor)
    return {
        "updated_existing_records": updates,
        "inserted_skills": skill_inserted,
        "inserted_users": profile_counts[0],
        "inserted_clients": profile_counts[1],
        "inserted_freelancers": profile_counts[2],
        "inserted_freelancer_skills": freelancer_skill_inserted,
        "inserted_freelancer_services": freelancer_service_inserted,
        "inserted_projects": project_inserted,
        "inserted_project_requirements": requirements_inserted,
        "inserted_proposals": proposals_inserted,
        "inserted_assignments": assignments_inserted,
        "inserted_payments": payments_inserted,
        "inserted_reviews": reviews_inserted,
        "final_counts": counts,
    }


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--apply", action="store_true", help="Apply the reviewed demonstration data plan.")
    parser.add_argument("--confirm-target", help="Must be exactly FreelanceDB when --apply is used.")
    args = parser.parse_args(argv)

    if os.getenv("DB_NAME", "").strip().casefold() != "freelancedb":
        raise SystemExit("DB_NAME must explicitly be FreelanceDB. The utility will not use a fallback database.")
    if args.apply and args.confirm_target != "FreelanceDB":
        raise SystemExit("Apply mode requires --confirm-target FreelanceDB.")

    connection = get_connection()
    try:
        cursor = connection.cursor()
        cursor.execute("SELECT DB_NAME()")
        actual_database = cursor.fetchone()[0]
        if actual_database.casefold() != "freelancedb":
            raise SystemExit("Connected database is not FreelanceDB; no changes were made.")
        if not args.apply:
            _show_plan(cursor)
            return 0

        cursor.execute("SELECT TOP (1) UserID, Email, PasswordHash FROM dbo.Users WHERE Role = 'Admin' AND IsActive = 1 ORDER BY UserID")
        admin = cursor.fetchone()
        if not admin:
            raise SystemExit("No active administrator account exists; refusing population.")
        admin_user_id, admin_email, original_admin_hash = admin
        demo_password, password_hash = _load_or_generate_demo_password(cursor)
        with tempfile.NamedTemporaryFile(dir=DEMO_CREDENTIALS_PATH.parent, delete=False) as probe:
            probe_path = Path(probe.name)
        try:
            _restrict_file_to_current_user(probe_path)
        finally:
            probe_path.unlink(missing_ok=True)
        _backup_database(connection)
        try:
            # pyodbc starts the transaction implicitly because autocommit is off.
            # An explicit BEGIN here nests transactions, so one commit would
            # leave locks held and block the post-population login checks.
            result = populate(cursor, password_hash)
            connection.commit()
        except Exception:
            connection.rollback()
            raise

        demo_client_login = _verify_application_login(
            "client01@example.com", demo_password, "/client/dashboard"
        )
        demo_freelancer_login = _verify_application_login(
            "freelancer01@example.com", demo_password, "/freelancer/dashboard"
        )
        cursor.execute("SELECT Role, IsActive, PasswordHash FROM dbo.Users WHERE UserID = ?", admin_user_id)
        admin_after = cursor.fetchone()
        admin_preserved = bool(
            admin_after
            and admin_after.Role == "Admin"
            and admin_after.IsActive
            and admin_after.PasswordHash == original_admin_hash
        )
        if not (demo_client_login and demo_freelancer_login and admin_preserved):
            raise RuntimeError("Post-population login or administrator preservation check failed. The transaction is committed; the verified pre-change backup is available.")
        _verify_application_surfaces(admin_user_id, "freelancer01@example.com", demo_password)
        _write_local_credentials(demo_password)
        print("Post-population demo client/freelancer login checks passed.")
        print("Administrator remains active with unchanged password hash; Admin Reports role access passed.")
        print("Post-population Projects, Services, Freelancer Directory/profile, earnings, and Admin Reports checks passed.")
        print("Demo account login details saved to the Git-ignored local file: database/demo_accounts.local.txt")

        print("Population completed; all generated organizations, accounts, projects, reviews, and payments are fictional demonstrations.")
        print("Updated existing records:", result["updated_existing_records"])
        for key, value in result.items():
            if key in {"updated_existing_records", "final_counts"}:
                continue
            print(f"{key}: {value}")
        print("Final table counts:")
        for table, count in result["final_counts"].items():
            print(f"  {table}: {count}")
        print("No records were deleted. The generated payments are simulated and no funds were transferred.")
        return 0
    finally:
        connection.close()


if __name__ == "__main__":
    raise SystemExit(main())
