"""Optional local prompts; never scans drives or installs a global skill silently."""
from pathlib import Path
from datetime import datetime
import json, sys
import space, workbench


def main():
    action=sys.argv[1] if len(sys.argv)>1 else 'setup'
    from desk import read, update
    cfg = space.config()
    root = space.site_path(cfg)
    ui = read(root)['profile']['ui'] if root.exists() else 'zh'
    if action == 'setup':
        choice = input('界面语言 / Language [1 中文, 2 English] (' + ui + '): ').strip()
        if choice not in ('','1','2'):
            raise ValueError('1 / 2')
        ui = {'1':'zh', '2':'en'}.get(choice, ui)
    def tr(zh,en):
        return en if ui == 'en' else zh
    if action=='backup':
        default=space.ROOT/'backups'/('research-space-'+datetime.now().strftime('%Y%m%d-%H%M%S')+'.zip')
        dest=input(tr('完整备份保存位置','Full backup path')+' ['+str(default)+']: ').strip().strip('"') or str(default)
        result=space.backup(space.site_path(),dest)
    elif action=='restore':
        archive=input(tr('备份文件：','Backup ZIP: ')).strip().strip('"')
        target=input(tr('恢复到新目录：','New destination: ')).strip().strip('"')
        if not archive or not target:raise ValueError('未提供备份和恢复目录，未执行')
        result=space.restore(archive,target)
        print(tr('已恢复到新目录，请重新配置科研空间。','Restored. Run setup to select this space.'))
    else:
        site=input(tr('资料目录','Workspace folder')+' ['+cfg['site']+']: ').strip().strip('"') or cfg['site']
        mode=input(tr('1 空白科研空间（默认），2 虚构演示：','1 Empty (default), 2 Fictional demo: ')).strip()
        port=input(tr('本机端口','Local port')+' ['+str(cfg['port'])+']: ').strip() or str(cfg['port'])
        if mode not in ('','1','2'): raise ValueError('1 / 2')
        workbench.main(['init','--site',site,'--mode','demo' if mode=='2' else 'blank','--port',port])
        root=space.site_path()
        current=read(root)
        if choice and ui!=current['profile']['ui']:
            update(root, {'revision':current['revision'], 'profile':{'ui':ui}})
        result={'status':'complete','next':tr('启动工作台，打开“偏好与 AI”。','Start the workbench and open Settings & AI.')}
    print(json.dumps(result,ensure_ascii=False,indent=2))


if __name__=='__main__':
    try:main()
    except (OSError,ValueError,RuntimeError) as e:print('未完成：'+str(e));sys.exit(1)
