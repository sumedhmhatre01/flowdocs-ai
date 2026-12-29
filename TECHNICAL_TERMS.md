# FlowDocs AI — Technical Terms and Concepts

A project-specific glossary for developers, SAP integration professionals and technical reviewers. Each entry explains the concept and how it relates to FlowDocs AI. The glossary covers the documented application design, source files reviewed during development and the declared dependencies; it is not an exhaustive audit of every source-code symbol.

## Contents

- [SAP Cloud Integration and integration artifacts](#1-sap-cloud-integration-and-integration-artifacts)
- [Python and backend engineering](#2-python-and-backend-engineering)
- [Web architecture and HTTP](#3-web-architecture-and-http)
- [Frontend and user experience](#4-frontend-and-user-experience)
- [Archive processing and validation](#5-archive-processing-and-validation)
- [XML parsing and graph analysis](#6-xml-parsing-and-graph-analysis)
- [Generative AI and structured documentation](#7-generative-ai-and-structured-documentation)
- [Application security and privacy](#8-application-security-and-privacy)
- [Temporary storage and concurrency](#9-temporary-storage-and-concurrency)
- [Document generation](#10-document-generation)
- [Configuration, deployment and DevOps](#11-configuration-deployment-and-devops)
- [Testing, reliability and observability](#12-testing-reliability-and-observability)
- [Dependency reference](#13-dependency-reference)

## 1. SAP Cloud Integration and integration artifacts

| Term | Meaning and use in FlowDocs AI |
| --- | --- |
| SAP BTP | SAP Business Technology Platform provides services for application development, integration and other enterprise capabilities. It is the broader platform context for SAP Integration Suite. |
| SAP Integration Suite | SAP's integration platform offering. Cloud Integration is one of its capabilities; FlowDocs AI independently analyzes exports from it. |
| SAP Cloud Integration (SAP CPI) | Cloud-based integration capability for connecting systems, exchanging messages and orchestrating processing. SAP CPI is a commonly used historical name. |
| Enterprise integration | Connecting applications and data across systems to support business processes. FlowDocs AI documents exported integration designs. |
| Integration flow (iFlow) | A modeled integration artifact describing connectivity, message processing and routing. It is the main unit of analysis. |
| Integration package | A collection of related integration artifacts. The application discovers supported iFlows within a package export. |
| Direct iFlow export | A ZIP export containing an individual integration flow and its supporting artifact files. |
| Nested export | An archive containing additional ZIP artifacts; the application processes supported nested structures under extraction budgets. |
| Hybrid export | Supported export classification containing a combination of integration artifact structures. |
| Artifact | A file or collection of files representing integration design or supporting configuration, such as an iFlow definition or resource. |
| Participant | A modeled system or integration role represented in an integration flow. |
| Sender / receiver | Modeled sources and targets of messages. Their presence in an export does not verify connectivity. |
| Adapter | A configured interface between an integration flow and another system or protocol. The analyzer extracts available adapter information rather than executing it. |
| Integration process | The main modeled sequence of message processing steps. |
| Local integration process | A reusable or separated subprocess within an iFlow, potentially invoked by another process. |
| Process call | A step that invokes a local integration process. Its design relationship can be inspected when present. |
| Start / end event | BPMN elements marking entry and termination points of a modeled process. |
| Message flow | A modeled communication relationship between participants or integration elements. |
| Sequence flow | A modeled ordering relationship between process steps. |
| Router / gateway | A branching decision element that determines possible processing routes. Static analysis does not determine which branch an actual message took. |
| Default route | The modeled fallback path when other configured conditions do not match, if present. |
| Content Modifier | SAP CPI component used to configure message headers, properties or body. It is an example of a processing component the analyzer may encounter. |
| Message mapping | Transformation of one data structure into another. FlowDocs AI documents available structural evidence of mapping resources. |
| Script step | A modeled step referring to custom code, such as Groovy. Script files may be identified as resources; raw source is excluded from sanitized AI input. |
| Converter | A component that transforms message representations, such as JSON and XML. |
| Exception subprocess | A modeled path for handling failures. Documentation reflects available design evidence, not verified runtime recovery. |
| Message header | Metadata accompanying a message, distinct from its payload. Configured header names or handling may be available in an export. |
| Exchange property | Internal message-processing state used by integration steps. Values can be sensitive. |
| Payload | The business data carried by an integration message. FlowDocs AI analyzes exported design artifacts, not live message payloads. |
| Externalized parameter | Configuration separated from the integration design for environment-specific values. Restricted values must not be exposed to AI. |
| Supporting resource | Associated scripts, mappings, schemas, properties or other files included in an artifact. |
| Connectivity configuration | Design information about adapters and endpoints; access credentials and runtime availability are not established by static analysis. |
| Static analysis | Inspection without executing the integration. This is the application's approach to discovering structures and possible processing relationships. |

## 2. Python and backend engineering

| Term | Meaning and use in FlowDocs AI |
| --- | --- |
| Python 3.12 | Programming language/runtime used for the backend, archive handling, analysis, AI calls and document generation. |
| Flask | Lightweight Python web framework responsible for routing, configuration, sessions, templates and HTTP responses. |
| Werkzeug | WSGI and HTTP utilities underlying Flask; supplies request/response behavior and HTTP exceptions. |
| Application factory | A function such as `create_app()` that constructs and configures the Flask application. |
| Blueprint | A Flask mechanism for grouping related routes, such as upload and documentation endpoints. |
| Route / view function | Maps an HTTP path and method to a Python handler. |
| Service layer | Classes that encapsulate operations such as workspace management, uploads, parsing, analysis storage and Gemini integration. |
| Separation of concerns | Dividing responsibilities among routes, services, security utilities, schemas and presentation files. |
| Dependency injection | Supplying a service with required collaborators or configuration, e.g. the upload service receives the workspace service. |
| Application extensions | Flask's `app.extensions` registry holds initialized services and extensions for access by route handlers. |
| Application context | Flask's execution context for application-specific objects such as `current_app`. |
| Request context | Scope providing request-specific objects such as `request` and `session`. |
| Object-oriented programming | Organizing services and models using classes, objects, methods and encapsulated state. |
| Constructor | `__init__`, which initializes an instance's state, such as expiry settings and workspace registries. |
| Type hints | Python annotations describing expected input and output types and improving maintainability. |
| Dataclass | Standard-library model generator used for structured workspace records. |
| Immutable model | A frozen dataclass prevents reassignment of its fields after construction, supporting predictable workspace records. |
| Slots | Fixed attribute storage used in the workspace dataclass to reduce ordinary instance overhead. |
| Pydantic | Python validation library for structured data models and schema-constrained responses. |
| Schema validation | Checks whether data follows expected fields, types and constraints before use. |
| Exception handling | `try/except/finally` and custom exceptions convert failures into controlled behavior without exposing internal details. |
| Context manager | A `with` block that ensures acquisition and release of resources, used for protected workspace operations. |
| Decorator | A callable that modifies function behavior; Flask route decorators, error handlers and rate-limit decorators are examples. |
| Python standard library | Built-in modules including `pathlib`, `os`, `stat`, `tempfile`, `shutil`, `threading`, `datetime`, `secrets`, `logging` and `contextlib`. |
| Virtual environment | An isolated Python dependency environment, typically `.venv`, used in local development and deployment. |
| pip | Python package installer that installs requirements. |

## 3. Web architecture and HTTP

| Term | Meaning and use in FlowDocs AI |
| --- | --- |
| Client-server architecture | Browser frontend sends requests to a server; the Flask backend performs analysis and returns results. |
| HTTP / HTTPS | Web request-response protocol; HTTPS adds TLS protection in transit. Production access uses HTTPS. |
| REST-style API | Resource-oriented HTTP endpoints that return structured responses. The app uses JSON APIs for upload, status and related operations. |
| GET | Retrieves information, e.g. upload status. |
| POST | Submits an operation or data, e.g. multipart ZIP upload or AI generation. |
| DELETE | Requests removal, e.g. deleting the current session's temporary upload. |
| Multipart form data | HTTP encoding for file uploads together with form fields. |
| FormData | Browser API used by upload JavaScript to construct the multipart request. |
| MIME type | Content-type metadata used to distinguish multipart requests, JSON responses and downloadable documents; not a substitute for inspecting uploaded bytes. |
| JSON | Structured interchange format used for browser responses, analysis storage and AI documentation. |
| Serialization | Conversion of objects into transferable or stored representations such as JSON. |
| Deserialization | Parsing a serialized representation back into data structures. |
| HTTP status code | Indicates request outcome; examples include 200 success, 201 created, 400 bad request, 409 conflict, 413 too large, 422 unprocessable content, 429 rate limit and 500 server error. |
| Standardized error response | Consistent JSON structure with an error code and user-facing message. |
| HTTP header | Request/response metadata; examples include Content-Type, Accept, X-CSRFToken and Cache-Control. |
| Session | User-specific state linking the browser to an active workspace; not inherently an authenticated user account. |
| Cookie | Browser-stored state sent with matching requests. Flask's default session cookie is signed, not encrypted. |
| Same-origin | Same scheme, host and port. The frontend restricts its API requests to the application's origin. |
| Reverse proxy | Server-side intermediary that forwards requests to the application, as in managed hosting. |
| Request timeout | Time budget that prevents indefinite waiting for an operation; browser and provider timeouts are separate. |
| WSGI | Python Web Server Gateway Interface, the protocol connecting Flask to Gunicorn. |

## 4. Frontend and user experience

| Term | Meaning and use in FlowDocs AI |
| --- | --- |
| HTML5 | Defines the page and component structure, forms, dialogs and content. |
| CSS3 | Styles the interface, layout, responsiveness, typography and transitions. |
| JavaScript | Provides client-side state management, requests, validation, dashboard interactions and download workflows. |
| Jinja2 | Flask's template engine, used to render dynamic HTML and shared page components. |
| Template inheritance | Reusing a common layout through template blocks, includes and child templates. |
| DOM | Document Object Model representing elements accessed and updated by JavaScript. |
| Event listener | Callback for UI interactions such as file selection, form submission and dialog actions. |
| Fetch API | Browser API for asynchronous HTTP requests to the backend. |
| Async/await | JavaScript syntax for asynchronous operations without blocking ordinary interface interactions. |
| AbortController | Browser API used to cancel pending requests, including on timeout. |
| Responsive design | Layout adapts to different screen sizes. |
| Drag and drop | Alternate input mechanism for selecting ZIP files. |
| Client-side validation | Early checks such as file size and extension to improve usability; server validation remains authoritative. |
| UI state management | Tracks idle, selected, processing, success and error states in the upload controller. |
| Progress indicator | Communicates that upload or processing is underway; it is not proof of completion. |
| Modal dialog | Focused confirmation window, for example when deleting an active upload. |
| Toast notification | Brief status or success notification. |
| Accessibility / ARIA | Semantic elements, announcements, keyboard handling and reduced-motion preferences improve usability. |
| Lucide Icons | Consistent iconography used in the interface. |
| GSAP | JavaScript animation library used for visual transitions. |
| ScrollTrigger | GSAP plugin for scroll-linked animation behavior. |
| Dashboard | Interactive interface for viewing integration statistics and details for individual iFlows. |
| Documentation preview | On-screen presentation of generated generalized and technical documentation before exporting. |

## 5. Archive processing and validation

| Term | Meaning and use in FlowDocs AI |
| --- | --- |
| ZIP archive | Compressed container used for exported SAP integration artifacts. |
| File extension | Filename suffix, e.g. .zip; validated alongside other file checks. |
| File signature / magic bytes | Leading bytes indicating file format; inspected to avoid accepting an extension alone as evidence. |
| Archive entry | File or directory record in a ZIP archive. Entry counts are restricted. |
| Archive extraction | Reading and writing archive contents into an isolated workspace. |
| Nested ZIP extraction | Processing ZIP files contained in an outer archive. |
| Cumulative extraction budget | Aggregate limit across nested extraction operations, intended to prevent excessive expansion. |
| Compression ratio | Relationship between expanded and compressed data sizes, used in archive safety checks. |
| ZIP bomb | Archive designed to expand disproportionately and exhaust storage or memory. |
| Path traversal / Zip Slip | Archive paths attempting to escape the intended extraction directory. Destination restrictions and validation help prevent this. |
| Filename validation | Checks that uploaded file names conform to permitted patterns and do not introduce unsafe paths. |
| Artifact validation | Checks whether extracted content resembles supported SAP CPI exports and contains the required integration structures. |
| Resource limits | Bounds on upload size, extracted size, number of entries and single-file size. Exact settings are configurable. |
| Fail-closed validation | Rejecting invalid or unsafe inputs rather than continuing without required checks. |

## 6. XML parsing and graph analysis

| Term | Meaning and use in FlowDocs AI |
| --- | --- |
| XML | Extensible Markup Language used in integration artifact definitions and configuration files. |
| BPMN | Business Process Model and Notation; a structured representation of process elements and relationships found in iFlow designs. |
| XML parser | Converts XML into a traversable document structure. |
| XML element / attribute | A node and its properties in an XML document; provide structural integration evidence. |
| XML namespace | Identifier distinguishing element names belonging to different vocabularies. Important when interpreting structured integration exports. |
| XML well-formedness | Correct XML syntax, distinct from domain-specific or schema validity. |
| defusedxml | Security-oriented XML parsing library designed to mitigate unsafe XML constructs. |
| lxml | XML processing library used for detailed document traversal and analysis. |
| XML entity expansion | Potential resource exhaustion from nested entity definitions; limits and safe parsers help mitigate it. |
| XXE | XML External Entity vulnerability in which unsafe XML parsing may access external resources. |
| Graph | Mathematical representation of nodes and edges used to describe integration structure. |
| Node | A participant, process component or other modeled entity. |
| Edge | A relationship between entities, such as a message or sequence flow. |
| Directed graph | Graph with directional relationships, reflecting possible integration processing order. |
| Execution graph | Static representation of possible modeled execution relationships, not actual runtime traces. |
| Branching / adjacency | Relationships showing how one component can lead to multiple subsequent steps. |
| Identifier | An artifact-specific value used to associate nodes, resources or evidence. |
| Metadata | Descriptive data about an artifact, such as component type, resource name or relationships. |
| Aggregation | Combining per-flow results into package-level statistics. |
| Analysis warnings | Signals that available artifact information is missing, ambiguous or limited. |

## 7. Generative AI and structured documentation

| Term | Meaning and use in FlowDocs AI |
| --- | --- |
| Artificial intelligence (AI) | Software techniques for performing tasks associated with reasoning or language generation. |
| Generative AI | Models that produce content from input; FlowDocs AI uses it to assist documentation writing. |
| Large language model (LLM) | Language model that produces text or structured responses based on supplied instructions and context. |
| Google Gemini | External AI service used for documentation generation with user consent. |
| Google Gen AI SDK | Python package `google-genai` used to communicate with the provider. |
| API key | Credential authenticating the application to Gemini; stored outside source control. |
| Prompt | Instructions and context provided to the AI model. |
| Prompt engineering | Designing prompts to encourage structured, evidence-aware, accurate output and explicit limitations. |
| Grounding / evidence-based generation | Connecting generated claims to supplied integration analysis rather than relying on unsupported assumptions. It does not guarantee truth. |
| Sanitized AI input | Selected analysis information prepared for the external model, excluding restricted data as designed. |
| Explicit user consent | Affirmative permission before sending integration analysis to the external AI provider. |
| Token | Model-specific unit of input or output text; limits bound generation volume and resource use. |
| Input/output token budget | Configured constraints on the information sent and the response length. |
| Structured output | AI response expected to conform to a defined JSON structure. |
| Documentation schema | Versioned format defining sections, content and validation requirements; the documented schema version is 1.1. |
| Evidence identifier | Reference to supplied analysis evidence used to check whether output cites recognized information. |
| Observed | Classification for information directly supported by the export. |
| Inferred | Plausible interpretation that is not directly established by artifact evidence. |
| Unavailable | Information that cannot be established from the supplied artifact. |
| Hallucination | AI-generated information that is incorrect or unsupported. Evidence checks and human review help manage this risk. |
| Prompt injection | Untrusted content attempting to override AI instructions; a relevant risk when processing external artifacts. Sanitization alone is not a guarantee of prevention. |
| AI rate limit | Restriction on generation requests to manage service usage and quota. |
| Retry | Bounded re-attempt of a failed provider request where appropriate. |
| Generalized documentation | Eleven-section explanation designed for functional and non-technical readers. |
| Technical documentation | Eleven-section reference focused on architecture, adapters, processing, configuration and limitations. |
| Output reuse | Previously generated documentation can be previewed or exported from temporary storage without a new Gemini generation call. |
| Human review | Verifying AI-generated explanations against source evidence before sharing or using them. |

## 8. Application security and privacy

| Term | Meaning and use in FlowDocs AI |
| --- | --- |
| Defense in depth | Multiple complementary protections covering requests, archives, XML, storage and AI inputs. |
| Input validation | Server-side verification of syntax, format, structure and limits of untrusted input. |
| Sanitization | Removing or transforming unsafe or restricted content; differs from validation and does not guarantee anonymization. |
| Data minimization | Limiting external processing to information necessary for the task. |
| CSRF | Cross-Site Request Forgery, where a malicious site attempts to cause an unwanted request using a victim's session. |
| Flask-WTF / CSRFProtect | Extension validating CSRF tokens for protected requests. |
| CSRF token | Session-associated value submitted with state-changing requests, e.g. through X-CSRFToken. |
| HTTPS referrer validation | Additional Flask-WTF check that HTTPS state-changing requests have an appropriate same-origin referrer. |
| Referrer-Policy | Controls browser referrer disclosure. The deployed fix changes it to same-origin so the CSRF check can work. |
| HttpOnly | Cookie attribute limiting access from client-side scripts. |
| Secure cookie | Cookie attribute requiring secure transport for browser transmission. |
| SameSite=Lax | Cookie policy restricting certain cross-site cookie transmissions. |
| Secret key | Cryptographic secret used for Flask session signing and workspace metadata protection; current configuration requires 64 hexadecimal characters. |
| HMAC | Keyed message authentication code used to verify authenticity and integrity of workspace metadata. It does not encrypt the content. |
| Integrity | Detection of unauthorized changes to data or metadata. |
| Authentication vs. authorization | Authentication verifies identity; authorization determines permitted access. Session isolation does not imply a full login system. |
| Least privilege | Restricting permissions to the minimum required, e.g. owner-only POSIX workspace directories. |
| Rate limiting | Restricting request frequency to discourage abuse and limit resource use. |
| Flask-Limiter | Flask rate-limiting extension; current configuration uses memory-backed state. |
| Content Security Policy (CSP) | Browser policy restricting permitted resource sources and certain execution behavior. |
| X-Content-Type-Options | nosniff header instructs browsers not to guess certain resource types. |
| X-Frame-Options | DENY header helps prevent framing and clickjacking. |
| Permissions-Policy | Restricts browser features such as camera, microphone, geolocation and payment. |
| HSTS | HTTP Strict Transport Security instructs supporting browsers to use HTTPS for the host. |
| Cache-Control: no-store | Instructs caches not to store sensitive responses. |
| XSS | Cross-Site Scripting, where unsafe markup or scripts execute in a user's browser; template escaping, sanitization and CSP help mitigate it. |
| nh3 | HTML sanitization dependency for filtering untrusted markup. |
| Secret management | Keeping credentials in environment configuration, controlling access and rotating exposed values. |
| Confidential integration artifacts | Exports may contain proprietary structure, endpoint or configuration information even when credentials are removed. |
| Privacy-conscious processing | Temporary storage, consent and minimization practices; not a claim of legal compliance or complete anonymity. |

## 9. Temporary storage and concurrency

| Term | Meaning and use in FlowDocs AI |
| --- | --- |
| Temporary filesystem storage | Local files hold uploaded, extracted, analyzed and generated content for limited periods. |
| Workspace | Dedicated directory and metadata associated with an upload/session. |
| Workspace ID | Random identifier created using cryptographically suitable randomness to reference the workspace. |
| Session isolation | Associating a workspace with the relevant browser session and restricting operations to the associated workspace. |
| Temporary directory | Operating-system-backed directory used for short-lived artifacts. |
| JSON storage | Persisting structured analysis or documentation as files instead of a permanent application database. |
| POSIX permissions | Unix-style permission bits. The workspace root validator requires owner-only mode 0700. |
| umask | Process setting restricting permissions of newly created filesystem objects. It does not change existing ones. |
| Set-group-ID (setgid) directory bit | A special Linux permission bit that can be inherited from a parent directory. Mode 2700 was observed during Render startup and normalized to 0700. |
| Ownership validation | Verifies that a workspace directory is owned by the expected effective user on POSIX. |
| Symbolic link | Filesystem reference to another path; workspace validation rejects unsafe links. |
| Windows junction / reparse point | Windows filesystem redirection mechanisms considered by unsafe-path checks. |
| Canonical path / path resolution | Resolving a path to its actual location to check expected boundaries. |
| File descriptor | Operating-system handle used for filesystem operations; descriptor-based permission correction helps avoid following substituted paths. |
| Filesystem locking | Cross-process coordination through workspace lock files, using fcntl on POSIX and msvcrt on Windows. |
| Thread | Execution context within a running process. Gunicorn's current gthread setup uses two threads. |
| Process | Running program instance with its own memory. The current one-worker configuration enables process-local coordination. |
| RLock | Reentrant lock allowing the owning thread to acquire the lock repeatedly; protects workspace registry operations. |
| Critical section | Code that accesses shared state under synchronization. |
| Race condition | Outcome dependent on timing of concurrent operations. Locks and validation help mitigate it. |
| Active operation protection | Tracks ongoing workspace operations so ordinary cleanup does not remove an in-use workspace. |
| Expiry / TTL | Time-to-live after which a workspace becomes eligible for cleanup. |
| Background cleanup | Periodic service that checks expired workspaces and performs eligible cleanup. |
| Orphaned workspace | Directory left behind by a prior process; recovery checks metadata, expiry, locks and structure before deletion. |
| Graceful shutdown | Stops accepting new workspace operations, stops background cleanup and attempts to remove eligible idle workspaces. |
| Ephemeral filesystem | Hosting storage that can disappear on restart, redeployment or sleep; temporary data is not durable. |

## 10. Document generation

| Term | Meaning and use in FlowDocs AI |
| --- | --- |
| PDF | Portable Document Format for a fixed-layout, shareable document. |
| ReportLab | Python library used to construct PDF output. |
| DOCX | Office Open XML word-processing format suitable for editing. |
| python-docx | Python library used to create Word documents. |
| Markdown | Lightweight content markup supported by the declared Markdown dependency. |
| HTML sanitization | Filtering disallowed markup before rendering generated content. |
| Pillow | Python image library declared as a dependency; supports image-related document and rendering operations where used. |
| Document layout | Placement of headings, body content, tables and visual elements on pages. |
| Pagination | Splitting content into pages, with automatic page numbering. |
| A4 | Standard paper size used for generated documents. |
| Typography | Font, weight, line spacing and hierarchy for readable output. |
| Document metadata | Descriptive information about an output, including timestamps or title when configured. |
| IST / UTC | Indian Standard Time (UTC+05:30) is used for document timestamps; UTC is used for internal timezone-aware workspace expiry. |
| Combined export | Includes both generalized and technical sections in the same PDF or DOCX, with multiple iFlows when supported. |
| Content-Disposition | HTTP response metadata commonly used to instruct a browser to download a document with a filename. |

## 11. Configuration, deployment and DevOps

| Term | Meaning and use in FlowDocs AI |
| --- | --- |
| Environment variable | External setting read from the runtime environment, e.g. APP_ENV, GEMINI_API_KEY and SECRET_KEY. |
| python-dotenv | Library loading local environment configuration from a .env file. |
| .env.example | Safe template listing configuration keys without real secrets. |
| Configuration class | Groups settings by environment; development, testing and production have distinct defaults. |
| Configuration validation | Startup checks for valid configuration types, allowed values and required credentials when AI is enabled. |
| requirements.txt | Dependency requirements used by pip. |
| Version constraints | Permitted package version ranges; help limit incompatible upgrades but do not pin every transitive dependency. |
| Git | Distributed version control system used to track changes. |
| GitHub | Remote repository hosting used to publish and deploy the source code. |
| Repository | Versioned project source and documentation. |
| Commit | Recorded snapshot of staged changes. |
| Branch | Named line of development; main is used for deployment in this project. |
| .gitignore | Rules preventing untracked local files such as secrets and virtual environments from being staged inadvertently. |
| Git Bash | Windows shell environment for Git and terminal commands. |
| Gunicorn | Production WSGI server for Flask. |
| gthread | Gunicorn worker type handling requests through threads. |
| Worker lifecycle hook | Function triggered during worker startup or shutdown, used to initialize and stop workspace services. |
| Render | Hosting platform used to deploy the Flask web service from GitHub. |
| render.yaml | Infrastructure configuration file prepared for Render deployment. |
| .python-version | File specifying the required Python runtime version for compatible tooling and hosting. |
| Build command | Installs application dependencies before serving. |
| Start command | Runs Gunicorn and binds to the assigned port. |
| Port binding | Listening on the configured network address and port; Render requires a public-facing service to bind to 0.0.0.0. |
| Health check | Hosting-platform probe that determines whether the service responds successfully. |
| Automatic deployment | Hosting rebuilds and deploys updates from the configured repository branch when enabled. |
| Cold start | Startup latency after a sleeping free instance receives traffic. |
| TLS certificate | Enables encrypted HTTPS transport and server identity validation through the hosting environment. |
| Process-local state | Memory accessible only in one process. Multiple workers or instances do not automatically share workspace registries or rate-limit counters. |
| VS Code | Editor used for project development, debugging and source management. |

## 12. Testing, reliability and observability

| Term | Meaning and use in FlowDocs AI |
| --- | --- |
| Unit test | Tests an isolated function or class with controlled inputs. |
| Integration test | Checks collaboration among components, such as routes and services. |
| Regression test | Protects previously working behavior after a code change. |
| Smoke test | Small end-to-end verification of critical features after deployment. |
| Boundary test | Checks limits and edge cases such as maximum upload size or elapsed expiry. |
| Negative test | Verifies rejected invalid cases, e.g. unsafe archives or missing CSRF tokens. |
| Concurrency test | Exercises overlapping operations to identify unsafe shared-state behavior. |
| Manual testing | User checks of dashboard, AI generation, exports and deployment behavior. |
| Test fixture | Controlled input or state used for repeatable tests. Use synthetic artifacts rather than confidential exports. |
| Logging | Structured operational messages used to diagnose uploads, parsing, AI processing and cleanup without logging secrets. |
| Log level | Severity threshold such as DEBUG, INFO, WARNING or ERROR. |
| Access log | HTTP request summary including path, method and response status. |
| Traceback | Python error stack showing where an exception originated. |
| Root-cause analysis | Diagnosing the underlying problem rather than only suppressing an error (e.g. Linux directory permission or HTTPS referrer conflict). |
| Monitoring / observability | Reviewing service behavior through logs, status indicators and health checks. A dedicated metrics or tracing platform is not asserted. |
| Error recovery | Controlled failure handling, bounded attempts, cleanup and user-facing retry guidance. |
| Reliability | Consistent behavior under expected conditions; depends on testing and operational limits. |

## 13. Dependency reference

The following are declared direct Python dependencies in the supplied requirements file. Version ranges refer to the supplied revision, not independently verified current releases.

| Package | Project role |
| --- | --- |
| Flask | Web framework |
| python-dotenv | Local environment configuration |
| google-genai | Google Gemini API client |
| pydantic | Structured data validation |
| defusedxml | XML parsing safeguards |
| lxml | XML processing |
| reportlab | PDF generation |
| python-docx | Word document generation |
| Pillow | Image processing support |
| Markdown | Markdown conversion |
| nh3 | HTML sanitization |
| Flask-WTF | CSRF protection |
| Flask-Limiter | Request rate limiting |
| gunicorn | Production WSGI server |

Werkzeug and Jinja2 are used through the Flask ecosystem. HTML5, CSS3, JavaScript, Lucide Icons, GSAP and ScrollTrigger are frontend technologies, not direct Python requirements.

## How the concepts connect

```mermaid
flowchart TD
    A[Browser and Flask routes] --> B[ZIP validation and secure extraction]
    B --> C[XML and BPMN parsing]
    C --> D[Integration graph and dashboard]
    D --> E{User consents to AI processing}
    E -->|No| D
    E -->|Yes| F[Sanitize analysis and prepare prompt]
    F --> G[Google Gemini API]
    G --> H[Validate structured JSON and evidence]
    H --> I[Preview and temporary JSON storage]
    I --> J[ReportLab PDF]
    I --> K[python-docx Word export]
    W[Isolated workspace and lifecycle protection] -.-> B
    W -.-> I
```

## Scope reminders

- FlowDocs AI does not execute iFlows, call live SAP tenants or verify runtime adapter connectivity.
- SAP CPI component examples describe concepts the analyzer may encounter; they are not claims that every export includes those elements.
- Concepts such as prompt injection, XXE and XSS are security risks relevant to the implemented processing pipeline; their inclusion is not evidence of a discovered vulnerability or complete mitigation.
- Review current source before asserting exact behavior of an individual component or dependency.
- AI output, even when schema-valid, requires human review.

See [README](README.md) for project setup and [Security Policy](SECURITY.md) for safe usage and reporting guidance.
