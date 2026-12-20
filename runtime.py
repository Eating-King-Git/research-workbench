"""Install and run an independent local instance without modifying the examples."""
from pathlib import Path
import argparse, hashlib, json, os, shutil, struct, subprocess, sys, sysconfig, webbrowser

ROOT = Path(__file__).resolve().parent
PYTHON = ROOT / ('.venv/Scripts/python.exe' if os.name == 'nt' else '.venv/bin/python')
sys.path.insert(0, str(ROOT / 'tools'))
import space

def run(args):
    subprocess.run([str(x) for x in args], check=True, cwd=ROOT)

def prepare_site():
    cfg = space.config()
    site = space.site_path(cfg)
    if not site.exists() or not (site / space.MARKER).exists():
        run([PYTHON, ROOT / 'tools/workbench.py', 'init', '--site', site, '--mode', cfg['mode'], '--port', cfg['port']])
    return site

def main():
    parser = argparse.ArgumentParser()
    parser.add_argument('action', choices=['install', 'start', 'stop'])
    parser.add_argument('--site', help='新资料库目录；已有新版资料库可直接接入')
    parser.add_argument('--mode', choices=['blank', 'demo'])
    parser.add_argument('--port', type=int)
    parser.add_argument('--interactive', action='store_true')
    args = parser.parse_args()
    if (sys.platform not in ('win32', 'darwin', 'linux') or sys.implementation.name != 'cpython' or sys.version_info[:2] != (3, 13)
            or struct.calcsize('P') != 8 or sysconfig.get_config_var('Py_GIL_DISABLED')):
        raise RuntimeError('Use standard CPython 3.13 (x64 or arm64) on Windows, macOS or Linux with venv and pip.')
    if args.action == 'install':
        lock = json.loads((ROOT / 'dependencies.lock.json').read_text(encoding='utf-8'))
        for wheel in lock['wheels']:
            path = ROOT / 'wheels' / wheel['filename']
            if not path.is_file():
                raise RuntimeError('Offline wheels missing. For a source checkout, first run: python tools/fetch_wheels.py')
            if hashlib.sha256(path.read_bytes()).hexdigest() != wheel['sha256']:
                raise RuntimeError('Offline wheel checksum mismatch: ' + wheel['filename'])
        run([sys.executable, '-m', 'venv', ROOT / '.venv'])
        if not PYTHON.exists():
            raise RuntimeError('Please install Python 3.13 with venv support.')
        run([PYTHON, '-m', 'pip', '--disable-pip-version-check', 'install', '--no-index',
             '--require-hashes', '--only-binary=:all:', '--find-links', ROOT / 'wheels', '-r', ROOT / 'program/requirements.lock.txt'])
        run([PYTHON, '-m', 'pip', 'check'])
        run([PYTHON, ROOT / 'tools/build_snapshot.py'])
        if args.interactive and not os.environ.get('WORKBENCH_NO_PAUSE') and not (ROOT/'workbench.json').exists():
            run([PYTHON, ROOT/'tools/setup_workspace.py'])
        if args.site or args.mode or args.port:
            cfg = space.config()
            run([PYTHON, ROOT/'tools/workbench.py', 'init', '--site', args.site or cfg['site'],
                 '--mode', args.mode or cfg['mode'], '--port', args.port or cfg['port']])
        prepare_site()
        # Repair older catalogs on upgrade even when no new manifest is published.
        run([PYTHON, ROOT / 'tools/workbench.py', 'sync'])
        print('Offline installation complete. Run the start script.')
        return
    if not PYTHON.exists():
        raise RuntimeError('Run the first-install script before starting.')
    port = args.port or int(os.environ.get('WORKBENCH_PORT', str(space.config()['port'])))
    if not 1024 <= port <= 65535:
        raise ValueError('WORKBENCH_PORT must be between 1024 and 65535.')
    site = space.site_path()
    if args.action == 'start': site = prepare_site()
    endpoint = site / '07_个人记录/.runtime/endpoint.json'
    if args.action == 'stop' and endpoint.exists() and not args.port and not os.environ.get('WORKBENCH_PORT'):
        port = space.read(endpoint)['port']
    command = [PYTHON, ROOT / 'program/launcher.py', '--root', site, '--port', str(port)]
    if args.action == 'stop':
        command.append('--stop')
    run(command)
    if args.action == 'start':
        endpoint.parent.mkdir(parents=True, exist_ok=True)
        endpoint.write_text(json.dumps({'port':port}), encoding='utf-8')
    if args.action == 'start' and not os.environ.get('WORKBENCH_NO_BROWSER'):
        webbrowser.open(f'http://127.0.0.1:{port}/app/desk/')

if __name__ == '__main__':
    main()
