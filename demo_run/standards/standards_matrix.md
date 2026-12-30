# Verified Standards & Benchmark Matrix

| ID | Framework | Title | Perspectives | Severity Floor |
|---|---|---|---|---|
| `CWV-CLS` | Core Web Vitals | [Cumulative Layout Shift (<= 0.1 Good)](https://web.dev/articles/vitals) | ux_design, user, qa_sre | `P2` |
| `CWV-INP` | Core Web Vitals | [Interaction to Next Paint (<= 200ms Good)](https://web.dev/articles/vitals) | engineer, qa_sre, user | `P2` |
| `CWV-LCP` | Core Web Vitals | [Largest Contentful Paint (<= 2.5s Good)](https://web.dev/articles/vitals) | engineer, qa_sre, user, ux_design | `P2` |
| `GDPR-ART17` | GDPR / CCPA Privacy | [Right to Erasure, Export & Data Retention](https://gdpr-info.eu/art-17-gdpr/) | security_privacy, product_manager, ops_growth | `P1` |
| `ISO25010-FUNC` | ISO/IEC 25010 | [Functional Suitability: Completeness & Correctness](https://iso25000.com/index.php/en/iso-25000-standards/iso-25010) | engineer, qa_sre, product_manager | `P1` |
| `ISO25010-REL` | ISO/IEC 25010 | [Reliability: Fault Tolerance, Recoverability & Maturity](https://iso25000.com/index.php/en/iso-25000-standards/iso-25010) | engineer, qa_sre | `P1` |
| `NIST-AI-RMF` | NIST AI RMF 1.0 | [Trustworthy AI: Transparency, Calibration & Human Oversight](https://www.nist.gov/itl/ai-risk-management-framework) | product_manager, ux_design, qa_sre, security_privacy | `P1` |
| `NNH-01` | Nielsen 10 Usability Heuristics | [Visibility of System Status](https://www.nngroup.com/articles/ten-usability-heuristics/) | ux_design, user, product_manager | `P2` |
| `NNH-02` | Nielsen 10 Usability Heuristics | [Match Between System and the Real World](https://www.nngroup.com/articles/ten-usability-heuristics/) | ux_design, user, product_manager | `P2` |
| `NNH-03` | Nielsen 10 Usability Heuristics | [User Control and Freedom](https://www.nngroup.com/articles/ten-usability-heuristics/) | ux_design, user, engineer | `P1` |
| `NNH-05` | Nielsen 10 Usability Heuristics | [Error Prevention](https://www.nngroup.com/articles/ten-usability-heuristics/) | ux_design, user, engineer, qa_sre | `P1` |
| `NNH-09` | Nielsen 10 Usability Heuristics | [Help Users Recognize, Diagnose, and Recover from Errors](https://www.nngroup.com/articles/ten-usability-heuristics/) | ux_design, user, ops_growth, engineer | `P1` |
| `NNH-10` | Nielsen 10 Usability Heuristics | [Help and Documentation](https://www.nngroup.com/articles/ten-usability-heuristics/) | ux_design, ops_growth, user, product_manager | `P3` |
| `OWASP-A01` | OWASP Top 10 (2021) | [Broken Access Control (RBAC / IDOR / Multi-Tenancy)](https://owasp.org/Top10/A01_2021-Broken_Access_Control/) | security_privacy, engineer, qa_sre | `P0` |
| `OWASP-A02` | OWASP Top 10 (2021) | [Cryptographic Failures & Secret Hygiene](https://owasp.org/Top10/A02_2021-Cryptographic_Failures/) | security_privacy, engineer | `P0` |
| `OWASP-A03` | OWASP Top 10 (2021) | [Injection (SQLi / XSS / Command / SSRF)](https://owasp.org/Top10/A03_2021-Injection/) | security_privacy, engineer | `P0` |
| `OWASP-A04` | OWASP Top 10 (2021) | [Insecure Design & Abuse / Rate Limiting](https://owasp.org/Top10/A04_2021-Insecure_Design/) | security_privacy, engineer, qa_sre, product_manager | `P1` |
| `OWASP-A07` | OWASP Top 10 (2021) | [Identification and Authentication Failures](https://owasp.org/Top10/A07_2021-Identification_and_Authentication_Failures/) | security_privacy, engineer, user | `P0` |
| `OWASP-A09` | OWASP Top 10 (2021) | [Security Logging and Monitoring Failures](https://owasp.org/Top10/A09_2021-Security_Logging_and_Monitoring_Failures/) | security_privacy, ops_growth, qa_sre, engineer | `P1` |
| `OWASP-LLM01` | OWASP Top 10 for LLM Apps | [Prompt Injection & Indirect Context Manipulation](https://genai.owasp.org/llmrisk/llm01-prompt-injection/) | security_privacy, engineer, qa_sre | `P0` |
| `OWASP-LLM06` | OWASP Top 10 for LLM Apps | [Sensitive Information Disclosure in Model Outputs](https://genai.owasp.org/llmrisk/llm06-sensitive-information-disclosure/) | security_privacy, product_manager, engineer | `P0` |
| `PM-JTBD` | Product Strategy & JTBD | [Value Proposition, Activation & Time-to-First-Value](https://www.intercom.com/resources/books/intercom-jobs-to-be-done) | product_manager, user, ops_growth | `P1` |
| `PM-TELEMETRY` | Product Analytics & Experimentation | [Instrumentation, Event Taxonomy & Kill-Switch Readiness](https://amplitude.com/blog/event-tracking-plan) | product_manager, ops_growth, engineer | `P2` |
| `RFC-9457` | RFC 9457 / API Contracts | [Problem Details for HTTP APIs & Idempotency](https://www.rfc-editor.org/rfc/rfc9457) | engineer, qa_sre, ops_growth | `P2` |
| `SOC2-CC6` | SOC 2 Trust Services Criteria | [Logical Access, Change Management & Subprocessor Controls](https://www.aicpa-cima.com/) | security_privacy, ops_growth, product_manager | `P1` |
| `SRE-SLO` | Google SRE Workbook | [SLIs, SLOs, Error Budgets & Runbooks](https://sre.google/workbook/table-of-contents/) | qa_sre, ops_growth, engineer | `P1` |
| `WCAG-1.4.3` | WCAG 2.2 AA | [Contrast (Minimum)](https://www.w3.org/TR/WCAG22/#contrast-minimum) | ux_design, user | `P1` |
| `WCAG-2.1.1` | WCAG 2.2 AA | [Keyboard Accessible](https://www.w3.org/TR/WCAG22/#keyboard) | ux_design, user, qa_sre | `P1` |
| `WCAG-2.4.11` | WCAG 2.2 AA | [Focus Not Obscured (Minimum)](https://www.w3.org/TR/WCAG22/#focus-not-obscured-minimum) | ux_design, user | `P2` |
| `WCAG-2.5.8` | WCAG 2.2 AA | [Target Size (Minimum)](https://www.w3.org/TR/WCAG22/#target-size-minimum) | ux_design, user | `P2` |
| `WCAG-4.1.2` | WCAG 2.2 AA | [Name, Role, Value](https://www.w3.org/TR/WCAG22/#name-role-value) | ux_design, user, engineer | `P1` |
