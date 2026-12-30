# Dot Enhancement Kit

**Remember decisions, not just conversations. Verify claims, not just confident answers.**

Independent reference toolkit for building a reviewable memory and task workflow around an existing personal AI assistant, including OpenAI Dot where the assistant has the necessary user-authorized tools.

[Русская версия](README.ru.md) · [Start here](START-HERE.md) · [Agent guide](AGENTS.md) · [Integration and setup guides](docs/onboarding.md) · [Landscape and comparison](docs/comparison.md)

> **Status: early reference implementation.** This is not an official OpenAI product, native Dot extension, or hosted agent service. The executable demo is local and simulated. It does not connect to your accounts or send anything.

## The problem

You start a new conversation and ask when a meeting takes place. The first journal entry says Tuesday. A newer decision changes it to Thursday. A search result containing the old text is not enough: the assistant needs to identify the current decision and show the record that supports it.

The same principle applies to actions. If the assistant cannot verify that a task completed, it should say so instead of claiming success or blindly repeating an external operation.

This kit makes these two ideas concrete through a small, inspectable reference workflow: a journal-backed memory model and a simulated action receipt flow.

## Try it locally

From the root of a downloaded or cloned copy, run with Python 3.10+ and its SQLite module compiled with FTS5 support:

```sh
python -m dotkit doctor
python -m dotkit demo --offline
python -m unittest discover -s tests -v
```

On systems where Python 3 is installed as `python3`, substitute `python3` for `python`.

Expected output: Thursday, revision 2, source identifier, deleted note absent from results, and one fake local effect after replay and reconciliation. The local receiver and receipt share one SQLite database; this is not an exactly-once guarantee for external services.

The demo uses Python's standard library and SQLite FTS5, not a model API. It needs no cloud credentials, GPU, LLM subscription, or provisioned service. The bundled examples are synthetic. Read the output and run the local test suite to reproduce the checks; don't take a screenshot or badge as evidence by itself.

## Conceptual workflow

```mermaid
flowchart LR
    J[Authoritative journal] --> M[Local memory index]
    Q[Question] --> M
    M --> S[Current record and provenance]
    J --> S
    T[Simulated operation] --> R[Local receipt record]
    R --> V[Verify or report uncertainty]
    S --> A[Assistant context]
    V --> A
```

The journal holds the decision; the index helps locate it. The two are not interchangeable. The local memory rules resolve explicit supersession and preserve provenance. A receipt is evidence of a particular **simulated** operation, not evidence that an email, message, purchase or other external action actually occurred.

Illustrative behavior (not a transcript from a live assistant):

| Situation | Expected workflow |
| --- | --- |
| An older and a newer journal record disagree | Resolve the explicit supersession; return the current decision and its source. |
| Local search finds an old decision | Do not present it as current merely because it matches the query. |
| A fake operation has a known result | Show its local receipt as simulated evidence. |
| The fake operation has an unknown outcome | Preserve uncertainty; replay observes the same one local effect, and explicit local reconciliation confirms it. |

## What exists here, and what does not

| Capability | Scope in this repository |
| --- | --- |
| Journal-backed lookup and decision provenance | Local reference code and synthetic inputs |
| Keyword retrieval | Local SQLite FTS5 |
| Receipt recording and reconciliation | Local simulation only; no real outbound connector |
| Environment checks and regression tests | Local CLI and Python test suite |
| Existing personal assistant | Manual documentation and user-provided instructions; no private platform integration |
| Google Sheets, Cloudflare D1, Vectorize, Workers AI | Optional integration design and manual setup guidance; **no live adapter in this release** |
| Other email, messaging, calendar, code or business services | No live connector implementation or automated external actions |
| Semantic embeddings, production orchestration, cross-user access controls | Outside the scope of the offline demo |

The kit does not change Dot's built-in memory, prompts, permissions, tool inventory, subscription limits, or safety behavior. It cannot grant a tool the assistant does not have. It is not a DLP product, a security certification, or a claim that AI answers will always be accurate.

## For the person setting it up

1. Run the independent demo before entering any of your data.
2. Review [the guides](docs/onboarding.md) and [templates](templates/) to decide which parts fit your workflow.
3. If you choose cloud services, provision them in your own account, with narrowly scoped permissions. Keep credentials and personal information out of public repositories and examples. Verify current service availability, privacy settings and billing separately.
4. Begin with a test workspace and read-only access. Review every proposed external action; this kit does not authorize actions or replace the host's approval controls.

## For an AI or coding agent

Read the repository guidance and the relevant implementation and tests before making changes. Explain what you would need to connect, distinguish local verification from live verification, and stop if a connector or permission is missing. Do not copy secrets or personal workspace contents into this repository.

A successful local run proves a bounded property of the supplied fixtures. It does not prove that a particular hosted assistant loaded instructions, has memory across every conversation, or will follow every step.

## Where this fits

Full agent runtimes and dedicated memory systems already solve many parts of this problem at larger scale. The goal here is not to beat those systems on memory benchmarks. It is to give a user who already has an assistant a small, reviewable starting point: a journal, an explicit notion of the current decision, and honest action status.

See the [comparison with established projects](docs/comparison.md) for what they provide and when they are a better fit.

## Contributing and support

[Contribution guide](CONTRIBUTING.md) · [Security notes](SECURITY.md) · [License](LICENSE) · [Workflow examples](docs/workflows.md)

Reproduce issues with synthetic inputs. Include the command, Python version, output (redacted), and expected behavior. Never post credentials, private journal rows, personal messages, service IDs, or full production logs in a public issue. Report sensitive issues privately through the maintainer's designated security channel, once available.

References to OpenAI, Dot, Google Sheets, Cloudflare and other services describe intended interoperability or conceptual examples. The project is independently developed and is not affiliated with, endorsed by, or sponsored by those vendors. Their services are subject to their own terms and availability.
