# Local assignments and independent review

Use the workbench command prefix WB in SKILL.md. All commands operate in the bound installation. Use a new task ID for each scope. Review the original source with the user when scope or authority is unclear. No command here sends messages or calls another model. Delegate only through a permitted host with explicit authority and a suitable boundary. For a solo session, perform a self-check without representing it as independent.

## Example assignment

After authorization, the coordinator uses WB task assign --input assignment.json. The following example assumes the files and folders are prepared inside the library. A task records limits. Enforce permissions separately in the chosen host.

```json
{"id":"T1","goal":"Recompute the pilot rate","owner":"lead","worker":"analyst","model":"chosen local assistant","inputs":["03_证据归档/Rank-A.csv"],"outputs":["03_证据归档/T1-check.md"],"boundary":"Read only the named CSV. Write only the specified new report. No external transfer.","limits":"One local calculation. No training.","criteria":["count","rate"]}
```

Use WB task brief T1 to prepare the scoped worker handoff. Use WB task show T1 for the local full history. Choose new output paths for new assignments. Give the worker only the assigned material and boundary. Do not forward local bindings, the full library or personal preferences. If a missing input or budget would change the outcome, return a blocked receipt and say what is needed.

## Submission and decision

The worker provides a report and the receipt below. The coordinator checks that evidence exists, then registers it with WB task submit --input submission.json. Use the revision just read. Report the actual model or unknown, never guess. Record commands, exit status, file references, limitations and results. Use FAIL or NOT_RUN for missing checks. Set blocked to true when no artifact can be produced.

```json
{"id":"T1","revision":1,"worker":"analyst","model_observed":"unknown","checks":"List the actual command, exit code and output locator here","results":{"count":"PASS","rate":"PASS"},"limits":"Four fictional rows only"}
```

A different reviewer rereads the files, reproduces the relevant checks, then returns a decision. The coordinator registers it with WB task review --input review.json. The program checks distinct labels and file versions. It cannot authenticate a human or establish genuine independence.

```json
{"id":"T1","revision":2,"reviewer":"reviewer","decision":"rework","reason":"Include timeouts in the denominator."}
```

For acceptance use decision accept and add verification describing the separate check. Rework updates the task revision. Preserve prior artifacts before another submission. After two external corrections, an unresolved review escalates to the coordinator. If inputs changed, create a new assignment and keep the original record. Check WB task show and versions_match before citing an outcome. Acceptance grants no publication permission.
