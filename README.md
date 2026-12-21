# Multi-Agent Clinical Triage Orchestrator

Educational demo with simulated patient data. It is not medical advice and must not be used for real diagnosis.

This is a CrewAI demo with four sequential agents. It takes patient details in the terminal, runs the agents, saves the visit to a local SQLite database, and writes a PDF report.

## Overview

The script asks for a patient name, age, and symptoms. It shows earlier visits for returning patients. Then a CrewAI crew runs four agents in order with a Groq gpt-oss-20b model. The results are saved to a local SQLite file and shown in a PDF report.

![New patient run](docs/run-new-patient.png)

![Final report in the terminal](docs/final-report.png)

![Generated PDF report](docs/report-pdf.png)

*All screenshots use made-up patient data.*

## Architecture

The crew uses `Process.sequential` with four agents:

*   `Symptom Analyzer`: Looks at the symptoms and history, and gives a possible disease and severity.
*   `Doctor Recommender`: Suggests a doctor or specialization. This result is saved to the database and shown in the report. If the result is empty, the script uses `General Physician`.
*   `Medical Advisor`: Gives precautions and home care tips.
*   `Report Generator`: Builds the final report text.

Other parts:

*   **Patient history:** SQLite3 stores visits and fetches the last five visits for a returning patient. The script adds them to the symptom analysis prompt.
*   **PDF report:** FPDF writes the final report to `Patient_Report.pdf`. Non-Latin-1 characters are replaced or escaped so the script does not crash.
*   **Terminal output:** Rich shows tables and panels in the terminal.
*   **Appointment token:** The script builds the token from a SHA-256 digest of the patient name, so the same name always gets the same token.

## Tech Stack

*   **Multi-Agent Framework:** CrewAI
*   **LLM Provider:** LangChain-Groq API
*   **Model:** gpt-oss-20b (Groq)
*   **Database:** SQLite3 (local file `hospital.db`)
*   **PDF:** FPDF
*   **Terminal UI:** Rich
*   **Language:** Python 3.x

## Quick Start

1.  Install dependencies:

    ```bash
    pip install -r requirements.txt
    ```

2.  Copy `.env.example` to `.env` and add your Groq API key:

    ```bash
    cp .env.example .env
    ```

    Then edit `.env` and set `GROQ_API_KEY` to your key.

3.  Run the script:

    ```bash
    python healthcare_triage.py
    ```

## Limitations

*   The model is a small 20B model (gpt-oss-20b). Its output can be wrong or generic.
*   There is no clinical validation.
*   All patient data is simulated. Do not enter real patient data.
*   The database is a local SQLite file (`hospital.db`).
*   Input is in English only.
*   Groq's free tier has a per-minute token limit, so long inputs can return HTTP 429; wait a minute and retry.
*   PDF output uses a Latin-1 font, so some non-Latin symbols appear as ?.
*   Language-model output can still contain invented details even with constrained prompts; this project is a demo and is not suitable for real clinical use.
*   A single run uses most of Groq's free-tier per-minute token allowance, so the program waits and retries automatically.
