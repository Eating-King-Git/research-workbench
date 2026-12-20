# 工作台接口（2.0）

以下 `PY` 表示绑定安装目录的 Windows `.venv/Scripts/python.exe` 或 macOS/Linux `.venv/bin/python`，`WB` 表示该目录 `tools/workbench.py`。由助手执行，不要求用户填写技术清单。命令路径含空格时正确引用；不使用个人硬编码路径。

## 读取与选题

`PY WB info` 返回资料库和端口。`PY WB check` 检查基础结构和关联，不写入。
`PY WB context --topic <id> --keywords <词> --max-chars 4000` 按需读取主题；同时检查 `.publish/process/<id>.json` 的接续状态。无匹配段落不表示没有过程记录。

## 发布

准备 UTF-8 正文与以下 JSON 清单。body 相对于清单目录，target 相对于资料库。已有 target 必须读取当前 SHA256；只有新文件使用 null。来源字符串不是事实核验。

```json
{
  "topic_id": "method-comparison",
  "title": "方法比较",
  "body": "body.md",
  "target": "02_个人科研梳理/方法比较.md",
  "sources": ["本次用户讨论，标注日期；没有可用聊天链接"],
  "expected_sha256": null,
  "state": {
    "question": "需要回答的问题",
    "conclusions": "已确认认识；尚未确认时明确写出",
    "unknowns": "待核查事项",
    "next_step": "下一步判断",
    "evidence": "依据位置",
    "authorization": "当前明确范围，不由旧文件推导新授权"
  }
}
```

state 每项最多400字。重要数字回查原证据。正文中的本地链接必须在资料库内已存在；链接 Markdown 时对应 HTML 需已经发布，附件不能引用磁盘外部路径。

- 新建或更新主题：`PY WB record --input <清单>`。
- 仅过程：加 `--process`。父主题必须存在，target 固定为 `01_工作接续/过程记录_<id>.md`，不修改主题正文和主题状态。
- 独立资料、阅读卡或项目方案：加 `--document`，不能覆盖已登记主题。
- 预检：加 `--dry-run`。版本冲突时重新读取差异，不强行填写新哈希覆盖他人修改。

程序返回 complete 才表示正文和入口均完成；incomplete 表示可能正文已写、入口未同步。收据中的 scope=document-publication-only、library_registration=not-checked 明确表示这不等于论文入库完成。论文归档还须按 [文献归档检查](library-check.md) 核对。核对收据，再用 `PY WB sync` 修复生成入口，不能盲目重发旧正文。新版生成入口由程序维护，用户文章放到正文目录。

读取返回的确切 HTTP 阅读页，核对正文和批注组件；首次模板、组件改变或异常需真实选文检查。程序不能证明研究事实和写作质量。大幅改文后旧批注可能需要重新定位。

## 收录与关联

仅网页收录论文不会下载原文。用户授权整理指定资料后，保留原文件；复制所需 PDF/附件到资料库 `04_材料索引/附件/`，不要全盘扫描。用 --document 发布阅读卡或资料说明，以站内相对链接引用附件；不要将受版权限制的全文纳入开源示例。

关联已有正文：读取 `01_工作接续/研究关联.json` 的 SHA256，再运行
`PY WB link --path <正文相对路径.md> --topic <id> --expected-sha256 <sha>`。
程序维护 `documents: [{path, topic_ids}]` 字段，不能写成 document_topics。

让发布的阅读卡出现在文献库：准备 paper.json（title、url、card_path 必填，其余可用 name、year、venue、version、directions、problem；year 为字符串），card_path 为 `05_文献阅读/` 下已发布的 Markdown。读取 `05_文献阅读/文献元数据.json` 的 SHA256，调用 `PY WB paper --input <paper.json> --expected-sha256 <sha>`，然后 link 到主题。相同网址规范化为同一论文ID；更新已有基础条目仍需版本核对。已通过网页收录的同网址条目会拒绝重复，不静默删除个人记录。

项目可以在工作台“项目→新建/编辑”操作。助手调用 API 时，先 GET `/api/bootstrap`（不输出 token）和 `/api/records/project/<id>`，再 PUT data 与 expected_revision/expected_hash，头部 X-Workbench-Token。项目 data 字段：title、owner、goal、requirements、plan、progress、decisions、deliverables、next_step、status、topic_ids、document_paths；状态为待明确/进行中/暂停/已完成。先发布独立方案，再关联其相对路径，不为关联编造研究主题。

## 备份与迁移

网页导出只备份个人记录。完整资料库：停止该实例后 `PY WB backup --output <资料库外新ZIP>`。恢复：`PY WB restore --archive <ZIP> --target <不存在的新目录>`；再 `PY WB init --site <新目录> --port <空闲端口>` 接入。不覆盖旧库。备份包括私人资料，不能提交到公共仓库。
