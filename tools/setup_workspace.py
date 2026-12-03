"""Optional local prompts; never scans drives or installs a global skill silently."""
from pathlib import Path
from datetime import datetime
import json, sys
import space, workbench


def main():
    action=sys.argv[1] if len(sys.argv)>1 else 'setup'
    if action=='backup':
        default=space.ROOT/'backups'/('research-space-'+datetime.now().strftime('%Y%m%d-%H%M%S')+'.zip')
        dest=input('完整备份保存位置（回车使用 '+str(default)+'）：').strip().strip('"') or str(default)
        result=space.backup(space.site_path(),dest)
    elif action=='restore':
        archive=input('完整备份 ZIP 路径：').strip().strip('"')
        target=input('恢复到一个不存在的新目录：').strip().strip('"')
        if not archive or not target:raise ValueError('未提供备份和恢复目录，未执行')
        result=space.restore(archive,target)
        print('已恢复到新目录。旧资料库未改变。运行“配置科研空间.cmd”可接入该目录。')
    else:
        print('建立或选择你自己的科研空间；已有资料不会被示例覆盖。')
        cfg=space.config()
        site=input('资料目录（回车使用 '+cfg['site']+'）：').strip().strip('"') or cfg['site']
        mode=input('1 空白科研空间（默认）；2 虚构演示：').strip()
        port=input('本机端口（回车使用 '+str(cfg['port'])+'）：').strip() or str(cfg['port'])
        if mode not in ('','1','2'): raise ValueError('请选择 1 或 2')
        workbench.main(['init','--site',site,'--mode','demo' if mode=='2' else 'blank','--port',port])
        if input('生成配套通用 Skill 到 skills-local（y/回车跳过）：').strip().lower()=='y':
            workbench.skill_export(space.ROOT/'skills-local/research-flow')
            print('已生成本机绑定副本；按所用 AI 助手的技能安装说明安装。需要个性化时让 AI 阅读 references/customize.md。')
        result={'status':'complete','next':'运行 启动工作台.cmd'}
    print(json.dumps(result,ensure_ascii=False,indent=2))


if __name__=='__main__':
    try:main()
    except (OSError,ValueError,RuntimeError) as e:print('未完成：'+str(e));sys.exit(1)
