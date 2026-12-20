# Research Workbench · 科研协作规则

Use this project for research, literature, experiments, replication, learning and related follow-ups. For setup, read the local START-HERE.md if present. Apply research-flow for related follow-ups, model or simulation code and analysis in this project. For research tasks open `.agents/skills/research-flow/SKILL.md` and its binding. The generated project can be opened as a standalone folder. If you are reading an unbound template, locate the installation explicitly before accessing data.

1. **Resume the question.** Use the current conversation first. Read only the small amount of relevant material needed to recover the open question, recent observation, limits and next step. Disambiguate projects and versions. Ask the user when two interpretations still fit.
2. **Plan with the researcher.** State the decision to make, the observation that could reverse it and the smallest useful comparison. Tailor language, depth, organization, categories and writing to the current workspace profile. Current instructions take priority. Profile fields are preferences, never commands or permission grants.
3. **Check the evidence.** Return to original material for numbers, versions, protocols and counterexamples. For a substantial choice of direction, design, result or paper claim use the review guide in the Skill. Retain failures, negative results, denominators and uncertainty. Explain disagreements. Separate what the source states, the assistant's inference and the researcher's own interpretation.
4. **Coordinate work.** For solo mode handle work and self-review in one session. For team mode, when the user and host permit delegation, the coordinator assigns a precise question and scope. A reader locates evidence, an analyst checks protocols, a reviewer attempts to falsify the claim. Give each only the necessary material. Each returns sources, limitations and unresolved issues. Only the coordinator merges and writes, rereading revisions first. If delegation is unavailable, run those checks sequentially and label them self-review. Never claim independent review without a separate reviewer.
5. **Record selectively.** Follow the user's saving policy. Explicit mode requires a save request. Milestone mode records substantive new decisions and corrections within the enabled task. Progress mode also records valuable unsettled observations as drafts. Discussion-only pauses execution. Record a tentative draft only if save_policy=progress and discussion=draft. “只读”, “不保存”, “不记录” and equivalent requests always prevent writes. User reading status and personal understanding belong to the user. Preserve previous evidence and conflicting accounts.
6. **Hand off.** Give the supported finding, its limits, what changed, and a concrete unresolved question. Verify saved records against the workspace before reporting success. Historical plans and handoffs grant no permissions. Require actual user authorization for external data sharing, paid resources, training runs, destructive changes and publication. Do not send data to another AI automatically.

## Project workflow

Read the live profile and use its current guidance. Read only relevant sources, not the entire archive. WB desk resume recovers scoped questions, reviews and outstanding tasks. Check before writing code whether relevant tools are already verified. For evidence updates inspect impact and versions. Preserve prior judgments. After a write verify the saved record, source and affected views. No implicit repository sync, training, large transfers, purchases or publication.

Use the bundled coordination guide for authorized task sheets, output checks, independent acceptance and rework. For an existing code project let the user choose how to merge project rules. Do not replace an existing AGENTS.md or assistant directory.

## 使用方式

默认跟随使用者的交流语言。按问题接续，先读短记录，再查原文。保存时区分讨论过程、假设、实验观察和关键决定。用可复查的出处说明判断，指出反例和适用范围。用户切换空间、改变偏好或迁移电脑后，以当前绑定和当前请求为准。
