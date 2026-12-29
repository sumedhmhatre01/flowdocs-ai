# Security Policy

## Scope and supported versions

FlowDocs AI analyzes exported SAP Cloud Integration (SAP CPI) ZIP artifacts and optionally generates documentation with Google Gemini. Security reports concerning its application code, upload and extraction process, static analysis, session isolation, AI processing, document export and deployment configuration are welcome.

| Version | Security maintenance |
| --- | --- |
| 1.0.x | Current release series; report issues against the latest available revision |
| Earlier development revisions | Update to the current release before reporting where practical |

This is an independently developed application. No formal security audit, enterprise certification, guaranteed response time or long-term support commitment is implied.

## Reporting a vulnerability

Do not disclose credentials, exploit demonstrations, confidential integration artifacts or other sensitive details in public GitHub issues, pull requests or comments.

1. Visit the [FlowDocs AI repository](https://github.com/sumedhmhatre01/flowdocs-ai).
2. If GitHub private vulnerability reporting is available and enabled, use the repository's **Security** or **Security and quality** section to submit a private report.
3. Otherwise, contact the maintainer through an existing private communication channel. If you do not have one, request a private reporting channel without revealing vulnerability details. Repository access may be restricted.
4. Include the affected version or commit, a concise description, impact, relevant environment, reproduction steps using synthetic data, and any proposed remediation. Remove secrets and identifying integration information from screenshots and logs.
5. Allow the maintainer to investigate and coordinate disclosure before publishing technical details.

The maintainer should acknowledge and triage reports as availability permits, investigate reproducibility and impact, and coordinate an appropriate correction or mitigation. There is no bug bounty or guaranteed resolution deadline.

## Responsible testing

Test only instances and artifacts you are authorized to use. Use an isolated local installation and synthetic or non-confidential SAP CPI exports whenever possible. Do not access other users' workspaces, bypass consent, extract secrets, disrupt the hosted service, exhaust API quotas, or run destructive tests against the public deployment.

## Security controls

The controls below describe the implemented design. They are defense-in-depth measures, not guarantees against every vulnerability.

| Area | Implemented measures |
| --- | --- |
| Upload | Filename and file signature checks, size restrictions, supported ZIP and SAP CPI artifact validation |
| Extraction | Path traversal defenses, archive entry limits, compression ratio checks, cumulative extraction budget for nested artifacts |
| XML processing | XML security validation before parsing; restricted handling of untrusted XML using security-oriented parsing tools |
| Session protection | Flask signed session cookies, HTTPS-only secure cookies in production, HttpOnly and SameSite=Lax |
| Request protection | Flask-WTF CSRF validation, Flask-Limiter rate limiting, configured request and AI usage limits |
| Response headers | Content Security Policy, X-Content-Type-Options, X-Frame-Options, Permissions-Policy, same-origin Referrer-Policy and production HSTS |
| Workspace isolation | Private temporary directories, ownership and path validation, symbolic link and junction checks, protected workspace metadata and filesystem locking |
| AI processing | Explicit user consent, input sanitization, input/output token limits, bounded retries, structured response and evidence validation |
| Output handling | Structured documentation validation, sanitized Markdown/HTML rendering as applicable, temporary storage and downloadable PDF/DOCX outputs |
| Lifecycle | Expiration, periodic cleanup, authenticated orphan recovery and graceful shutdown cleanup |

The production referrer policy is deliberately `same-origin` to permit Flask-WTF's same-origin HTTPS referrer checks without sharing the referrer with external websites.

## Data handling and privacy

- Upload only artifacts you own or have permission to process. Prefer non-confidential demonstration files.
- Integration artifacts are analyzed from exported files; FlowDocs AI does not connect directly to or monitor an SAP tenant.
- AI generation requires explicit consent. Sanitized analysis information is sent to Google Gemini; the intended design excludes raw scripts, credentials, original identifiers and restricted configuration values from AI input.
- Sanitization is not a guarantee of anonymization. Integration structure and meaningful relationships may still reveal sensitive information. Obtain organizational approval before any external AI processing and review the provider's applicable terms and data-handling policies.
- The application uses temporary filesystem storage, not a permanent database. The configured workspace expiry is commonly 30 minutes; active operations, cleanup intervals, errors and restarts can affect actual deletion timing.
- Cleanup is ordinary filesystem deletion, not certified secure erasure. Downloaded PDF/DOCX files, browser copies and external-provider data have separate lifecycles.
- AI outputs may be incomplete or incorrect. Verify them against the original artifact before sharing or using them for operational decisions.

## Secure deployment and maintenance

- Keep the application secret and Gemini API key in local environment variables or the hosting platform's secret configuration. Never commit the real `.env`.
- Use a strong, randomly generated 64-character hexadecimal `SECRET_KEY`, as required by the current configuration. Rotate exposed secrets and revoke compromised provider credentials.
- Keep production debug mode disabled, secure cookies enabled, CSRF checks and rate limiting active.
- Preserve strict workspace ownership and permission validation; never use world-writable permissions as a workaround.
- The current deployment uses one Gunicorn worker with two threads. Workspace registries and rate limits use process-local state; review coordination and shared rate-limiting storage before changing concurrency or deploying multiple instances.
- Review dependencies for security updates and maintain regression tests for upload validation, path handling, XML safety, CSRF, session isolation, sanitization and cleanup.
- Do not expose confidential exports, extracted files, generated documents, secrets or temporary directories in source control or logs.
- A private GitHub repository does not make a Render web service private. Restrict application access as appropriate for its intended audience; do not assume session-based workspace isolation is a replacement for user authentication.
- Render's free instance is suitable for demonstrations and testing; its filesystem is ephemeral and the service may restart or sleep. Review access controls, observability, quotas and retention requirements before sensitive production use.

## Known limitations

Static artifact analysis cannot establish actual runtime message routes, endpoint availability, successful delivery or business purpose. No claim of complete AI accuracy, absolute protection, regulatory compliance or independent penetration testing is made.

## References

- [GitHub: Adding a security policy](https://docs.github.com/en/code-security/how-tos/report-and-fix-vulnerabilities/configure-vulnerability-reporting/add-security-policy)
- [GitHub: Privately reporting a vulnerability](https://docs.github.com/en/code-security/how-tos/report-and-fix-vulnerabilities/report-privately)
- [Project README](README.md)
