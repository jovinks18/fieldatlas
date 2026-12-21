# Custom CRM · Milestone 8A

Fieldatlas reads an operator-approved commercial API on demand. Akomi has not supplied an API contract or credentials. No CRM hostname, resource path, stage code or production record is prefilled. Validation uses isolated fixtures only.

## Local setup

Use the existing Fieldatlas workspace and the setup instructions in [README](README.md). No new dependency, ingestion or scoring run is needed. From the repository root, start the local app.

```sh
make dev
```

Open [Settings → Integrations → Custom CRM](http://127.0.0.1:3000/?page=settings&integration=crm). The existing workspace runs migration 006 once on startup. It adds a CRM settings row, commercial tables and sync metadata to the workspace SQLite database. For a deployed workspace, take a consistent SQLite backup before upgrading.

1. Obtain an HTTPS origin, an approved read-only scope, an inventory of commercial-only list resources, schema, stable keys, page termination rules and change semantics from the CRM administrator. Confirm quota, costs and permitted fields before any live operation.
2. In **Setup**, enter the approved base URL and select a resource. Supply its relative path and records array path. Select another resource to add it. Leave unsupported resources unconfigured. Choose request limits and save. Settings store paths and field names in SQLite, so never include credentials in them.
3. Store the token or API key with **Store credential**. The API process needs an unlocked macOS Keychain. There is no browser storage, shell variable or plaintext credential fallback for this connector. **Disconnect** removes the stored key and clears validation. Local commercial data remains.
4. **Field mapping → Preview response** reads the first page. Preview shows schema keys and types plus field presence in up to 25 records. It never shows field values or imports records. If the array selector is missing, use the returned array path suggestions, save, then preview again. Type paths or select fields from suggestions. Verify the same schema across all pages. Save after editing.
5. Map stage codes and any custom activity values. **Connection** lists missing mappings and data gaps. **Test connection** checks one GET of the first saved resource for a JSON record array. It does not prove authorization for every resource or correctness of field meanings. Retest after settings or credential changes.
6. **Sync now** reads every configured resource. Inspect sync history, archived counts, unclassified stages and match review. Confirm the results with the CRM owner. No automatic timer, CRM writes, outreach, research, paid inference, score updates or practice verification changes are involved.

## Request and response contract

- The saved base is HTTPS with a DNS host, optional port and optional path prefix. Resource paths start with a single slash and append to that prefix. Only literal unreserved path segments are supported. URL credentials, escapes, query strings, fragments, traversal and absolute resource URLs are rejected. Use an administrator-approved origin and one tenant per base URL. Do not repoint a saved base at a different tenant.
- Choose a bearer token in the Authorization header or an API key in a configurable X-prefixed header. The credential is 8–4096 printable ASCII characters without whitespace. Transport and routing overrides are disallowed. The macOS service is `com.fieldatlas.crm`. Its account key binds the canonical base, authentication mode and header. Disconnect before changing these. Requests go directly to that TLS host and port. No redirect following, URL-valued pagination, cookie reuse or environment proxy routing.
- Responses must be uncompressed HTTP 200 UTF-8 JSON. Select a root array with a blank records path, or a nested array using dot-separated object keys. Paths in field mappings are relative to a single record. Keys start with a letter or underscore and continue with letters, digits, underscores or hyphens. There is no script execution, array indexing, wildcard mapping, arbitrary query template or raw JSON column.
- The source must project **commercial data only**. Exclude patient and clinical data, notes, transcripts, recordings, confidential text, credentials and dynamic sensitive keys at the CRM boundary. The importer only accepts typed, bounded scalar values in the destination fields below. It rejects known sensitive path segments and skips blocked preview subtrees. Name filters cannot identify sensitive values hidden under arbitrary business keys. Have the CRM owner review the export before enabling access. Protect the local workspace and backups as business data.
- Request budget defaults to 30 attempts per operation, configurable from 1 to 120 including retries. Socket timeout defaults to 8 seconds, configurable from 2 to 20. One retry by default, at most two for connection failures or 502, 503 and 504. HTTP 429 stops the operation. A 90-second elapsed budget is checked between requests and body reads. DNS and blocking socket calls may finish later. Limits are 2 MiB per response, 32 MiB per operation and 20,000 received rows per sync. Large exports require an upstream bounded feed. No background resumption or automatic overages.
- Errors are local descriptions or HTTP status codes. Response bodies, request headers, exception text, cursors and raw samples are excluded from sync history. Only the local credential route receives the raw credential. Use the UI and avoid shell history.

### Pagination and incremental reads

| Mode | Configuration and termination |
| --- | --- |
| Single response | Only for a complete, unpaginated collection |
| Page number | Set the query key and starting page. Advance by one until an empty array |
| Offset | Set the query key and starting offset. Advance by returned row count until an empty array |
| Cursor | Set the query key and response cursor path. Omit the first cursor. Stop on missing, null or empty cursor. Repeated cursors fail the sync |

An optional page size parameter sends a size from 1 to 500. Query parameter names must be distinct. Short pages are allowed. Page and offset modes need budget for the final empty response. A wrong single-page setting or an incorrect cursor path can truncate a feed. Reconcile totals before accepting a configuration.

For incremental reads set the resource’s incremental query parameter and map `updated_at`. The initial request omits the checkpoint. Later reads send the greatest committed timestamp as an ISO 8601 UTC value with offset. Require an **inclusive** lower bound, complete records, stable ordering and a consistent snapshot across pages. Equal timestamps at the boundary can replay. The source must supply late updates with a current modification timestamp. A configuration change clears the base’s checkpoints for a full reread. Omitted rows never imply deletion.

## Commercial fields

Every resource requires `external_id`. Preserve leading zeros by supplying strings. IDs are case-sensitive strings or integers, up to 128 characters after conversion. Foreign keys below refer to external IDs in the same base. Partial resource sets and unresolved references are allowed. Optional `updated_at` and `archived` are common to every resource. Timestamps require a timezone offset. Flags accept JSON booleans or 0/1. Use business display names, short roles and categorical codes only.

| Resource | Mappable fields beyond the common keys |
| --- | --- |
| Representatives | `name`, `start_date` (ISO date) |
| Organizations | `name`, `cms_org_id` (CMS group PAC ID), `phone`, `owner_id`, `acquisition_source` |
| Practice locations | `name`, `organization_id`, `cms_site_id` (Fieldatlas group-location ID), `cms_org_id`, `address`, `suite`, `city`, `state`, `zip`, `phone` |
| Contacts | `name`, `organization_id`, `location_id`, `role`, `decision_maker` |
| Opportunities | `organization_id`, `location_id`, `owner_id`, `stage`, `opened_at`, `closed_at`, `reason_code`, `acquisition_source`, `amount` (contract value, up to two decimals), `currency` (three-letter code) |
| Stage history | Required `opportunity_id`, `stage`, `occurred_at` |
| Ownership history | Required `owner_id`, `occurred_at` and exactly one of `organization_id`, `location_id`, `opportunity_id` per event |
| Activities | Required `kind` and `occurred_at`. Optional `representative_id`, `organization_id`, `location_id`, `opportunity_id`, `contact_id` |
| Follow-up tasks | `representative_id`, `organization_id`, `location_id`, `opportunity_id`, `due_at`, `completed_at` |
| Channel partners | `name` |
| Introductions | Required `partner_id`. Optional `organization_id`, `opportunity_id`, `representative_id`, `occurred_at` |

One collection per resource is supported. Activity kinds are call, visit, meeting and demo. Map custom values explicitly. Unknown kinds fail the batch. Map exact stage values to open, won, lost or excluded. Unknown stages retain their original value and have no classification. There is no inferred ownership, start date, stage transition, activity or outcome. Each historical event needs its own stable event ID. Separate activity endpoints, nested event arrays, OAuth refresh, webhook feeds, custom date formats and CRM-specific transforms require contract review.

## Integrity, recovery and matching

Records are unique per canonical base URL, resource and external ID. Repeated rows are unchanged. Conflicting copies in one batch require distinct modification times. The newest wins. Older versions cannot overwrite newer timestamped records. Active records are full replacements, so missing optional fields can clear old values. An explicit archive flag retains the previous record and can be supplied as an ID-only tombstone plus the required incremental timestamp. Explicit false reactivates an archived row. Removing a mapping or disconnecting does not purge local history.

A single backend process serializes CRM operations. A bounded batch is validated before the write transaction. Records, checkpoints, match links and the successful run commit together. Failed attempts retain sanitized diagnostics. Restart the backend after interruption and manually retry. The next run marks any unfinished predecessor interrupted. The prior committed checkpoint remains usable.

The matcher uses the existing national CMS index when available and the workspace projection otherwise. It links a consistent CMS organization identifier or a unique normalized name corroborated by the business number. Branches require a consistent site ID or a matching normalized address including suite, ZIP, name and corroborating parent group or unique phone. A parent link alone cannot establish a branch. Conflicts stay unlinked. Connection shows up to ten candidate IDs per review item in pages of 25. Correct the source or mapping and resync to reevaluate. It provides no merge or manual override. Links are scoped to the CMS snapshot.

Metric availability reports mapping prerequisites and checks for populated active records after sync. It does not prove relationships, coverage, history completeness or stage semantics. Validate those separately before using any commercial metrics.

## Validation

Run from the repository root with the local dev server stopped for the browser tests and build.

```sh
FIELDATLAS_TAVILY_LIVE=0 FIELDATLAS_ALLOW_PAID_OPENAI=0 .venv/bin/python -m pytest -q tests/test_crm.py tests/test_workspace.py tests/test_discovery.py tests/test_briefing.py tests/test_research.py
NEXT_TELEMETRY_DISABLED=1 make test-e2e
NEXT_TELEMETRY_DISABLED=1 make build
```

The automated tests use temporary SQLite files, an in-memory Keychain substitute and isolated HTTP responses. Live validation still requires administrator approval of the actual API contract, commercial field scope, read-only credential and usage limits. Verify real macOS Keychain store, replacement and deletion, server TLS, response schemas, cursor and timestamp boundaries, stage meanings, archives, repeat syncs, interrupted runs and ambiguous branch samples against administrator-provided control totals. No live CRM connectivity is assumed.
