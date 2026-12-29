# FlowDocs AI

**Application 1.0.0 · Documentation schema 1.1 · Python 3.12 · Flask**

FlowDocs AI turns exported SAP Cloud Integration (SAP CPI) integration flows into documentation for business and technical readers. Upload an individual integration flow (iFlow) or an integration package, inspect its structure, and choose whether to use Google Gemini to generate documentation.

The dashboard supports inspection before AI processing. A single generation request produces both a plain-language explanation and a technical reference. You can preview them together and export the stored result as a combined PDF or editable Word document.

> **Status:** Tested locally on Windows with Python 3.12.1. Production configuration is prepared, but deployment and live behavior have not been verified.

## How it works

```mermaid
flowchart TD
    A["iFlow or package ZIP"] --> B["Validate archive and extract into isolated workspace"]
    B --> C["Validate XML and analyze integration structure"]
    C --> D["Review results in dashboard"]
    D --> E{"Consent to external AI processing?"}
    E -->|No| F["Continue local inspection"]
    E -->|Yes| G["Prepare sanitized integration data"]
    G --> H["Google Gemini"]
    H --> I["Validate structured JSON and evidence identifiers"]
    I --> J["Store documentation in temporary workspace"]
    J --> K["Preview both documentation views"]
    J --> L["Download combined PDF or DOCX"]
```

The analyzer identifies participants, sender and receiver adapters, integration processes, local subprocesses, components, message flows, sequence flows, gateways, supporting resources and externalized parameters. It uses these relationships to analyze execution paths. The dashboard provides statistics and lets you inspect individual iFlows in a package.

**Static analysis does not verify runtime behavior.** An exported route describes a possible path, not proof that a message followed it. The export alone cannot confirm successful delivery or the actual business purpose of an integration.

## Local setup

Use Python 3.12 and a Windows PowerShell terminal in the project root. The commands below use the virtual environment’s interpreter directly, so activation is optional. Reuse an existing environment if one is already configured.

### 1. Install dependencies

```powershell
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
```

### 2. Configure the environment

If you already have a working `.env`, keep it. For a new setup, create a local copy of the template without overwriting an existing file:

```powershell
if (-not (Test-Path .env)) { Copy-Item .env.example .env }
```

Open `.env` locally and supply the required values using the variable names in `.env.example`. Consult `app/config.py` for settings and validation rules. Use a private application secret and valid Gemini API credentials for generation. The model is configurable; the locally tested model is `gemini-3.1-flash-lite`.

Never put real credentials in `.env.example`, screenshots, logs shared for support, or Git commits.

### 3. Start the local application

```powershell
.\.venv\Scripts\python.exe run.py
```

Open [http://127.0.0.1:5000/](http://127.0.0.1:5000/) in a browser. Use this local startup method for development, not as a production server.

## User guide

1. Choose an authorized SAP CPI iFlow ZIP or integration package ZIP. Upload the export without manually unpacking it.
2. Review the analysis statistics. For a package, select an iFlow and inspect its processes, adapters, routes, resources and configuration.
3. Confirm that your organization permits sharing sanitized integration architecture with Google Gemini. If not, stop at local analysis.
4. Give explicit consent and request documentation. Review the generalized and technical preview tabs, paying particular attention to inferences and missing evidence.
5. Download the combined PDF for distribution or DOCX for editing. Save the file in an approved location before the temporary workspace expires.

## Documentation coverage

The generalized explanation is intended for beginners, functional consultants, business analysts and other non-technical readers. The technical reference describes the integration design for developers and reviewers. Each documented iFlow has 11 sections in each view.

| # | Generalized explanation | Technical documentation |
|---:|---|---|
| 1 | Integration Introduction | Integration Overview |
| 2 | Integration Purpose | Integration Architecture |
| 3 | Systems Involved | Connectivity and Adapters |
| 4 | Working Principle | Message Processing |
| 5 | Step-by-Step Workflow | Routing and Decision Logic |
| 6 | Data Handling | Data Transformations |
| 7 | Decision Making | Exception Handling |
| 8 | Data Transformation | Supporting Resources |
| 9 | Error Handling | Integration Configuration |
| 10 | Potential Business Use Cases | Security Considerations |
| 11 | Overall Summary | Limitations and Unknown Information |

### Interpreting the evidence

- **Observed:** Supported directly by the exported artifact.
- **Inferred:** A plausible interpretation, not a verified fact. Potential business use cases belong here.
- **Unavailable:** The available evidence does not establish the answer.

Review generated text against the original design before publishing it. Structured response and evidence checks do not guarantee that every interpretation is correct.

### Export formats

Each export includes both documentation types and supports multiple iFlows. Generalized explanations use blue styling and technical sections use violet. Both formats use A4 pages, automatic pagination, page numbers, FlowDocs AI branding, a dynamic copyright year and Indian Standard Time (IST) timestamps. Developer information is omitted.

Exports reuse stored documentation without another Gemini generation request. The two documentation types are not split into separate PDFs.

## Security and privacy

| Area | Controls |
|---|---|
| Uploads | Filename, signature, size and SAP CPI artifact checks |
| Extraction | Path traversal and ZIP bomb defenses, including a cumulative extraction budget for nested artifacts |
| Parsing | XML security validation before analysis |
| Web application | CSRF protection, rate limiting, session cookie controls and security response headers |
| AI processing | Explicit consent, input sanitization, token limits, AI rate limits, structured response and evidence validation |
| Storage | Isolated session workspaces, protected metadata, concurrency controls and expiration |

Only approved sanitized integration information is sent to Gemini. Raw scripts, credentials, original identifiers and restricted configuration values are excluded from the AI input. **Sanitization does not guarantee anonymity.** Architectural relationships may still reveal sensitive information. Obtain authorization before using external AI processing.

Artifacts, analysis results and generated documentation use temporary local filesystem storage and structured JSON files. There is no permanent application database. Background cleanup, graceful shutdown cleanup and orphaned workspace recovery manage temporary data. Treat downloaded copies as separate files subject to your organization’s retention rules.

## Technology stack

| Layer | Technologies |
|---|---|
| Backend | Python, Flask, Werkzeug, Pydantic |
| XML processing | defusedxml, lxml |
| Interface | HTML5, CSS3, JavaScript, Jinja2, Lucide Icons, GSAP, ScrollTrigger |
| AI generation | Google Gemini API |
| Document generation | ReportLab (PDF), python-docx (Word) |
| Request protection | Flask-WTF, Flask-Limiter |
| Production configuration | Gunicorn, Render |

## Repository guide

| Path | Purpose |
|---|---|
| `run.py` | Local application entry point |
| `app/config.py` | Application settings |
| `requirements.txt` | Python dependencies |
| `.env.example` | Environment template without secrets |
| `.gitignore` | Git exclusion rules |
| `.python-version` | Python runtime version selection |
| `gunicorn.conf.py` | Server concurrency and workspace lifecycle hooks |
| `render.yaml` | Prepared Render free-instance configuration |

### Production constraint

The current Gunicorn configuration requires **one `gthread` worker with two threads**. Workspace coordination, generation protection and rate limiting rely on process-local state. Multiple workers would not share that state. Review these mechanisms before increasing the worker count.

Production hooks initialize workspaces, recover orphaned workspaces, start background cleanup and handle graceful shutdown. These settings describe the intended configuration, not a verified live deployment.

## Testing status

An earlier automated suite reached **800 passing tests** before the latest AI documentation and export improvements. That result does not establish current automated coverage for those changes.

Local manual checks covered upload and analysis, dashboard navigation, Gemini generation, both documentation views, preview tabs, combined PDF and DOCX exports, and IST timestamps.

For a repeatable smoke check, use approved non-confidential test exports. Compare the dashboard with the known integration structure, review both generated views, and open each downloaded format to check content, pagination and timestamps.

## Troubleshooting

| Symptom | What to check |
|---|---|
| Upload rejected | Confirm the file is an original supported SAP CPI ZIP and meets the configured archive limits. Do not disable validation. |
| Generation unavailable | Check consent, local credentials, model configuration, token limits and rate limits. |
| Documentation no longer available | The temporary workspace may have expired. Upload the authorized export again and regenerate if needed. |
| Information marked unavailable | Check whether the export contains the required evidence. Verify runtime details separately. |

## Private repository policy

Keep this repository private. Before every commit, inspect staged files and their contents. Exclude actual `.env` files, API keys, credentials, virtual environments, confidential SAP CPI exports, extracted artifacts, temporary workspaces and generated documents. Commit only a sanitized environment template. A private repository is not a substitute for secret management.
