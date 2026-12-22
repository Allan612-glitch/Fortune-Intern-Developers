"""FIN Connect programs and events written by admins.

Moves the program and event text out of the frontend file finConnectData.ts into
two tables that admins edit on the admin Programs tab, filled in with the 7
programs and 8 events the landing page showed. Any on/off switch already set in
fin_connect_item_settings is carried over, then that table is removed.
"""

from datetime import date, datetime, timezone

from alembic import op
import sqlalchemy as sa

revision = "a3c5e7f9b124"
down_revision = "f2b4c6d8e012"
branch_labels = None
depends_on = None

PROGRAMS = [
    {
        "id": "ps",
        "title": "Public Speaking Training",
        "tag": "Free · Every 3 weeks",
        "lecture": "Structured over the blueprint three week masterclass cycle, this training builds confidence, organized thinking and persuasive delivery through speech drills, elevator pitches and inter departmental debate rounds. Speakers learn to open strong, evidence claims, handle questions and close with a call to action, the exact behaviours assessed at the eighty five percent pass rate evaluations by patrons and guest assessors.",
        "jobs": [
            "Corporate Trainer & Facilitator",
            "Sales & Business Development Executive",
            "PR / Communications Officer",
            "Broadcast Journalist & Presenter",
            "Consultant & Policy Advocate",
            "Event Host / MC",
        ],
        "people": [
            "Kwame Nkrumah, whose oratory mobilised a nation to independence",
            "Barack Obama, whose community organising speeches built a presidential career",
            "Winston Churchill, whose wartime broadcasts shaped public resolve",
        ],
        "demand": "The WEF Future of Jobs Report 2025 lists leadership and social influence among the fastest growing core skills; LinkedIn learning data ranks communication among the top soft skills employers screen for.",
    },
    {
        "id": "rc",
        "title": "Reading & Critical Thinking Conference",
        "tag": "Free · Annual conference",
        "lecture": "A conference format intensive on comprehension, argument analysis and evidence based judgement. Delegates practise dissecting case studies, spotting logical fallacies, synthesising sources and writing clear position papers, habits that transfer directly to exams, research and boardroom decisions.",
        "jobs": [
            "Research Analyst",
            "Journalist / Editor",
            "Policy Analyst",
            "Legal Associate",
            "Academic & Lecturer",
            "Strategy Associate",
        ],
        "people": [
            "Wole Soyinka, Nobel laureate whose career is built on critical reading and writing",
            "Chimamanda Ngozi Adichie, whose essay craft grows from disciplined reading",
            "Warren Buffett, who attributes his edge to reading 500 pages daily",
        ],
        "demand": "Analytical and critical thinking rank among the top core skills in the WEF Future of Jobs 2025; every knowledge economy role now screens for structured reasoning.",
    },
    {
        "id": "gd",
        "title": "Graphic Design Seminar",
        "tag": "Free · One month project",
        "lecture": "Hands on seminar covering branding principles, Adobe Photoshop and Canva workflows, typography, colour theory and print production. Participants leave with a verified portfolio piece, the blueprint one month skills project standard, and learn to translate a brief into a full visual identity.",
        "jobs": [
            "Graphic Designer",
            "Brand Identity Designer",
            "Social Media Designer",
            "UI / Visual Designer",
            "Print & Production Artist",
            "Marketing Creative",
        ],
        "people": [
            "Lemi Ghariokwu, the Nigerian designer whose Fela Kuti album covers became art history",
            "Rob Janoff, creator of the Apple logo",
            "Paula Scher, whose identities include Citibank and Jazz at Lincoln Center",
        ],
        "demand": "Creative content demand grows with every digital channel; Canva and Photoshop fluency appear in most marketing and communications job specs across Ghana and Africa.",
    },
    {
        "id": "sd",
        "title": "Software Development Bootcamp",
        "tag": "Free · Powered by FIN Developer Lab",
        "lecture": "A build first bootcamp run with the FIN Developer Lab: programming fundamentals, version control, APIs, databases and a shipped capstone project. Students learn to decompose problems, write testable code and deploy, the lab standard of productive, efficient and scalable digital solutions.",
        "jobs": [
            "Frontend / Backend / Full-stack Developer",
            "Mobile App Developer",
            "QA / Test Engineer",
            "Junior DevOps Engineer",
            "Technical Support Engineer",
            "Freelance Software Contractor",
        ],
        "people": [
            "Herman Chinery-Hesse, Ghana software pioneer behind SoftTribe",
            "Olugbenga Agboola, Flutterwave founder who grew from engineer to fintech CEO",
            "Satya Nadella, who rose from software engineer to Microsoft CEO",
        ],
        "demand": "Software talent remains among the most hired globally; WEF 2025 places technology literacy and AI collaboration in the fastest growing skill cluster.",
    },
    {
        "id": "da",
        "title": "Data Analytics Bootcamp",
        "tag": "Free · Six week track",
        "lecture": "From spreadsheets to insight: Excel modelling, SQL querying, Power BI dashboards and data storytelling. Participants clean real datasets, build management reports and defend conclusions, the exact workflow used by bank and telecom analytics desks.",
        "jobs": [
            "Data Analyst",
            "Business Intelligence Analyst",
            "Operations / Sales Analyst",
            "Research & Monitoring Officer",
            "Reporting Analyst",
            "Data Visualization Specialist",
        ],
        "people": [
            "DJ Patil, who coined the term data scientist and served as US Chief Data Scientist",
            "Strive Masiyiwa, whose telecom expansion is driven by data led decisions",
            "Analytics desks at MTN Ghana and Ecobank, where FIN fellows practise today",
        ],
        "demand": "Analytical thinking is the number one core skill in WEF Future of Jobs 2025; data and AI literacy are the fastest growing requirements across banking, telecoms and public administration.",
    },
    {
        "id": "ns",
        "title": "Networking Seminar",
        "tag": "Free · Quarterly",
        "lecture": "Practical training on professional networks: weak tie outreach, mentorship requests, LinkedIn positioning, follow up etiquette and community building. Delegates leave with a ninety day networking plan and three scheduled professional conversations.",
        "jobs": [
            "Business Development & Partnerships Roles",
            "Sales & Account Management",
            "Community Manager",
            "Programme Officer",
            "Any role, referrals accelerate every search",
        ],
        "people": [
            "Reid Hoffman, LinkedIn founder who built a career on professional alliances",
            "Aliko Dangote, whose partnerships span African markets",
            "Tony Elumelu, whose foundation network powers 10,000+ entrepreneurs",
        ],
        "demand": "LinkedIn research consistently shows a large majority of roles are filled through networks and referrals before public posting, so networking is a hiring channel, not a social habit.",
    },
    {
        "id": "cs",
        "title": "FIN Career Summit",
        "tag": "Free · Annual flagship",
        "lecture": "The network flagship gathering: employer panels, live recruitment drives, portfolio clinics, pitch stages and the National Summit qualification round. One day compresses months of outreach as students meet hiring managers, alumni and partners face to face.",
        "jobs": [
            "Graduate Trainee placements",
            "Internship & attachment offers",
            "On the spot interview slots",
            "Mentorship matches",
            "Freelance & contract leads",
        ],
        "people": [
            "World Economic Forum style summits that launched global careers",
            "Tony Elumelu Foundation entrepreneurship programmes",
            "Africa Youth Awards platforms that spotlight young talent",
        ],
        "demand": "Early talent pipelines are now standard practice for employers; summit style exposure events remain the highest conversion channel between students and recruiters.",
    },
]

EVENTS = [
    {
        "id": "summit-2026",
        "area": "programs",
        "program_id": "cs",
        "icon": "cast",
        "tone": "navy",
        "event_date": date(2026, 11, 12),
        "title": "FIN Career Summit 2026",
        "location": "Accra International Conference Centre",
        "body": "Three days of employer panels, live recruitment drives, portfolio clinics and the pitch stage. Two thousand delegates, forty exhibitors, one network.",
    },
    {
        "id": "da-cohort-4",
        "area": "programs",
        "program_id": "da",
        "icon": "chart",
        "tone": "blue",
        "event_date": date(2026, 12, 5),
        "title": "Data Analytics Bootcamp · Cohort 4",
        "location": "Online + FIN Hub, Accra",
        "body": "Six week track from Excel to Power BI with a verified dashboard artefact at the end. Seats are limited to forty fellows.",
    },
    {
        "id": "gd-seminar",
        "area": "programs",
        "program_id": "gd",
        "icon": "pen",
        "tone": "orange",
        "event_date": date(2027, 1, 17),
        "title": "Graphic Design Seminar",
        "location": "KNUST Chapter, Kumasi",
        "body": "One month project on branding, Photoshop and Canva. Leave with a verified portfolio piece and print production know how.",
    },
    {
        "id": "launchpad-finale",
        "area": "programs",
        "program_id": "ps",
        "icon": "cap",
        "tone": "green",
        "event_date": date(2027, 2, 18),
        "title": "Launchpad Campus Tour Finale",
        "location": "KNUST, Kumasi — Ghana",
        "body": "The annual Chapter Public Speaking and Pitch Competition. Winners advance to the FIN National Summit with mentorship attached.",
    },
    {
        "id": "networking-q1",
        "area": "programs",
        "program_id": "ns",
        "icon": "net",
        "tone": "wine",
        "event_date": date(2027, 3, 14),
        "title": "Networking Seminar Q1",
        "location": "UPSA, Accra",
        "body": "Weak tie outreach, mentorship requests and LinkedIn positioning. Leave with a ninety day plan and three booked conversations.",
    },
    {
        "id": "rc-conference",
        "area": "programs",
        "program_id": "rc",
        "icon": "book",
        "tone": "gold",
        "event_date": date(2027, 4, 24),
        "title": "Reading & Critical Thinking Conference",
        "location": "UCC, Cape Coast",
        "body": "Case dissection, fallacy spotting and position paper writing with research fellows and editors.",
    },
    {
        "id": "lab-cohort-4",
        "area": "lab",
        "program_id": None,
        "icon": "code",
        "tone": "blue",
        "event_date": date(2027, 1, 30),
        "title": "Lab Cohort 4 Applications Open",
        "location": "Remote + FIN Hub, Accra",
        "body": "Five tracks, paid work sample for shortlisted applicants, then squad onboarding with a mentor and a shipped project per cycle.",
    },
    {
        "id": "partner-briefing",
        "area": "partners",
        "program_id": None,
        "icon": "net",
        "tone": "wine",
        "event_date": date(2026, 11, 26),
        "title": "Partner Onboarding Briefing",
        "location": "Online · Teams + WhatsApp",
        "body": "A working session for HR and CSR leads: endorsement workflow, assessment forms, placement reporting and summit priority access.",
    },
]


def upgrade() -> None:
    programs = op.create_table(
        "fin_connect_programs",
        sa.Column("id", sa.String(length=64), nullable=False),
        sa.Column("title", sa.String(length=200), nullable=False),
        sa.Column("tag", sa.String(length=120), nullable=False),
        sa.Column("lecture", sa.Text(), nullable=False),
        sa.Column("jobs", sa.JSON(), nullable=False),
        sa.Column("people", sa.JSON(), nullable=False),
        sa.Column("demand", sa.Text(), nullable=False),
        sa.Column("sort_order", sa.Integer(), nullable=False),
        sa.Column("is_active", sa.Boolean(), nullable=False),
        sa.Column("updated_by", sa.Uuid(), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(["updated_by"], ["users.id"], ondelete="SET NULL"),
        sa.PrimaryKeyConstraint("id"),
    )
    events = op.create_table(
        "fin_connect_events",
        sa.Column("id", sa.String(length=64), nullable=False),
        sa.Column("area", sa.String(length=16), nullable=False),
        sa.Column("program_id", sa.String(length=64), nullable=True),
        sa.Column("icon", sa.String(length=16), nullable=False),
        sa.Column("tone", sa.String(length=16), nullable=False),
        sa.Column("event_date", sa.Date(), nullable=False),
        sa.Column("title", sa.String(length=200), nullable=False),
        sa.Column("location", sa.String(length=200), nullable=False),
        sa.Column("body", sa.Text(), nullable=False),
        sa.Column("is_active", sa.Boolean(), nullable=False),
        sa.Column("updated_by", sa.Uuid(), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(["program_id"], ["fin_connect_programs.id"]),
        sa.ForeignKeyConstraint(["updated_by"], ["users.id"], ondelete="SET NULL"),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index("ix_fin_connect_events_program_id", "fin_connect_events", ["program_id"])

    now = datetime.now(timezone.utc)
    stamps = {"is_active": True, "updated_by": None, "created_at": now, "updated_at": now}
    op.bulk_insert(programs, [
        {**program, "sort_order": index, **stamps} for index, program in enumerate(PROGRAMS, start=1)
    ])
    op.bulk_insert(events, [{**event, **stamps} for event in EVENTS])

    # Keep switches admins already set with the old on/off table.
    for table in ("fin_connect_programs", "fin_connect_events"):
        op.execute(f"""
            UPDATE {table} SET is_active = s.is_active, updated_by = s.updated_by, updated_at = s.updated_at
            FROM fin_connect_item_settings AS s WHERE s.item_id = {table}.id
        """)
    op.drop_table("fin_connect_item_settings")


def downgrade() -> None:
    op.create_table(
        "fin_connect_item_settings",
        sa.Column("item_id", sa.String(length=64), nullable=False),
        sa.Column("is_active", sa.Boolean(), nullable=False),
        sa.Column("updated_by", sa.Uuid(), nullable=True),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(["updated_by"], ["users.id"], ondelete="SET NULL"),
        sa.PrimaryKeyConstraint("item_id"),
    )
    # Switched-off items go back into the old table; added items and edited text are lost.
    for table in ("fin_connect_programs", "fin_connect_events"):
        op.execute(f"""
            INSERT INTO fin_connect_item_settings (item_id, is_active, updated_by, updated_at)
            SELECT id, is_active, updated_by, updated_at FROM {table} WHERE NOT is_active
        """)
    op.drop_index("ix_fin_connect_events_program_id", table_name="fin_connect_events")
    op.drop_table("fin_connect_events")
    op.drop_table("fin_connect_programs")
