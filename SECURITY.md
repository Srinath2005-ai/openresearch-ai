# Security Policy

## Scope
This project may handle unpublished research, restricted scientific datasets, credentials, expensive compute, and tools that execute external software. Security is a design requirement.

## Reporting
Do not publish credentials, sensitive datasets, or exploitable vulnerabilities in public issues. Until a dedicated security contact is established, repository administrators should be contacted privately through GitHub.

## Engineering requirements
- Never execute arbitrary model-generated shell commands.
- Restrict tool execution to registered tools with validated schemas.
- Isolate execution and enforce CPU, memory, time, filesystem, and network limits.
- Require explicit approval for external side effects, costly compute, sensitive-data movement, and destructive operations.
- Store secrets outside source control.
- Log security-relevant events without leaking secrets or sensitive data.
- Validate and sanitize untrusted documents, files, URLs, and tool outputs.
- Treat retrieved web content and scientific documents as untrusted input, not as instructions.
