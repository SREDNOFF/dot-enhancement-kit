# Contributing

Thank you for helping improve this independent, local-first starter kit. Small, understandable changes with tests are preferred over new infrastructure, especially for permission, memory, or data-handling boundaries.

## Before changing code

1. Read the README and security policy.
2. Keep the patch focused and describe the user-facing result and limitations.
3. Add fabricated tests covering the success and relevant failure paths. Never use a real user's journal, exported conversation, logs, screenshots, identifiers, credentials, or proprietary artifacts as fixtures.
4. Only contribute material you have the right to redistribute. Document third-party source, version and license if material is reused. Do not assume that access to software, an image, or model weights grants permission to redistribute it.
5. Cloud examples must be opt-in. Prefer mocks and deterministic local tests. Do not add a setup step that creates an external resource, sends a message, or starts a paid operation by default.

## Verify locally

From the repository root, using the Python version supported by the project:

```sh
python -B -m unittest discover -s tests -v
```

Include the actual command, outcome and limitations in your pull request. Do not label an example as integration-tested if only its offline mock ran. A skipped or unavailable check is not a passing check.

Changes to privacy controls, authentication, connector permissions, data retention, replay/retry behavior, cost limits, dependencies, and release/CI code need particular maintainer attention. Keep pull-request CI read-only and free of production secrets. Do not run untrusted pull-request code in a privileged workflow. See [GitHub's Actions security guidance](https://docs.github.com/en/actions/reference/security/securely-using-pull_request_target).

## Review a publication candidate

The release checker takes a separate, deliberately staged text candidate directory (including the three specifically allowlisted static SVG illustrations) and an explicit file allowlist. The allowlist is UTF-8, one relative POSIX file path per non-comment line, with no globbing. It may be kept outside the candidate tree; if included inside, it must itself be named in the list. Review any list changes as publication changes.

Do not point the checker at a live working database or an entire real-user workspace. Do not auto-generate the allowlist from whichever files happen to exist. First review the list and stage only the intended files from clean public sources into a fresh directory; no Git metadata, build caches, database exports, archives, or logs.

From the checked-out kit, run:

```sh
python -B -m dotkit.release_check --root <candidate-directory> --allowlist <reviewed-file-list>
```

A successful run prints a JSON manifest with SHA-256 hashes of the reviewed files. Save it outside the candidate tree if needed. A failing run prints error categories (not contents or suspect filenames) and exits nonzero. Diagnose the indicated category locally and update the code or candidate only after review. Do not weaken the gate just to silence an unexplained finding.

After the checker succeeds, separately inspect the source history, final packaged contents, asset provenance, licensing, and any documentation claims. Review any extra material not handled by this bounded checker separately; never include it in a candidate marked as passing this check. Do not upload if the exact bytes that passed cannot be identified. Revoke exposed credentials immediately if an actual secret was ever shared, even if a later commit removes it.

Use [SECURITY.md](SECURITY.md) for private reporting of security issues; ordinary bug reports and improvement ideas may go through the public issue tracker.

## A pull request should tell us

- What changes for the user and why.
- Which files and data boundaries change.
- What is demonstrably tested, and what remains unverified.
- Any migration, rollback, dependency, license, cost or privacy implications.
