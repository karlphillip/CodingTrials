# Reporting a security issue in CodingTrials

[Report a vulnerability privately](https://github.com/karlphillip/CodingTrials/security/advisories/new).
Use this channel for suspected security problems in the controller, workers, launchers,
dashboards, dependency installation or CI. If you are unsure whether a report is sensitive,
start privately. Please keep sensitive details out of issues, pull requests and public logs.

## What helps us investigate

- The affected commit or release and platform, including the Docker version if relevant.
- What you expected, what happened and who could be affected.
- A minimal reproduction using synthetic inputs and a redacted error message.
- Any mitigation you have already verified.

Never include credentials, full benchmark archives, private prompts, model replies or
identifying machine details. If a credential was exposed, revoke or rotate it immediately.
Redact the value even in a private report.

## What to expect

The maintainer will use the private advisory to investigate, coordinate a fix and discuss
disclosure. Report issues against any revision and identify it precisely. Fixes target
`main`. Historical benchmark checkouts are preserved for comparison and may lack fixes.

## Running contributions safely

The controller and setup scripts run on the host. Review a proposed change before
executing it or giving it to an agent with terminal access. Use an isolated, disposable
environment for untrusted contributions. Keep the model endpoint on loopback and
generated programs in the restricted Docker worker. Never expose a host Docker socket,
model credentials or personal directories to candidate programs.

Treat external archives and HTML dashboards as untrusted. A checksum alone cannot
identify the publisher. Use trusted sources for replay and generate reports locally
from verified evidence. For ordinary correctness or scoring problems, use the
[issue forms](https://github.com/karlphillip/CodingTrials/issues/new/choose).
