"""Ground-truth evaluation dataset for parser + matcher evaluation.

ALL resumes and job descriptions here are SYNTHETIC, authored for evaluation.
No real personal data is used. Ground truth is hand-labeled by the dataset
author; `truth` fields use canonical skill names from skill_vocabulary.

Resume truth schema:
  name, email, phone (or None), skills (canonical names), exp_years (float),
  education (list of substring markers expected in education lines),
  has_dates (bool — whether explicit date ranges exist in text)

Job truth schema:
  required_skills (canonical), preferred_skills, min_years, degree,
  relevance grades per resume id: 2 = strong match, 1 = partial, 0 = poor
"""

RESUMES = [
    {
        "id": "RES_BACKEND_STRONG",
        "text": """Alex Rivera
alex.rivera@example.com
+1 415 555 0132

EXPERIENCE
Senior Backend Engineer, TechCorp (2019 - Present)
- Designed REST APIs with Python and FastAPI serving 2M requests/day
- Built PostgreSQL schemas and optimized queries; migrated to AWS
- Containerized services with Docker and orchestrated on Kubernetes

Software Engineer, StartUp Inc (2017 - 2019)
- Django monolith, MySQL, Redis caching layer

EDUCATION
B.S. Computer Science, State University, 2017

SKILLS
Python, FastAPI, Django, PostgreSQL, AWS, Docker, Kubernetes, Redis, GraphQL
""",
        "truth": {
            "name": "Alex Rivera",
            "email": "alex.rivera@example.com",
            "skills": ["Python", "FastAPI", "Django", "PostgreSQL", "MySQL",
                       "AWS", "Docker", "Kubernetes", "Redis", "GraphQL",
                       "REST API"],
            "exp_years": 9.0,
            "education_markers": ["computer science", "b.s"],
            "has_dates": True,
        },
    },
    {
        "id": "RES_BACKEND_MID",
        "text": """Priya Sharma
priya.sharma@example.com

Experience
Backend Developer, DataSoft (2021 - Present)
- Maintained Django APIs backed by MySQL
- Wrote unit tests with pytest

Junior Developer, WebAgency (2020 - 2021)
- HTML/CSS pages and JavaScript helpers

Education
B.E. Computer Science, City College, 2020

Skills: Python, Django, MySQL, JavaScript, Git, pytest
""",
        "truth": {
            "name": "Priya Sharma",
            "email": "priya.sharma@example.com",
            "skills": ["Python", "Django", "MySQL", "JavaScript", "Git",
                       "pytest", "HTML", "CSS"],
            "exp_years": 6.0,
            "education_markers": ["computer science", "b.e"],
            "has_dates": True,
        },
    },
    {
        "id": "RES_FRONTEND",
        "text": """Marcus Lee
marcus.lee@example.com

Work Experience
Frontend Developer, ShopUI (2020 - Present)
- Built React single-page apps with TypeScript and Redux
- Styled components with CSS and Tailwind CSS
- Integrated REST APIs; wrote tests with Jest and Cypress

Education
B.S. Information Technology, Metro University, 2020

Skills
JavaScript, TypeScript, React, Redux, CSS, HTML, Tailwind CSS, Jest, Cypress, REST API
""",
        "truth": {
            "name": "Marcus Lee",
            "email": "marcus.lee@example.com",
            "skills": ["JavaScript", "TypeScript", "React", "Redux", "CSS",
                       "HTML", "Tailwind CSS", "Jest", "Cypress", "REST API"],
            "exp_years": 6.0,
            "education_markers": ["information technology", "b.s"],
            "has_dates": True,
        },
    },
    {
        "id": "RES_DATA",
        "text": """Sofia Nguyen
sofia.nguyen@example.com

Professional Experience
Data Scientist, InsightLab (2019 - Present)
- Built churn models with scikit-learn and pandas
- Ran A/B analyses; produced dashboards in Tableau
- Wrote SQL queries against PostgreSQL warehouses

Data Analyst, RetailCo (2017 - 2019)
- Excel reporting and Python automation scripts

Education
M.S. Statistics, State University, 2019
B.S. Mathematics, City College, 2017

Skills: Python, SQL, pandas, scikit-learn, statistics, Tableau, Excel, PostgreSQL
""",
        "truth": {
            "name": "Sofia Nguyen",
            "email": "sofia.nguyen@example.com",
            "skills": ["Python", "SQL", "Pandas", "scikit-learn", "Statistics",
                       "Tableau", "Excel", "PostgreSQL", "Data Science",
                       "Data Analysis"],
            "exp_years": 9.0,
            "education_markers": ["statistics", "mathematics"],
            "has_dates": True,
        },
    },
    {
        "id": "RES_DEVOPS",
        "text": """David Kim
david.kim@example.com
+44 20 7946 0958

Experience
Site Reliability Engineer, CloudNine (2018 - Present)
- Operated Kubernetes clusters on AWS across 3 regions
- Wrote Terraform modules; managed CI/CD in Jenkins
- Linux administration, Prometheus and Grafana monitoring

Systems Admin, HostPro (2016 - 2018)
- VMware virtualization, Nginx reverse proxies

Education
B.S. Computer Engineering, Tech Institute, 2016

Skills: Linux, AWS, Kubernetes, Terraform, Jenkins, Docker, CI/CD, Prometheus, Grafana, Nginx, Ansible, Python
""",
        "truth": {
            "name": "David Kim",
            "email": "david.kim@example.com",
            "phone": "+44 20 7946 0958",
            "skills": ["Linux", "AWS", "Kubernetes", "Terraform", "Jenkins",
                       "Docker", "CI/CD", "Prometheus", "Grafana", "Nginx",
                       "Ansible", "Python", "VMware"],
            "exp_years": 10.0,
            "education_markers": ["computer engineering", "b.s"],
            "has_dates": True,
        },
    },
    {
        "id": "RES_JUNIOR",
        "text": """Emma Wilson
emma.wilson@example.com

Experience
Software Engineering Intern, BigTech (2024 - Present)
- Assisted with Python scripts and unit tests

Education
B.S. Computer Science (expected 2026), State University

Skills: Python, Git, HTML, CSS
""",
        "truth": {
            "name": "Emma Wilson",
            "email": "emma.wilson@example.com",
            "skills": ["Python", "Git", "HTML", "CSS"],
            "exp_years": 2.0,
            "education_markers": ["computer science", "expected"],
            "has_dates": True,
        },
    },
    {
        "id": "RES_MANAGER",
        "text": """Robert Chen
robert.chen@example.com

Experience
Operations Manager, RetailPlus (2014 - Present)
- Managed store teams of 20+; owned scheduling and inventory
- Prepared Excel reports for regional directors
- Coordinated vendor contracts and budgets

Assistant Manager, RetailPlus (2012 - 2014)
- Cash handling, customer service, visual merchandising

Education
B.A. Business Administration, Business School, 2012

Skills: Project Management, Leadership, Excel, Communication, Budgeting
""",
        "truth": {
            "name": "Robert Chen",
            "email": "robert.chen@example.com",
            "skills": ["Project Management", "Leadership", "Excel"],
            "exp_years": 14.0,
            "education_markers": ["business", "b.a"],
            "has_dates": True,
        },
    },
    {
        "id": "RES_FULLSTACK",
        "text": """Aisha Patel
aisha.patel@example.com

Experience
Full Stack Engineer, FinApp (2020 - Present)
- Node.js APIs with Express backed by PostgreSQL
- React dashboards with TypeScript on the frontend
- Dockerized deploys on AWS

Junior Developer, AgencyX (2018 - 2020)
- PHP and MySQL internal tools

Education
B.S. Computer Science, Tech University, 2018

Skills: JavaScript, TypeScript, React, Node.js, Express, PostgreSQL, Python, AWS, Docker, PHP, MySQL
""",
        "truth": {
            "name": "Aisha Patel",
            "email": "aisha.patel@example.com",
            "skills": ["JavaScript", "TypeScript", "React", "Node.js",
                       "Express", "PostgreSQL", "Python", "AWS", "Docker",
                       "PHP", "MySQL", "Full Stack"],
            "exp_years": 8.0,
            "education_markers": ["computer science", "b.s"],
            "has_dates": True,
        },
    },
]

JOBS = [
    {
        "id": "JD_BACKEND",
        "text": """Senior Backend Engineer

We are looking for a backend engineer with 5+ years of experience building
scalable services.

Requirements:
- Python with FastAPI or Django
- PostgreSQL
- AWS
- Docker and Kubernetes

Preferred qualifications:
- Redis
- GraphQL
- Terraform

Bachelor's degree in Computer Science or equivalent required.
""",
        "truth": {
            "required_skills": ["Python", "FastAPI", "Django", "PostgreSQL",
                                "AWS", "Docker", "Kubernetes"],
            "min_years": 5.0,
            "degree": "bachelor",
            # graded relevance: 2 strong, 1 partial, 0 poor
            "relevance": {
                "RES_BACKEND_STRONG": 2, "RES_BACKEND_MID": 1,
                "RES_DATA": 1, "RES_DEVOPS": 1, "RES_FULLSTACK": 2,
                "RES_FRONTEND": 0, "RES_JUNIOR": 0, "RES_MANAGER": 0,
            },
        },
    },
    {
        "id": "JD_FRONTEND",
        "text": """Frontend Engineer

3+ years of experience required.

Requirements:
- JavaScript and TypeScript
- React
- CSS
- REST API integration

Preferred qualifications:
- Redux
- Jest

Bachelor's degree required.
""",
        "truth": {
            "required_skills": ["JavaScript", "TypeScript", "React", "CSS",
                                "REST API"],
            "min_years": 3.0,
            "degree": "bachelor",
            "relevance": {
                "RES_FRONTEND": 2, "RES_FULLSTACK": 2, "RES_BACKEND_MID": 1,
                "RES_BACKEND_STRONG": 0, "RES_DATA": 0, "RES_DEVOPS": 0,
                "RES_JUNIOR": 0, "RES_MANAGER": 0,
            },
        },
    },
    {
        "id": "JD_DATA",
        "text": """Data Scientist

4+ years of experience in data science or analytics.

Requirements:
- Python
- SQL
- pandas
- scikit-learn
- Statistics

Preferred qualifications:
- Tableau
- Excel

Bachelor's degree in a quantitative field required.
""",
        "truth": {
            "required_skills": ["Python", "SQL", "Pandas", "scikit-learn",
                                "Statistics"],
            "min_years": 4.0,
            "degree": "bachelor",
            "relevance": {
                "RES_DATA": 2, "RES_BACKEND_STRONG": 1, "RES_BACKEND_MID": 1,
                "RES_FULLSTACK": 1, "RES_FRONTEND": 0, "RES_DEVOPS": 0,
                "RES_JUNIOR": 0, "RES_MANAGER": 1,
            },
        },
    },
    {
        "id": "JD_DEVOPS",
        "text": """DevOps / Site Reliability Engineer

6+ years of experience operating production infrastructure.

Requirements:
- Linux
- Docker
- Kubernetes
- Terraform
- CI/CD
- AWS

Preferred qualifications:
- Jenkins
- Prometheus
- Ansible

Bachelor's degree in Computer Science or related field.
""",
        "truth": {
            "required_skills": ["Linux", "Docker", "Kubernetes", "Terraform",
                                "CI/CD", "AWS"],
            "min_years": 6.0,
            "degree": "bachelor",
            "relevance": {
                "RES_DEVOPS": 2, "RES_BACKEND_STRONG": 1, "RES_FULLSTACK": 1,
                "RES_BACKEND_MID": 0, "RES_DATA": 0, "RES_FRONTEND": 0,
                "RES_JUNIOR": 0, "RES_MANAGER": 0,
            },
        },
    },
]
