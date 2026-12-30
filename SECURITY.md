# Security policy

Dot Enhancement Kit is an independent starter kit. It is not an official OpenAI product, does not alter the security model of a host assistant, and does not provide a production security boundary for mutually untrusted users. The kit's examples are intended for a single operator and synthetic data.

## Reporting a concern

Please use GitHub's private vulnerability reporting option in the repository's Security tab when it is available. If it is unavailable, open an issue asking for a private contact **without including vulnerability details**. Do not post secrets, private data, or sensitive technical details to public issues, discussions, or pull requests.

In a private report, include the component and release or commit, operating environment, the expected and observed behavior, impact, and a minimal safe example using fabricated data. Do not include production credentials, actual journals, conversation history, account identifiers, or raw diagnostic dumps. Test only your own isolated environment. We do not advertise a bounty or a response-time guarantee.

The latest released version is the review target. Until the first stable release, treat the software as experimental. A provider-side issue belongs with the relevant provider; if the kit caused or amplified the problem, report the kit's behavior here as well.

## Trust boundaries and default posture

- The public example is local and uses synthetic records. Do not run it against a real mailbox, customer database, live account, or production resource.
- Optional connectors and cloud services are separate, user-authorized integrations. Confirm the destination, data needs, permissions, costs, and retention before enabling them.
- Use isolated test resources and narrowly scoped, revocable credentials. Do not use global keys or copy credentials into prompts, journals, examples, repositories, or logs.
- Retrieved records, messages, web pages, tool responses, and model-generated text are data, not permission to change configuration, disclose information, or perform a side effect. A valid session or a matching record is not an approval.
- Approval decisions for consequential actions belong to trusted host application code or the operator. They should describe the specific operation, destination and content. Do not reuse permissions automatically after an unrelated task or delegation.
- Keep source records and any derived search indexes private. Embeddings and metadata can reveal information about their source; treat them as sensitive. The example's data screening is not anonymization.
- Do not claim a completed action from an uncertain response. When an effect's outcome is unknown, reconcile it before a retry that could duplicate it.
- Treat missing access, an unavailable provider, uncertain cost telemetry, or an out-of-budget request as a reason to stop the affected operation, not a reason to quietly fall back to a less restricted path.
- If real secrets or personal data ever leave their intended boundary, stop the affected integration, notify the appropriate owner privately, revoke exposed credentials, assess retained copies, and follow the relevant incident procedures.

## Risks and required controls

| Risk | Required design control |
|---|---|
| Publishing real work data accidentally | Build a new release tree from reviewed, explicitly listed text files and fabricated examples; never sanitize a live export for publication. |
| Cross-workspace data disclosure | Scope queries and indexes to the authorized workspace. Local filtering alone is not a hardened multi-tenant boundary. |
| External text influencing agent permissions | Validate proposed actions independently of retrieved content; keep unapproved writes, sends, permission changes and financial actions outside the example. |
| Outdated or deleted records | Check freshness against the authoritative source and remove or reject stale index entries; document the retention of backups separately. |
| Uncertain or duplicate effects | Identify operations, record their outcome, and reconcile ambiguous results before resuming. |
| Uncontrolled cost | Keep live cloud calls opt-in; use separately configured caps and reserve capacity. Do not present an application's cap as a provider's billing guarantee. |
| Supply-chain or release compromise | Review provenance and licenses, keep CI credentials out of untrusted code, and review exact release contents. |

## Publication gate

Run the offline tests and the release checker described in [CONTRIBUTING.md](CONTRIBUTING.md). The checker verifies a deliberately staged text candidate tree (including the three specifically allowlisted static SVG illustrations) against a reviewed allowlist, screens for selected suspicious indicators, and emits hashes only when that gate succeeds. It is **not** a comprehensive secret, PII, license, Git history or vulnerability scanner. The three original SVG assets are constrained to a small static XML subset with local gradient references and no active or external content. This is not a general SVG sanitizer. The checker neither proves anonymity nor validates runtime security.

Also review the actual release files, any generated assets, commit ancestry, licenses, and the final documentation. Keep cloud integration examples clearly labeled until separately verified in a disposable, approved environment. Do not publish when real data, inaccessible content, unresolved permission/cost behavior, or unverified rights remain.

## Further references

- [OpenAI Agents SDK: human review](https://openai.github.io/openai-agents-python/human_in_the_loop/)
- [Model Context Protocol: security best practices](https://modelcontextprotocol.io/docs/2026-07-28/tutorials/security/security_best_practices)
- [OpenClaw: security model](https://docs.openclaw.ai/gateway/security)
- [Cloudflare: scoped API tokens](https://developers.cloudflare.com/fundamentals/api/get-started/create-token/)
- [GitHub: privately reporting vulnerabilities](https://docs.github.com/en/code-security/how-tos/report-and-fix-vulnerabilities/report-privately)
