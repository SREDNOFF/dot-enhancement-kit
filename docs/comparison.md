# Landscape: when to use this kit

Source review: 30 December 2026. This is a qualitative comparison of publicly documented approaches, not a benchmark, feature certification, compatibility test, or assessment of security. Features vary between releases and hosted/self-hosted editions. Check upstream sources for your chosen edition before adopting it.

The kit is deliberately narrow: it demonstrates an authoritative decision journal, local search and provenance, and a simulated action receipt flow. It does not aim to replace a full agent runtime or a mature memory service.

## Existing approaches

| Project | What its own documentation describes | Where it fits |
| --- | --- | --- |
| [Dotster 3.0 Beta](https://github.com/varenichpl-debug/dotster/releases/tag/v3.0.0-beta.1) | An independently developed desktop task/status panel for Dot and Codex; its project documentation describes explicit local task/status updates, calendar, notes and result links. It is not a scheduler or automatic chat reader. Current v3 beta is macOS-focused. | Complementary user-interface approach: a task dashboard may visualize explicit records; our kit focuses on independently reproducible local memory and simulated receipt behavior. No integration with Dotster is demonstrated. |
| [OpenClaw](https://github.com/openclaw/openclaw) | A personal assistant runtime with workspace Markdown memory, searchable notes and several memory engines. It also documents an optional knowledge wiki with evidence, contradiction and freshness tracking. [Memory documentation](https://docs.openclaw.ai/concepts/memory) | Choose this if you want to operate a broader assistant environment with its own supported capabilities, rather than keep your existing assistant unchanged. |
| [Mem0](https://github.com/mem0ai/mem0) | A memory layer that extracts useful facts from conversations, stores them with metadata and retrieves relevant context. It distinguishes its managed offering from its open-source SDK, and documents explicit updates and deletes. [How it works](https://docs.mem0.ai/core-concepts/how-it-works) | A natural starting point when an application needs user-scoped memory and model-assisted extraction. |
| [Graphiti](https://github.com/getzep/graphiti) | An open-source temporal knowledge graph framework for changing entities, relationships and facts, with time-aware retrieval, invalidation and historical context. [Framework overview](https://help.getzep.com/v2/graphiti/getting-started/overview) | Consider this when understanding time-dependent relationships and querying a graph matters beyond the scope of an explicit decision journal. |
| [Letta](https://github.com/letta-ai/letta) | A platform for stateful agents. Its memory filesystem, MemFS, represents durable memory in git-backed, editable files. [MemFS documentation](https://docs.letta.com/concepts/memfs) | Relevant when you want an agent that owns its evolving context and persists it across sessions and environments. |
| [Supermemory](https://github.com/supermemoryai/supermemory) | A memory and retrieval platform with an API, document ingestion, user profiles and local/self-hosted options documented in the repository. | Useful when an application needs a more complete storage and retrieval service rather than a small example data model. |
| [LangGraph](https://github.com/langchain-ai/langgraph) | A graph-based agent and workflow runtime; checkpoints and longer-term stores support resumption and memory, while interrupts make workflows pause for outside input. [Persistence](https://docs.langchain.com/oss/python/langgraph/persistence), [interrupts](https://docs.langchain.com/oss/javascript/langgraph/interrupts) | Appropriate when you are building custom orchestration, with persistent executions and explicit control flow. |
| [Cloudflare Agents SDK](https://github.com/cloudflare/agents) | An agent-hosting runtime with durable storage, scheduling, network connections and configurable capabilities. [Agents documentation](https://developers.cloudflare.com/agents/) | A potential platform for an application you choose to deploy and operate; it is not required for this kit's local demo. |

An existing project may implement many of the workflow's ideas. We do not infer that a feature is missing just because it falls outside the specific documentation cited above. This kit is not a fork of those projects, and it does not bundle them as dependencies of the offline demo.

## Why a small reference kit instead of another memory framework?

A user who already has an assistant may not need a new runtime or model-facing API. They may need an explicit procedure for locating the current decision, inspecting what backs it up and tracking what really happened. A bounded local demo makes that procedure easier to review and modify.

- **Current decisions are a defined concept.** Retrieval alone does not determine truth. Explicit record relationships, not similarity scores, drive the reference decision workflow.
- **Provenance is visible.** A result should identify the journal record supporting it. A derived index helps lookup; it does not silently become the authority.
- **Action results are separate from remembered plans.** Local simulated receipts are intentionally labelled as such; an unknown outcome is not evidence that a real-world action succeeded.
- **The reference scenario is deterministic.** Run it without a model API, account setup, or network activity. This is a useful affordance for inspection, not proof of superior retrieval quality.

## What we have not demonstrated

This version does not claim integration with the existing projects, native installation into Dot, automatic live connectors, more accurate language-model memory, lower end-to-end costs, universal retrieval quality, production fault tolerance, multi-tenant isolation, or guarantees about data deletion from external systems. The local demonstration does not benchmark semantic embeddings or model behavior. It does not execute external actions.

A cloud path using Google Sheets and Cloudflare services is a documented design option, not a shipped live adapter. Anyone adapting it must verify the host assistant's available tools, authorization requirements, region and plan availability, privacy, the external source's integrity, and service costs.

## Evidence to collect before broader claims

| Claim | Necessary evidence |
| --- | --- |
| Correct supersession and provenance | A fixed set of conflicting decisions, expected sources, deterministic local regression tests, and documented abstention behavior. |
| Reliable reconciliation | Tests for uncertain and repeated simulated operations; live-provider testing would be a separate project. |
| Better retrieval | A published, appropriate dataset, fixed evaluation protocol, declared baselines, versioned models/configuration and reproducible scores; no such comparative results are claimed here. |
| Lower costs or latency | End-to-end measurements with the same workloads and comparable environments, including storage, embeddings, model calls, and error handling. |
| Real assistant interoperability | Independent installation and verification with a specific named product version, plan, available connectors and permitted operations. |

If you need broad retrieval, a production workflow engine, or a self-hosted assistant now, start with the established projects above. If you want to inspect a small journal-first workflow before integrating it into a system you already use, run this kit's offline demo and inspect its tests.
