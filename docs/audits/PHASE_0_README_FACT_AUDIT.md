# Phase 0 — README Fact & Risk Audit

**Repository:** altstackHQ/altstack-data  
**Audited branch:** docs/phase-0-readme-fact-audit  
**Base branch:** main  
**Base commit:** d0a17b81988f2ebd3f05369d51f76e27417d07e9  
**Audit date:** 2026-12-04  
**Scope:** Evidence review for the README and claims it makes about the repository. This is not a full security audit, deployment certification, or validation of every upstream project.

## Executive finding

The README has a strong foundation and already contains useful limitations, but it is not currently a dependable description of the repository. It mixes current headline numbers with stale metrics, makes claims that conflict with its own caveats, and describes workflows more broadly than the checked workflow files substantiate.

**Recommendation:** Do not begin a cosmetic rewrite by simply polishing the existing copy. First establish one canonical set of facts, make the trust and limitation language consistent, and only then rewrite the README around those verified facts.

## Repository snapshot — verified

The recursive Git tree returned 1,163 paths and was not truncated.

| Measure | Verified result | Evidence / interpretation |
|---|---:|---|
| data/tools.json records | 170 | JSON array |
| Open-source records | 120 | is_open_source === true |
| Proprietary reference records | 50 | is_open_source === false |
| Unique slugs | 170 | No duplicate slugs in this snapshot |
| Categories | 33 | Includes Uncategorized |
| data/tools-min.json records | 170 | Parsed JSON is semantically identical to tools.json in this snapshot |
| data/tools_expanded.json records | 199 | Separate dataset; do not present as a minified form of the main catalog |
| Compose files under docker-deploy/ | 163 | Recursive tree path count |
| Compose files under deployments/ | 68 | Recursive tree path count |
| Compose files across both directories | 231 | Sum of the two directories |
| install.sh under docker-deploy/ | 68 | Recursive tree path count |
| install.sh under deployments/ | 68 | Recursive tree path count |
| Installer scripts across both directories | 136 | Sum of the two directories |
| Deployment guide pages | 65 | docs/app/deploy/<slug>/page.mdx |
| Records with a referral_url | 73 | Field presence count |
| Records with a deployment key | 100 | Key presence; not all values are truthy |
| Records with a truthy deployment value | 96 | Do not conflate with config-file count |

These are counts for the audited commit, not permanent promises. If the data or tree changes, regenerate them before publishing.

## README discrepancies

| README claim / location | Finding | Required treatment |
|---|---|---|
| Opening statement: 170 records and 153 Compose configs | 170 is correct; 153 is stale against 231 Compose files across both deployment directories | Replace the Compose count or omit it until the intended scope is defined |
| Catalog table: 153 configs = 100 catalog-linked + 53 standalone | 231 Compose files exist across two directories; the claimed 100/53 breakdown was not established by the current evidence | Do not reuse this breakdown without a reproducible definition |
| Schema table: 162 records for core fields | Current catalog has 170 records | Refresh field counts from the current JSON |
| Schema table: 32 categories | Current catalog has 33 categories | Correct |
| Related datasets: tools-min.json has 488 records | It has 170 records and is semantically identical to tools.json in this snapshot | Correct the count and description |
| Deployment section: 68 of 143 configs ship an installer | 163 Compose files are under docker-deploy/, with 68 installer scripts there; deployments/ adds another 68 Compose files and 68 installers | Clarify directory scope; do not state 68/143 |
| Data quality: 162 records | Current catalog has 170 | Correct |
| FAQ: tools.json has 162 records | Current catalog has 170 | Correct |
| FAQ: every docker-deploy/ config is a Compose + installer pair tested before merging | The tree has 163 Compose files and 68 installers in that directory; CI workflow does not execute Compose deployments | Remove the universal pair/testing claim unless separate, current test evidence is documented |
| “CI does not execute these configs” | Consistent with the inspected validate-data.yml, which only runs jq empty over JSON files | Retain and make prominent |
| “Sentinel Engine” performs discovery, validation, enrichment and Docker config generation nightly | The inspected scrape-data.yml is a scheduled enrichment workflow; this file alone does not substantiate the full end-to-end description | Map each claimed stage to its actual workflow before retaining the description |

## Workflow and validation findings

### JSON validation is syntax-only

The inspected .github/workflows/validate-data.yml loops over JSON files under data/ and runs jq empty. This establishes parse validity only. It does not establish schema validity, graph integrity, category correctness, deployment-path existence, Compose validity, secret hygiene, or runtime health.

README wording should say exactly that. Avoid calling this full data validation.

### Scrape workflow contains apparent deterministic defects

The inspected .github/workflows/scrape-data.yml executes Python heredocs using python - <<'PY'. Inside those scripts:

1. __file__ is used to construct paths. For Python code supplied through standard input, __file__ is not defined by default.
2. data/tools.json is a top-level JSON array, but the scripts call data.get('tools'). A list does not provide that dictionary method.

These are code-level defects visible in the workflow source. They are likely to stop the snapshot/restore steps before the scraper runs successfully. Do not claim they caused a particular historical run failure without inspecting that run's job logs.

The latest observed run in the previous audit context (run ID 47151806086, 2026-12-03) completed with failure. Its causal failure point was not established from the run metadata alone.

### Data drift and automation claims

CRITERIA.md itself warns that nightly enrichment can reset tags and alternatives. The current scrape workflow includes snapshot/restore code intended to preserve those fields, but the defects above undermine confidence in that safeguard until fixed and tested.

Do not describe the nightly automation as reliable or fully verified until:
- the workflow's Python path handling and JSON shape are corrected;
- a workflow run succeeds on the current structure;
- the preservation behavior is tested against a fixture with populated tags and alternatives;
- failures are visible and do not silently pass.

## Data graph observations

The main catalog has 165 alternatives edges. Eight target slugs do not exactly match any catalog slug:

- gogs → gitlab
- gogs → github
- sim → Zapier
- sim → Make
- sim → Workato
- new-api → portkey
- new-api → litellm
- new-api → openrouter

Some may be capitalization or display-name mismatches rather than missing products. This audit does not silently repair them. A future integrity check should classify exact slug resolution separately from editorial aliases.

## Licensing and attribution

The root LICENSE contains the Apache License 2.0 text and an additional notice stating that tool data (data/*.json) and repository documentation are licensed under CC BY 4.0. CONTRIBUTING.md also says data and documentation contributions are licensed under CC BY 4.0.

The README's broad summary of code versus data/documentation licensing is directionally supported. However, the repository contains third-party logos and other assets; the README itself notes that third-party trademarks belong to their owners. Do not imply that every asset, logo, screenshot, or third-party description is covered by the same license without a clear file-level licensing policy.

CONTRIBUTING.md points contributors to data/schema/types.ts, but that path is absent from the audited tree, and no JSON Schema file was found. The README's statement that no machine-readable schema exists is therefore consistent with the tree; the contributor guide's reference is stale or unresolved.

## Referral disclosure

73 records contain referral_url. This supports disclosing that referral links are present. It does not establish whether the repository receives compensation, whether every link is active, or whether referral status has influenced selection.

The README should use a transparent, neutral disclosure and avoid unsupported claims such as “no incentives” or “incentive-free”.

## Deployment and security caveats

The prior repository-wide review identified hard-coded/default credential patterns in multiple deployment templates and generated installers, privileged configuration in at least one template, floating image tags, and runtime database artifacts under a deployment directory. These observations require a separate, file-by-file remediation and provenance review; they are not a complete scan of every deployment or installer.

The README should not describe deployment templates as production-ready, security-reviewed, or tested as a whole. Keep a clear warning that users must inspect templates, replace secrets, review privileges, and validate their own deployment. Do not reproduce any secret values in documentation.

## Recommended README editorial decisions

1. Lead with the actual purpose: a curated dataset connecting proprietary software references to open-source alternatives, with self-hosting material where available.
2. Use only reproducible snapshot metrics: 170 records, 120 open-source records, 50 proprietary references, 33 categories, 231 Compose files across two directories, and 65 deployment guides.
3. Explain the three data files accurately: tools.json and tools-min.json are identical in this snapshot; tools_expanded.json is a separate 199-record dataset.
4. Describe validation honestly: JSON syntax checks run in CI; semantic graph checks and deployment execution are not established by the inspected validator.
5. Separate data from deployment templates: counts, directories, maturity, and risk differ.
6. Make referral and licensing disclosures easy to find.
7. Remove “tested before merging” and production-readiness implications unless there is a verifiable test record for each relevant artifact.
8. Use explicit status labels such as Implemented, Automated, Verified, and Planned only when each label has a defined evidence standard.

## Phase 0 status

**Fact collection: substantially complete for README-level claims.**  
**Editorial rewrite: not started.**  
**Workflow remediation: out of scope for this README audit branch.**  
**Deployment security review: separate follow-up required.**

No changes were made to main, existing releases, tags, or production workflows. This report is committed only to the isolated audit branch. The findings are evidence for the README rewrite, not authorization to modify workflow logic or deployment templates.
