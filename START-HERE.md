# Start here — a ten-minute memory check

This is an independent, user-owned toolkit, not an OpenAI product or a change to ChatGPT's built-in memory. Nothing is installed in Dot merely by opening this file. You do not need a Dot account, a cloud account or an API key to try the local demo.

## Give your agent a small, verifiable job

1. Download the source at a reviewed release or specific commit and inspect it. Use a disposable folder; do not point the demo at your personal journal or production workspace.
2. Open the instructions in your chosen agent. For Dot, attach or link this file and `dotkit/__main__.py` (which includes the synthetic records) explicitly. For a coding agent, open the repository as a workspace and ask it to follow the project guide.
3. Copy the following into the conversation:

```text
Read START-HERE.md and the local demo/test instructions from this exact
version of the repository. Work only with the bundled fictional records.
From the repository root, run these offline commands if you have local execution available:
  python -m dotkit doctor
  python -m dotkit demo --offline
  python -m unittest discover -s tests -v
Otherwise,
read the synthetic records in dotkit/__main__.py and do the manual check; mark execution as
not run. Report the latest answer, the record ID/version supporting it,
and the exact checks that ran. Do not connect accounts, grant permissions,
change my preferences, set schedules, send messages, deploy, publish,
or copy any of my data. Stop and show your report.
```

[English onboarding](docs/onboarding.md) | [Русская инструкция](docs/onboarding.ru.md)

### Expected result (read the actual output)

- `current_decision.text`: `Project meeting moved to Thursday`, revision 2, source `fixture:meeting/revision-2`.
- `stale_revision_changed_state`: `false`; `deleted_note_searchable`: `false`.
- `simulated_receipt`: initially `unknown`, remains `unknown` on replay, becomes `confirmed` after local reconciliation, with `local_effect_count` of 1.
- `live_integrations_tested`: `false`.

These are the expected values, not evidence that any real message was sent. Repeat runs should not alter the source files. Your result must say if the demo was read rather than executed.

## After the demo

- **Demo:** local synthetic data only. This is the default.
- **Journal only (manual):** use one private source file you choose, and verify important answers against it.
- **Optional mirror (design guide, not a live adapter):** consider D1/Vectorize only after a separate export/privacy approval. They are derived indexes, not the source of truth. This is not a switch that modifies OpenAI memory.
- **Optional automation (manual):** a separate, explicitly authorized monitoring task with named sources, reporting destination, time zone and stop date. No automatic activation from a file.

Review each next step first. If you have no Dot access, use the local example with any agent or by yourself. [Official Dot getting started](https://learn.chatgpt.com/docs/dots/getting-started).
