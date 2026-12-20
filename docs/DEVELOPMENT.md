# 开发与构建

标准 CPython 3.13，Windows、macOS、glibc Linux 的 x64 或 ARM64。以下示例在 Windows 执行，其他系统将 .venv/Scripts/python.exe 换成 .venv/bin/python；JavaScript 测试需要 Node.js。使用隔离目录和虚构资料。

```powershell
python tools/fetch_wheels.py
python runtime.py install
.venv/Scripts/python.exe -m unittest discover -s tests -v
node tests/test_anchor.cjs
node tests/test_research.cjs
node --check program/static/app.js
node --check program/static/research.js
.venv/Scripts/python.exe tools/build_release.py
.venv/Scripts/python.exe tools/verify_release.py dist/ResearchWorkbench-2.0.0-rc.2-offline.zip
```

已有 wheels 时不必再次联网获取。构建只读取 release-files.json 的明确清单、虚构 examples 和锁定依赖，不读取现用 site。修改程序布局、Skill 或文档时同步清单。源码仓库不包含 wheels、.venv、dist、workbench.json、skills-local 和用户资料。

verify_release.py 从指定最终 ZIP 解压到带中文与空格的独立目录，调用其中真实安装器和工具，验证两次离线安装、保存/重启、个人记录恢复、主题/过程、阅读卡/项目关联、上下文、Skill绑定、完整备份恢复、重装保留与空白空间。--keep 可保留验收目录以便浏览器复验。机器检查不能代替真实选文交互或 Skill 的模型行为验证。

新版 space.py 管理应用生成的导航，正文和个人记录独立。record.py 保留旧目录接口用于既有测试，新版初始化使用 workbench-space.json 标识；不能用新初始化器强行接管任意非空旧目录。程序不复制到资料库中。

发布需要同一个版本号的源码、ZIP及校验和。所有检查通过后由维护者明确决定上传；自动检查只生成产物，不创建公开 Release。当前候选版未上传。
