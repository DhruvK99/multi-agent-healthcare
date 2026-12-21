# Educational demo with simulated patient data. Not for real diagnosis or medical advice.
import os
import sys
import time
import hashlib
import sqlite3
import unicodedata
from datetime import datetime, timedelta

from crewai import Agent, Task, Crew, Process, LLM
from litellm.exceptions import RateLimitError
from rich.console import Console
from rich.panel import Panel
from rich.table import Table
from rich.rule import Rule
from fpdf import FPDF
from dotenv import load_dotenv

# Load environment variables from the .env file
load_dotenv()

# Securely fetch the API key
GROQ_API_KEY = os.getenv("GROQ_API_KEY")

console = Console()

llm = LLM(
    model="groq/openai/gpt-oss-20b",
    api_key=GROQ_API_KEY,
    temperature=0.3,
    max_tokens=2000
)


def init_db():
    conn = sqlite3.connect("hospital.db")
    cur = conn.cursor()
    cur.execute("""
    CREATE TABLE IF NOT EXISTS patients(
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        name TEXT,
        age INTEGER,
        symptoms TEXT,
        doctor TEXT,
        appointment_date TEXT,
        visit_date TEXT
    )
    """)
    # safe migration for old databases
    try:
        cur.execute("ALTER TABLE patients ADD COLUMN visit_date TEXT")
    except sqlite3.OperationalError:
        pass

    conn.commit()
    conn.close()


def book_appointment(patient_name, doctor_name):
    appointment_date = (
        datetime.now() + timedelta(days=1)
    ).strftime("%d-%m-%Y")

    digest = hashlib.sha256(patient_name.encode("utf-8")).hexdigest()
    token = f"T{int(digest, 16) % 1000}"
    return appointment_date, token


def save_patient(name, age, symptoms, doctor, appointment_date):
    conn = sqlite3.connect("hospital.db")
    cur = conn.cursor()

    cur.execute("""
        INSERT INTO patients (
            name, age, symptoms, doctor, appointment_date, visit_date
        ) VALUES (?, ?, ?, ?, ?, ?)
    """, (
        name,
        age,
        symptoms,
        doctor,
        appointment_date,
        datetime.now().strftime("%d-%m-%Y")
    ))

    conn.commit()
    conn.close()


def get_patient_history(patient_name):
    conn = sqlite3.connect("hospital.db")
    cur = conn.cursor()

    cur.execute("""
        SELECT symptoms, doctor, appointment_date, visit_date
        FROM patients
        WHERE name = ?
        ORDER BY id DESC
        LIMIT 5
    """, (patient_name,))

    rows = cur.fetchall()
    conn.close()
    return rows


def sanitize_for_pdf(text):
    # (a) strip markdown characters and lines made only of - or =
    lines = []
    for line in str(text).splitlines():
        line = line.replace("#", "").replace("*", "").replace("|", "")
        stripped = line.strip()
        if stripped and set(stripped) <= {"-", "="}:
            lines.append("")
        else:
            lines.append(line)
    text = "\n".join(lines)

    # (b) normalize to compatibility form and drop combining marks
    text = unicodedata.normalize("NFKD", text)
    text = "".join(ch for ch in text if not unicodedata.combining(ch))

    # (c) replace special spaces, symbols and subscript digits
    replacements = {
        "\u00a0": " ",   # non-breaking space
        "\u202f": " ",   # narrow no-break space
        "\u2009": " ",   # thin space
        "\u2010": "-",   # hyphen
        "\u2011": "-",   # non-breaking hyphen
        "\u2012": "-",   # figure dash
        "\u2013": "-",   # en dash
        "\u2014": "-",   # em dash
        "\u2015": "-",   # horizontal bar
        "\u2212": "-",   # minus sign
        "\u00ad": "",    # soft hyphen
        "\u2060": "",    # word joiner
        "\u200b": "",    # zero-width space
        "\u2265": ">=",  # greater than or equal to
        "\u2264": "<=",  # less than or equal to
        "\u2022": "*",   # bullet
        "\u2018": "'",   # left single quote
        "\u2019": "'",   # right single quote
        "\u201c": '"',   # left double quote
        "\u201d": '"',   # right double quote
        "\u2026": "...", # ellipsis
    }
    for old, new in replacements.items():
        text = text.replace(old, new)
    for i, digit in enumerate("0123456789"):
        text = text.replace(chr(0x2080 + i), digit)

    # (d) final latin-1 step
    return text.encode("latin-1", errors="replace").decode("latin-1")


def generate_pdf(report_text):
    pdf = FPDF()
    pdf.add_page()
    pdf.set_font("Arial", size=12)
    pdf.multi_cell(0, 10, sanitize_for_pdf(report_text))
    pdf.ln(6)
    pdf.set_font("Arial", size=10)
    pdf.multi_cell(
        0,
        8,
        "AI-generated demo report using simulated data. Not medical advice."
    )
    pdf.output("Patient_Report.pdf")


def prompt_age():
    while True:
        raw_age = console.input("Age : ").strip()
        try:
            age = int(raw_age)
        except ValueError:
            console.print("[red]Please enter a whole number between 0 and 120.[/red]")
            continue
        if 0 <= age <= 120:
            return age
        console.print("[red]Please enter a whole number between 0 and 120.[/red]")


def prompt_symptoms():
    while True:
        symptoms = console.input("Symptoms : ").strip()
        if symptoms:
            return symptoms
        console.print("[red]Please enter your symptoms.[/red]")


def clean_doctor_name(raw_text):
    for line in str(raw_text or "").splitlines():
        cleaned = line.strip().strip("*#-").strip()
        if cleaned:
            return cleaned[:60].strip() or "General Physician"
    return "General Physician"


def run_crew_with_retry(crew, attempts=3, wait_seconds=65):
    for attempt in range(1, attempts + 1):
        try:
            return crew.kickoff()
        except RateLimitError:
            if attempt < attempts:
                console.print(
                    f"[yellow]Groq rate limit reached, waiting "
                    f"{wait_seconds} seconds (attempt {attempt + 1} of "
                    f"{attempts})...[/yellow]"
                )
                time.sleep(wait_seconds)
    console.print(
        "[red]Rate limit still reached. Wait a minute and run again.[/red]"
    )
    sys.exit(1)


def main():
    init_db()

    console.print(
        Panel.fit(
            "[bold cyan]SMART HOSPITAL MANAGEMENT SYSTEM[/bold cyan]",
            border_style="green"
        )
    )

    patient_name = console.input("Patient Name : ")
    age = prompt_age()
    symptoms = prompt_symptoms()

    history = get_patient_history(patient_name)

    if history:
        console.print(
            Panel.fit(
                "[bold green]Returning Patient Detected[/bold green]",
                border_style="green"
            )
        )

        table = Table(title="Previous Visits")
        table.add_column("Visit Date")
        table.add_column("Symptoms")
        table.add_column("Doctor")

        for row in history:
            table.add_row(row[3], row[0], row[1])
        console.print(table)

    else:
        console.print(
            Panel.fit(
                "[yellow]New Patient[/yellow]",
                border_style="yellow"
            )
        )

    info = Table(title="Patient Information")
    info.add_column("Field", style="cyan")
    info.add_column("Value", style="green")

    info.add_row("Name", patient_name)
    info.add_row("Age", str(age))
    info.add_row("Symptoms", symptoms)

    console.print(info)

    history_text = ""
    for row in history:
        history_text += f"""
Visit Date: {row[3]}
Symptoms: {row[0]}
Doctor: {row[1]}
"""

    symptom_agent = Agent(
        role="Symptom Analyzer",
        goal="Analyze symptoms and detect possible disease.",
        backstory="Experienced medical triage expert.",
        llm=llm,
        verbose=True
    )

    doctor_agent = Agent(
        role="Doctor Recommender",
        goal="Suggest correct specialist doctor.",
        backstory="Hospital doctor allocation system.",
        llm=llm,
        verbose=True
    )

    precaution_agent = Agent(
        role="Medical Advisor",
        goal="Suggest precautions and home care tips.",
        backstory="Senior healthcare advisor.",
        llm=llm,
        verbose=True
    )

    report_agent = Agent(
        role="Report Generator",
        goal="Generate final patient report.",
        backstory="Hospital documentation expert.",
        llm=llm,
        verbose=True
    )

    task1 = Task(
        description=f"""
Patient Name: {patient_name}
Age: {age}
Symptoms: {symptoms}

Previous History:
{history_text}

Analyze condition and severity.
Use ONLY the information provided by the patient and the previous agents. Never invent vitals, exam findings, medical history, allergies, medications, lifestyle or family details, or dates. If something is not provided, write 'Not provided'.
""",
        expected_output="Disease prediction and severity.",
        agent=symptom_agent
    )

    task2 = Task(
        description=(
            f"Symptoms: {symptoms}\n"
            "Recommend a specialist doctor. Answer with ONLY the specialization "
            "name, at most five words (for example \"Cardiology\" or "
            "\"General Physician\"). Give no explanation. "
            "Use ONLY the information provided by the patient and the previous "
            "agents. Never invent vitals, exam findings, medical history, "
            "allergies, medications, lifestyle or family details, or dates. If "
            "something is not provided, write 'Not provided'."
        ),
        expected_output="A specialization name of at most five words, with no explanation.",
        agent=doctor_agent
    )

    task3 = Task(
        description=(
            f"Symptoms: {symptoms}\nGive precautions. "
            "Use ONLY the information provided by the patient and the previous "
            "agents. Never invent vitals, exam findings, medical history, "
            "allergies, medications, lifestyle or family details, or dates. If "
            "something is not provided, write 'Not provided'."
        ),
        expected_output="Care instructions.",
        agent=precaution_agent
    )

    task4 = Task(
        description=(
            "Generate the final medical report in plain text only. "
            "Do not use markdown, #, *, |, or tables. "
            "Use at most 250 words. "
            "Use exactly these sections: Summary; Possible Conditions "
            "(at most three, stated as possibilities, not a diagnosis); "
            "Suggested Next Steps (general advice only); Warning Signs; "
            "Disclaimer. "
            "Do not include medication names or doses. "
            "Do not mention agent names or roles. "
            "Use ONLY the information provided by the patient and the previous "
            "agents. Never invent vitals, exam findings, medical history, "
            "allergies, medications, lifestyle or family details, or dates. If "
            "something is not provided, write 'Not provided'."
        ),
        expected_output=(
            "Plain-text report with the required sections, at most 250 words."
        ),
        agent=report_agent
    )

    crew = Crew(
        agents=[symptom_agent, doctor_agent, precaution_agent, report_agent],
        tasks=[task1, task2, task3, task4],
        process=Process.sequential,
        verbose=True
    )

    console.print(Rule("[bold blue]AI Analysis Started[/bold blue]"))

    try:
        result = run_crew_with_retry(crew)
    except Exception as exc:
        console.print(
            f"[red]Crew run failed with {type(exc).__name__}. "
            f"Check the settings and try again.[/red]"
        )
        sys.exit(1)

    doctor_name = "General Physician"
    if len(result.tasks_output) > 1:
        doctor_name = clean_doctor_name(result.tasks_output[1].raw)

    appointment_date, token = book_appointment(patient_name, doctor_name)

    save_patient(
        patient_name,
        age,
        symptoms,
        doctor_name,
        appointment_date
    )

    final_report = f"""
PATIENT REPORT
------------------
Name: {patient_name}
Age: {age}
Symptoms: {symptoms}

Doctor: {doctor_name}
Appointment: {appointment_date}
Token: {token}

AI ANALYSIS:
{result}
"""

    generate_pdf(final_report)

    console.print(
        Panel(
            final_report,
            title="[bold green]FINAL REPORT[/bold green]",
            border_style="green"
        )
    )

    console.print(
        Panel.fit("PDF Generated: Patient_Report.pdf", border_style="green")
    )

    console.print(
        Panel.fit("Saved to SQLite Database", border_style="green")
    )


if __name__ == "__main__":
    main()
