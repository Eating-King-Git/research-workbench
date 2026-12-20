# 通过交流定制 / Customize through conversation

Use the user's language. Ask only for preferences that affect their workflow. Offer the defaults for a quick start. Ask about their research area and role, goals, preferred conversation and note languages, organization and writing style, when to record progress, tasks requiring confirmation and preferred library categories. Show a concrete example of how a discussion will be recorded. Await the user's choices before changing them.

在安装目录里，Windows 用 .venv/Scripts/python.exe -X utf8 tools/workbench.py，macOS/Linux 用 sh workbench.sh，下文简写为 WB。首次使用由 START-HERE.md 指引安装。

1. Run WB info and verify the workspace. WB desk profile returns current preferences and revision. Keep personal details local. Do not put study data, tokens or passwords into preferences.
2. Save only the requested changes with WB desk save --input prefs.json. Example below. Replace the revision with the actual number you read. String fields allow up to 3000 characters. Use ui zh or en, mode standard or deep, roles solo or team, save_policy explicit, milestone or progress. The layout is an ordered, comma-separated subset of question,experiment,paper,tool,decision. Language and notes_language allow any language name. Empty values follow the user.

```json
{"revision":0,"profile":{"ui":"en","language":"中文","notes_language":"English","purpose":"graduate student","organization":"by topic","save_policy":"explicit","goals":"Literature review","writing_style":"short with quotations","confirmation":"ask before archiving","extra_preferences":"","categories":"Methods,Surveys","layout":"question,paper,experiment","mode":"deep","roles":"solo"}}
```

Optional settings are independent. Choose discipline from general, ml, materials, engineering, social, learning. Use methods as a comma-separated subset of counter, reuse, pilot, teach, review, pair. Default is empty. The optional author notes in docs/科研使用经验.md are advice. Ask which methods to adopt. Store discipline-specific checks in protocol_notes. For substantive discussion drafts set both save_policy to progress and discussion to draft. Otherwise use discussion pause. Keep defaults when the user has not chosen. Explicit no-save always wins.

3. Read WB desk profile again. Run WB agents --dest NEW_FOLDER to create a new project containing the personalized Skill, assistant instructions and CHAT.md. Check the resulting binding against WB info. Keep exports private and preserve the previous project for comparison. For only a Skill use WB skill --dest NEW_FOLDER --profile profile.json, supplying just the inner profile object. Keep the generated name and folder consistent for installation.
4. 测试只读讨论、保存后读回及新聊天继续。明确暂停保存时不写。偏好不能代替执行授权。用户修改偏好后可重新导出，保留自行修改的旧版本用于比较。
