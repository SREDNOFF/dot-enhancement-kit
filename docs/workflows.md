# Reliable personal workflows

**Status: design guide and synthetic fixtures, not a workflow engine.** This module requires no account, token, connector or background worker. Neither JSON example installs a schedule, invokes a tool, sends a notification or modifies a service. Read the fixtures manually and simulate them using the supplied clock and expected outcomes.

The purpose of this kit is to make small personal workflows understandable, interruptible, verifiable and recoverable. It does not expose a private API to the hosted assistant or replace its permissions. A real reminder should be created separately using the host's supported reminder interface, with the user's chosen time and scope.

## What to build (and what to leave to an orchestrator)

Established frameworks provide these capabilities at different layers. They are primary-source references, not dependencies, certifications or claims of integration.

| Source | Useful pattern | Lesson for a personal workflow |
| --- | --- | --- |
| [OpenAI Agents SDK: human-in-the-loop](https://openai.github.io/openai-agents-python/human_in_the_loop/) | Pause/resume around approval; durable state | Approval and successful completion are different facts. A saved approval state alone does not prevent duplicate operations. |
| [LangGraph: Functional API](https://docs.langchain.com/oss/python/langgraph/functional-api) | Restore completed work; explicit task boundaries | Make a review and a local preview separate, resumable steps. Avoid repeating a completed step when resuming. |
| [Temporal: Activities](https://docs.temporal.io/activity-definition) and [Schedules](https://docs.temporal.io/cli/command-reference/schedule) | Retry behavior, overlapping schedule policies | Design independently repeatable work; do not let an overdue schedule create competing runs. |
| [APScheduler: User guide](https://apscheduler.readthedocs.io/en/stable/userguide.html) | Grace periods for delayed jobs and coalescing | A missed reminder is not permission to dump all overdue notices into a queue. |
| [Apache Airflow: Dag runs](https://airflow.apache.org/docs/apache-airflow/stable/dag-run.html) | Distinguish logical data windows from the actual execution time | A review of yesterday's evidence should still identify yesterday as its evidence interval, even if execution happens later. |
| [Cloudflare Queues: Delivery guarantees](https://developers.cloudflare.com/queues/reference/delivery-guarantees/) | A queue may deliver a record more than once | Treat repeated input as expected during recovery; a duplicate record is not a new intention. |

These patterns are useful without adding any of the frameworks. Start with a human-readable specification, fixed synthetic examples and explicit evidence. A durable, independently tested runner may be a separate future project. Never claim these documents provide the guarantees of a scheduler or database that is not actually running.

## A small workflow contract

A specification should describe a goal, input scope, owner-selected trigger, timezone where applicable, allowed output, criteria for success, validity period and what happens if evidence is missing. Keep the plan distinct from its observed result. A workflow identifier names the plan. A run identifier names an individual evaluation. An occurrence identifier names one logical due time, which should not change merely because an evaluation starts again.

Use a separate state record for each evaluation, containing at least:

- plan and revision identifiers;
- logical occurrence (if time-based), evaluation time, evidence references;
- outcome, brief reason and any missing evidence;
- scope, approval or cancellation state if relevant;
- next manual action, or an explicit indication that no next action is necessary.

A local preview is not a delivery receipt. An absent result is not proof of failure or absence of data. Log only the limited information necessary to understand the result; do not put credentials, account IDs, private attachments or full conversations into public fixture files.

## Template 1: a local reminder

See [local-reminder.json](../examples/workflows/local-reminder.json). The fictional one-off event has a due time, an expiry time and a fixed synthetic clock. Its output is a preview visible only in the local evaluation, not a notification sent to another person or application.

When an evaluation is authorized and all recorded inputs match:

| Condition | Local outcome |
| --- | --- |
| Current clock precedes the due time | Not due |
| Within the half-open interval [due, expiry) and not previously previewed | Previewed |
| Same valid occurrence already previewed | Already previewed |
| At or later than expiry | Expired; no preview |
| Disabled/cancelled or the reviewer has not authorized the evaluation | Blocked |
| Clock or required state unavailable; no trustworthy evidence of prior completion | Unknown; review first |

Cancellation and missing essential state take precedence over timing. The example's expected outcomes assume the synthetic manual evaluation is otherwise authorized. Its `enabled: false` governs real activation, which is not supported by this module.

For future repeated reminders, a calendar timezone and a policy for ambiguous or nonexistent local times are required. Store an unambiguous UTC due instant as well as the intended local time. If the owner wants one occurrence per local calendar day, associate that occurrence with the local date and the plan revision, rather than counting both occurrences of a repeated hour. Keep expired events silent; if a scheduler falls behind, choose a bounded catch-up policy (e.g. latest relevant one) rather than replaying every missed occurrence. Respect changed or withdrawn consent, and never describe a manual specification as an active background reminder.

## Template 2: quality check before calling work complete

See [quality-check.json](../examples/workflows/quality-check.json). It contains a fictional artifact and required checks paired with synthetic evidence. Evidence must relate to the exact artifact revision. A check result on a previous revision is not valid evidence for this one.

Evaluate required checks only against evidence from the current revision. Any confirmed required failure means **FAIL**. Otherwise, a missing, stale or unknown required result means **INCOMPLETE**. Only all required checks with matching, present evidence produce **PASS**. An optional check cannot convert a failure or incomplete result into a pass. A pass here is about the fixture's stated checks only; it is not a guarantee of wider correctness.

## Recovery and review

The JSON is inert, so there is no real scheduler, outbound adapter, retry dispatcher or exactly-once claim. These are review questions for any future implementation:

- Is the current operation still wanted? Is the relevant authorization tied to the exact action and current input revision?
- Does the same logical occurrence have an already recorded result? If not, is the outcome *known*, or is it merely missing after a crash?
- If two evaluations overlap, which one is responsible for the authoritative result?
- Is the evidence specific to this operation, and does it establish what the report claims?
- Have missed or expired occurrences been accounted for without emitting a burst of notices?
- Can the owner stop future work? What remaining evidence survives cancellation?

An ambiguous side effect must not be repeated based solely on a local timeout. Stop, preserve the available evidence and let the owner decide what to do next. Any real side effect requires its own supported tools, scope and applicable consent; these examples deliberately implement none.

## Validate the design

Review the synthetic cases in both JSON files: before due, during validity, repeated occurrence, expiry, cancellation and unavailable evidence; plus current-revision pass, required failure, missing check and stale evidence. All expected outcomes are examples for manual comparison, not executed tests or evidence of installed automation.

