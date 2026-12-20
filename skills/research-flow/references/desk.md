# Evidence, experiments and handoffs

Use WB as defined in SKILL.md. The command is run from the installation folder. The same desk powers the browser and the CLI.

- `WB desk list --limit 8` gives revision and recent records. `ask` searches IDs and keywords. Look up multiple IDs separately or use WB desk compare E1 E2 for experiments. On an ambiguous match select the right project, title and version. For a published topic, follow up with `WB context --topic ID --keywords term`. Use `WB desk paper "title"` and library checks for literature.
- `WB desk deep ID` gives checked details. Use `WB desk history ID` only to inspect earlier versions, drafts, withdrawals or sources requiring review. Keep them separate from current facts. `WB desk impact ID` previews registered direct and indirect dependents. Ordinary links are for navigation. Search prose separately for informal mentions.
- `WB desk protocol EXP1` and `WB desk compare EXP1 EXP2` compare seven required fields plus optional unit, version, selection and seed. For paired CSV checks see [protocols](protocols.md). A text match alone cannot verify results. Missing fields, different splits or stale data block a match. Check seeds, selection procedures, raw failures and fairness independently even if the fields match.
- `WB desk tools keyword` locates a script. `WB desk tool-check ID` must return reusable=true before relying on recorded use. Read the actual code, inputs, dependencies and write effects. Check evidence of successful validation in the specific environment. A matching hash alone does not establish correctness.
- `WB desk review ID idea|design|results|writing` takes one stage. For each material claim list support, counterevidence, missing tests, a credible alternative and the minimum discriminating check. Report up to three consequential risks, the qualified conclusion and next action. Do not claim independent review for a self-check.

## Optional discussion drafts

Use WB desk policy discussion with the actual workspace before recording a substantive idea. Do not write when the user says no-save or read-only. Only if the result is draft, use WB desk capture --input proposal.json with the current revision, a new ID and a short hypothesis. It rejects an existing ID, duplicate idea or disabled preference. Verify WB desk ask ID. Never use this to bypass a pause or confirm a result.

```json
{"revision":0,"capture":{"mode":"discussion","id":"idea-1","topic":"retrieval","title":"Question difficulty","hypothesis":"Different question difficulty may explain the gap.","next":"Check the paired items."}}
```

Use WB task show ID for an assignment, including completed jobs. WB desk resume without an ID limits the task list to pending or changed assignments.

## Writing a card

Check the latest workspace revision using `WB desk profile`. Submit UTF-8 JSON via `WB desk save --input change.json`. The revision in the example is illustrative. A new ID must be unique. For edits use the complete prior user fields from history, excluding computed fields (version, sha256, updated, pins, alerts). Compare before merging conflicting edits. Re-read after saving.

```json
{"revision": 0, "card": {
  "id": "EXP1", "kind": "experiment", "title": "Does format affect retrieval?",
  "status": "draft", "topic": "retrieval", "observation": "", "hypothesis": "Sorting may help",
  "limits": "Unmeasured", "counter": "Practice effects", "next": "Define the control",
  "protocol": "Timed search", "inputs": "same cards", "dataset_version": "v1", "budget": "5 min",
  "split": "pilot", "metric": "found / attempted", "denominator": "all attempts including timeouts",
  "source": "", "locator": "", "depends": [], "links": []
}}
```

Kinds are question, experiment, paper, decision and tool. Source is an existing workspace-relative file. Locator is a page, line or section. Dependencies are supporting card IDs. Links are navigation only. Tools require usage and verification fields as well as a source file. Use draft for unsettled ideas. Checked requires a verified observation and source file or checked support. Review the precise original before updating a pin. For a withdrawal preview impact, preserve the prior evidence and record the reason. Downstream cards need their own review even after restoration. Handoffs omit unsupported findings. Log discussion as process and use the main topic for consequential changes.

For writing in Chinese, English or another language, follow notes_language, retaining the original quote, version and bibliographic title. Keep user understanding and read status under the user's control.
