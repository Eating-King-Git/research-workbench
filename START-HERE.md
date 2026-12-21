# 科研工作台 · Research Workbench 2.0.2

**Windows** 安装标准 CPython 3.13 后完整解压，双击“首次安装.cmd”，再双击“启动工作台.cmd”。Windows users can also run `py -3.13 runtime.py install --interactive` then `py -3.13 runtime.py start`.

**macOS / Linux** 在解压目录中运行以下命令。Use standard CPython 3.13 with venv and pip. On Linux use glibc 2.17 or newer. Choose an interpreter via WB_PYTHON if needed.

```sh
sh workbench.sh install
sh workbench.sh start
```

依赖随离线 ZIP 提供。首装可选中文或英文、空库或虚构演示库和端口。浏览器打开安装时选择的本机端口下的 `/app/desk/`，默认 http://127.0.0.1:8767/app/desk/ 。在“偏好与 AI”设置交流语言、记录语言、研究方向、保存策略及常用分类。旧阅读模块、部分提示以及示例资料保留中文。

Choose a language, an empty or fictional demo space, and a port. Open Settings & AI to set your preferred languages, study goals, categories, review depth and recording habits. The desk is bilingual. Some older reader text, messages and examples are in Chinese. For a quick trial, open Q1 in the demo, select a sentence, annotate it and preview the handoff.

## 给本机助手的安装要求 / Local agent setup

Read this file and `skills/research-flow/references/customize.md`. Check the current OS and standard CPython 3.13. Use the existing installation if configured. Ask only for missing choices. Use a new empty folder for a new library. For a non-interactive installation use `python runtime.py install --mode blank --site "NEW_FOLDER" --port 8767` from the installation directory with the correct interpreter. Demo mode is optional. Verify `info` and `check` before configuring preferences. Show the intended behavior in the user's language, save approved preferences, generate an agent project in a new directory, then verify its binding. Preserve existing configurations. Never copy a personal library into a public release.

## 使用自己的 AI / Connect an assistant

保存偏好，下载并解压个人协作项目。用助手打开里面的 ResearchProject 文件夹。Codex 可读 AGENTS.md 与 .agents/skills/research-flow，Claude Code 使用 CLAUDE.md，Gemini CLI 使用 GEMINI.md，Cursor 使用 .cursor/rules/research.mdc。也可以直接让助手读 AGENTS.md 和 SKILL.md。按助手要求授予所选安装目录和资料库访问权。项目包含本机路径和个人偏好，留在本机。

Save preferences, download the personal project and open the extracted ResearchProject folder. A file-capable assistant can read AGENTS.md and the bundled Skill. If the assistant cannot access local files, paste CHAT.md and a selected card handoff or annotation packet into your chat, then save the response in your workspace. No model keys are needed. Team mode defines roles for hosts that allow delegation.

## 迁移 / Move your workspace

Windows 先运行“停止工作台.cmd”，再运行“完整备份.cmd”。新电脑先安装，运行“恢复完整备份.cmd”恢复到新目录，再运行“配置科研空间.cmd”选择恢复目录。macOS/Linux use `sh workbench.sh stop`, `sh workbench.sh backup`, then `sh workbench.sh restore` and `sh workbench.sh setup` on the destination. Re-export the agent project after switching spaces or moving. The web JSON export covers personal notes only. For a complete migration use the full ZIP backup. Keep custom edits to exported rules separately.

## 试一试新版 / Try the demonstration

在演示库中打开“实验与证据”，选择“比较实验”。Rank-A 与 Rank-B 的四条模拟记录可以逐条复算。资料保存在本机，个人研究卡实时汇入阅读工作台的实验列表和主题关联，公开静态快照不含私人卡片。

“科研使用经验”可单独阅读。在偏好页选择想采用的做法，也可全部不选。先保存，再下载并解压协作项目，在助手中打开此项目。未自动识别时，请助手先读 AGENTS.md 和 .agents/skills/research-flow/SKILL.md。已有项目中请先比较规则，并入所需部分，切勿覆盖原项目配置。

An authorized coordinator can manage assignments, submissions, review and corrections with the task commands in the Skill. Use a permitted assistant or a manual handoff to transfer a task. No model keys, scheduler or external service are bundled. To try a paired CSV calculation, compare Rank-A with Rank-B. Field notes are optional and written in Chinese. Refresh the exported project after changing preferences.
