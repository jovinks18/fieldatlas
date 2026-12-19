# Fieldatlas account scoring · model 2.0.0

Read [the versioned configuration](config/scoring.toml) alongside the [orthopedic results](outputs/intelligence/scoring_report.md). Commercial fit, confidence and permission to act answer different questions. Prioritize within a queue and follow the location's decision even when another branch has a different status.

## Population and eligibility

The December 17, 2026 CMS snapshot contains 2,467 Houston group-location pairs for 1,082 PAC IDs. The engine scores every pair separately for each of the three primary specialties. Each observed clinician is one distinct NPI per group and full address ID, across enrollment records. Both the numerator and denominator come from the original distinct counts. A second enrollment never adds a second clinician. Specialty totals may overlap.

The original 3–20 observed NPIs, at least one target NPI and no unresolved name, missing street or ambiguous group-location remain the default. The new engine reads the original facts without modifying the baseline. Size and specialty gates describe the current pilot. They are worth retaining for a like-for-like test, but require outcome data before treating them as commercial exclusions. The address and identity blockers protect attribution. Lack of a phone or a shared building alone does not disqualify an office.

| Primary specialty | Sites with target | Under 3 | Above 20 | In band with blocker | Eligible sites | Eligible groups | Site P25 / median / P75 | Median target count | Median target share |
|---|---:|---:|---:|---:|---:|---:|---|---:|---:|
| Orthopedic surgery | 98 | 17 | 46 | 0 | 35 | 18 | 4.5 / 9 / 14 | 2 | 25.0% |
| Gastroenterology | 115 | 17 | 57 | 1 | 40 | 19 | 4.75 / 8 / 15 | 2 | 27.6% |
| General cardiology | 140 | 23 | 61 | 0 | 56 | 25 | 6 / 8.5 / 14.25 | 2 | 27.9% |

The [distribution file](outputs/intelligence/distributions.json) includes all sites, sites with a target and the original eligible sites. Each quantile array gives minimum, P25, P50, P75, P90 and maximum using linear interpolation. The organization histogram counts each PAC ID once. Other distributions weight each office equally. A group can appear in multiple specialties.

## Commercial fit

Each score is the sum of four contributions. Weights are points out of 100. A factor ranges from zero to one. Calculations keep six decimals per contribution and round the final sum to two decimals.

| Component | Balanced | Concentration | Expansion | Factor and rationale |
|---|---:|---:|---:|---|
| Specialty and workflow alignment | 35 | 25 | 25 | One if any observed NPI has the exact target primary label, zero otherwise. A specialty defines the workflow hypothesis. All eligible sites receive the same alignment credit, so no additional bonus is given for raw target count. |
| Observed site size | 25 | 15 | 15 | For N NPIs and preferred interval L to H, use min(1, N/L, H/N). Full points at 5–14, roughly the central half of eligible sites across specialties. Both smaller and larger sites taper smoothly. |
| Concentration | 25 | 50 | 15 | Distinct target NPIs divided by distinct site NPIs. Eligible median shares are near one quarter. A continuous factor preserves differences without inventing sharp cutoffs. Ratios from small sites can be volatile. |
| Local expansion | 15 | 10 | 45 | ln(min(Houston sites, cap)) / ln(cap). One site earns zero. Six or more earn full points. Six is the group-weighted 95th percentile. The cap limits the influence of very large systems. |

Group-wide CMS membership exceeds observed site counts at 1,983 locations. It is displayed only. The expansion factor counts all local address IDs for the same group, including sites outside the segment. These may reflect billing locations, different suites or address variants. They do not establish distinct buyers, national reach or shared purchasing.

High starts at 80, medium at 65 and low is below 65. For context, a preferred-size single-site candidate with a 25% share earns 66.25. A similar site at the local expansion cap earns 81.25. Bands are adjustable triage hypotheses with no eligibility or access effect. The scores provide no estimate of conversion, revenue, employees, payer mix, workload, buying intent or authority.

## Confidence, coverage and observed quality

| Check | Weight | Evidence interpretation |
|---|---:|---|
| Internal address completeness | 25 | Street, city, state and ZIP present without a conflicting site address. A suppressed unit gets 75% of the available points. A blank second line does not prove a missing unit. |
| Public address corroboration | 30 | A reviewer attests that a published address matches this group-location. The engine trusts the reviewer's status and retains the value and source. |
| Telephone consistency | 20 | Public observation must match the single ten-digit CMS business number. Multiple CMS numbers, mismatches or incompatible confirmed numbers require resolution. A matching listing does not establish that someone answered. |
| Internal organizational identity | 25 | PAC ID and consistent CMS display name. This verifies key consistency only. Ownership, legal relationships and organization NPI remain unknown. |

The engine removes **not applicable** checks from the denominator and rescales remaining weights to 100. **Verified** earns full credit except suppressed units. **Unverified** earns a neutral 50% of weight. **Missing** earns zero because the field is unavailable. **Conflicting** and **negative** earn zero because a check found contradictory evidence or explicitly failed. Default missing and negative scores coincide, but their coverage and decisions differ.

- **Confidence** sums these contributions. Verification of an internal field describes only that field's consistency.
- **Coverage** sums applicable weight actually assessed as verified, conflicting or negative. Missing and unverified checks contribute no assessed weight. Internal checks count. A conflict can therefore have full coverage.
- **Observed quality** is 100 times assessed points divided by assessed weight. With zero assessed weight it is undefined. Separately, public review count means a site has at least one active external observation.

A complete CMS record without public checks normally receives confidence 75, coverage 50% and observed quality 100. The score cannot authorize outreach. The five public checks cover only a small, previously shortlisted subset, so comparisons of confidence across specialties reflect review effort.

## Decision order

1. **EXCLUDED** when the selected segment or required CMS identity/location checks fail. The specific reasons remain in the export. Other flags are retained.
2. **HOLD** on an eligible site with unresolved conflicts or a negative outpatient, unit or public location check. A second phone can be legitimate, but the default policy holds the site until the discrepancy is resolved. No fit score overrides this rule.
3. **VISIT_READY** requires affirmative outpatient and vendor-access observations, complete internal address and identity, and by default a corroborated public address. Shared addresses, unit suppression and equal NPI rosters at different streets for the same group and ZIP also require positive unit/location clarification by default. A negative vendor policy precludes visiting. Never merge IDs on roster similarity.
4. **CALL_FIRST** requires a corroborated ten-digit business number and by default a corroborated address. It authorizes remote qualification only. A denied vendor visit does not grant access through another channel.
5. **RESEARCH_REQUIRED** otherwise. Verify public contact details before a call and confirm all outstanding access checks before a visit.

Only scored-site evidence applies. Conflicts at a different branch do not automatically propagate. BHS's two Red Oak street variants illustrate why a rep must check the exact address. A group-level winner is a pointer to a site.

## Ranking and sensitivity

Sort eligible locations by descending scenario score, descending target count, descending observed count, then ascending PAC ID and full address ID as text. Keep the first site per organization before taking ten. Target count is a tie-breaker only. Fit tables retain holds for comparison. Action queues use the decision, independently of that commercial comparison. Expansion lists each multi-site group's winning eligible branch under the expansion scenario and omits held winners. Check the readiness column before acting.

For each comparison, Jaccard equals common PAC IDs divided by their union. An empty union has no similarity. Report all three scenario top tens, rank ranges and top-ten membership across scenarios. Baseline comparisons use the original SQL group ranks including the original five selections. A positive baseline-minus-balanced rank is a move up under balanced scoring. Address ID columns show branch changes even at constant group rank. Differences measure sensitivity to assumptions. No sales outcomes were supplied.

## Evidence and history

[Structured observations](config/evidence.json) transcribe the [December 18 desk checks](outputs/public-checks-2026-12-18.md). Dates have day precision. Positive address and phone entries use the corresponding CMS values where the original note explicitly confirmed a match. A hospital listing supplies context and leaves outpatient status unverified. No vendor permission was inferred. The source labels identify public listings only. Fieldatlas made no calls.

Evidence is append-only, tied to the CSV SHA-256, PAC ID and full address ID. A new release needs reviewed evidence for that release. Records have no automatic expiry within a snapshot, so revisit stale checks. The engine retains all imported evidence even when a later file omits rows. Use a new ID and explicit supersession for corrections. A contradictory observation stays active until superseded. A phone differing from the source still requires reconciliation with that source. No external lookup runs during scoring.

Run identity includes snapshot metadata, ordered input facts, model configuration, exact scoring code hash, target and active evidence. The DuckDB ledger preserves input facts, scores, components, decisions and briefs separately from replaceable CMS tables. Repeating an identical calculation reuses its run. Changing a version, weight or active observation creates a new run. Historical replay recomputes and checks stored scores and decisions from frozen facts. Preserve the matching code for older engine versions. Export files show the last requested configuration for their target.
