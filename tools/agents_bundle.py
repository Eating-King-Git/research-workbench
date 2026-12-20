"""Render project-scoped rules and skills, with no writes to assistant home directories."""
from io import BytesIO
from pathlib import Path
from tempfile import TemporaryDirectory
from zipfile import ZipFile, ZIP_DEFLATED
import json
import re
import shutil
import space
import flow
from desk import profile_values

TEMPLATE = space.ROOT / 'skills/research-flow'
RULES = space.ROOT / 'agents'


def preferences(profile):
    return json.dumps(profile, ensure_ascii=False, indent=2).replace('`', '\\u0060')


def binding(root):
    return {'schema_version': 2, 'installation': str(space.ROOT), 'site': str(root.resolve()),
            'config': str(space.ROOT/'workbench.json'),
            'workbench_version': (space.ROOT/'VERSION.txt').read_text().strip()}


def guidance(profile):
    return '\n## Selected workflow / 已选流程\n\n'+'\n'.join('- '+line for line in flow.rules(profile))+'\n'

def populate(folder, name, profile, root):
    if not re.fullmatch(r'[a-z][a-z0-9-]{0,62}', name) or name.endswith('-') or '--' in name:
        raise ValueError('Invalid Skill name')
    shutil.copytree(TEMPLATE, folder, ignore=shutil.ignore_patterns('__pycache__', '*.pyc'))
    entry = folder/'SKILL.md'
    text = entry.read_text(encoding='utf-8').replace('name: research-flow\n', 'name: '+name+'\n', 1)
    meta=folder/'agents/openai.yaml'
    space.put(meta,meta.read_text(encoding='utf8').replace('$research-flow','$'+name))
    if profile:
        profile_values(profile)
        text+=guidance(profile)
        text += '\n## Workspace preferences / 个人偏好\n\n```json\n' + preferences(profile) + '\n```\n'
        space.put(folder/'profile.json', profile)
    space.put(entry, text)
    space.put(folder/'binding.json', binding(root))


def export_directory(destination, writer):
    dest = Path(destination).absolute()
    if dest.exists() or dest.is_symlink():
        raise ValueError('Choose a new destination / 目标已存在，请选择新目录')
    dest.parent.mkdir(parents=True, exist_ok=True)
    with TemporaryDirectory(dir=dest.parent) as tmp:
        candidate = Path(tmp)/'export'
        writer(candidate)
        if dest.exists():
            raise ValueError('Destination already exists')
        candidate.rename(dest)
    return dest


def skill_export(destination, name='research-flow', profile=None):
    data = space.read(profile) if profile else {}
    profile_values(data)
    dest = export_directory(destination, lambda p: populate(p, name, data, space.site_path()))
    return {'status':'exported', 'skill':str(dest), 'name':name, 'personalized':bool(data)}


def project(folder, root, profile):
    folder.mkdir()
    data = profile_values(profile)
    populate(folder/'.agents/skills/research-flow', 'research-flow', data, root)
    rules = (RULES/'AGENTS.md').read_text(encoding='utf-8')
    rules += '\n## Local binding / 当前空间\n\n```json\n' + preferences(binding(root)) + '\n```\n'
    rules += '\n## Preferences / 偏好\n\n```json\n' + preferences(data) + '\n```\n'
    rules+=guidance(data)
    for path in ('AGENTS.md','CLAUDE.md','GEMINI.md'):
        space.put(folder/path, rules)
    space.put(folder/'.cursor/rules/research.mdc',
              '---\ndescription: Research Workbench collaboration\nalwaysApply: true\n---\n' + rules)
    space.put(folder/'profile.json', data)
    intro = (RULES/'CHAT.md').read_text(encoding='utf-8')
    space.put(folder/'CHAT.md', intro + guidance(data) + '\n```json\n' + preferences(data) + '\n```\n')


def archive(root, profile):
    output = BytesIO()
    with TemporaryDirectory() as tmp:
        dest = Path(tmp)/'ResearchProject'
        project(dest, root, profile)
        with ZipFile(output,'w',ZIP_DEFLATED) as z:
            for path in dest.rglob('*'):
                if path.is_file():
                    z.write(path, path.relative_to(tmp).as_posix())
    return output.getvalue()
