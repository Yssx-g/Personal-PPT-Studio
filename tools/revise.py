"""Append-only local revisions of native semantic/layout projects."""
import argparse
import hashlib
import json
from pathlib import Path
import re
import shutil
import subprocess
import sys
import tempfile
import uuid

from schema_check import check_data, finite, unique_object

ROOT = Path(__file__).resolve().parents[1]
LAYERS = {"content", "layout", "assets"}
# Compile only dirty pages. Rehydrate image paths only for the PPTX backend.
BUILD = """
const fs=require('fs'), path=require('path');
const {compile}=require('./engine/compile.cjs'), svg=require('./engine/svg.cjs');
const [base,out]=process.argv.slice(1);
const read=f=>JSON.parse(fs.readFileSync(f,'utf8'));
const {dirty,theme,previous}=JSON.parse(fs.readFileSync(0,'utf8'));
const doc=read(base+'/semantic.json'), layout=read(base+'/layout.json');
const changed=s=>dirty.includes(s.id);
const scene=compile({...doc,slides:doc.slides.filter(changed)},
  {slides:layout.slides.filter(changed)},theme,base);
const byId=new Map(scene.slides.map(s=>[s.id,s]));
for(const page of scene.slides)
  fs.writeFileSync(out+'/svg/'+page.id+'.svg',svg(page,scene.font));
if(previous) for(const page of read(previous+'/scene.json').slides){
  if(changed(page)) continue;
  for(const e of page.elements) if(e.src) e.src=path.resolve(base,e.src);
  byId.set(page.id,page);
  const file='/svg/'+page.id+'.svg';
  fs.copyFileSync(previous+file,out+file);
}
scene.slides=doc.slides.map(s=>byId.get(s.id));
fs.writeFileSync(out+'/scene.json',JSON.stringify(scene,(k,v)=>k==='src'?path.relative(base,v):v,2));
require('./engine/pptx.cjs')(scene,out+'/deck.pptx').catch(e=>{console.error(e);process.exitCode=1});
"""


def require(condition, message):
    if not condition:
        raise ValueError(message)


def read(path):
    return json.loads(path.read_text('utf8'), object_pairs_hook=unique_object,
                      parse_float=finite, parse_constant=finite)


def write(path, value):
    path.write_text(json.dumps(value, ensure_ascii=False, indent=2) + '\n', 'utf8')


def digest(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def inventory(folder):
    hashes = {}
    for path in folder.rglob('*'):
        require(not path.is_symlink(), f'不支持符号链接 {path}')
        if path.is_file() and path not in (folder / 'manifest.json', folder / 'manifest.sha256'):
            hashes[path.relative_to(folder).as_posix()] = digest(path)
    return hashes


def checked(folder):
    folder = Path(folder)
    require(not folder.is_symlink(), '版本目录不能是链接')
    actual = inventory(folder)
    seal = folder / 'manifest.sha256'
    require(seal.is_file() and digest(folder / 'manifest.json') == seal.read_text('ascii').strip(),
            '检测到手工改动 manifest.json 或摘要缺失')
    manifest = read(folder / 'manifest.json')
    expected = manifest['files']
    changed = sorted(k for k in actual.keys() | expected.keys() if actual.get(k) != expected.get(k))
    require(not changed, f'检测到手工改动，请另存后检查 {changed}')
    if re.fullmatch(r'v[0-9]{4,}', folder.name):
        number = int(folder.name[1:])
        parent = f'v{number-1:04d}' if number > 1 else None
        require(manifest.get('parent') == parent, '版本与目录不匹配')
        if number > 1 and 'history_id' in manifest:
            require(manifest['history_id'] == history_id(folder.parent), '版本来自其他历史')
    manifest.setdefault('order', list(manifest['pages']))
    require(manifest['order'] == list(manifest['pages']), '版本页序不一致')
    return manifest


def local(root, name):
    require(isinstance(name, str) and name and Path(name).as_posix() == name
            and not Path(name).is_absolute() and '..' not in Path(name).parts
            and name not in {'.', 'semantic.json', 'layout.json'}, f'文件路径无效 {name}')
    file = root / name
    require(file.resolve().is_relative_to(root.resolve()), f'超出项目 {name}')
    return file


def by_id(items, key):
    for item in items:
        if item['id'] == key:
            return item
    raise ValueError(f'找不到 ID {key}')


def edit(doc, layout, operation, locks):
    require(isinstance(operation, dict), '补丁操作应为对象')
    sid = operation['slide']
    layer, = operation.keys() - {'slide', 'id'}
    require(layer in LAYERS and layer not in locks.get(sid, []), f'{sid} {layer} 已锁定或无效')
    fields = operation[layer]
    require(isinstance(fields, dict) and fields, '补丁字段应为非空对象')
    page = by_id((layout if layer == 'layout' else doc)['slides'], sid)
    if 'id' in operation:
        target = by_id(page['regions' if layer == 'layout' else 'blocks'], operation['id'])
        if layer == 'assets':
            require(set(fields) == {'src'} and target['type'] == 'image', '素材仅支持图片路径')
        else:
            require(not fields.keys() & {'id', 'type', 'src'}, '不能更改 ID、类型或绕过素材锁')
    else:
        require(layer == 'content' and fields.keys() <= {'notes', 'title'}, '需要元素 ID')
        target = page
    target.update(fields)


def load_style(theme, theme_file):
    require(re.fullmatch('[a-z][a-z0-9_-]*', theme), '主题无效')
    style = read(theme_file or ROOT / 'themes' / (theme + '.json'))
    reference = read(ROOT / 'themes/academic.json')
    require(isinstance(style, dict) and style.keys() == reference.keys(), '主题字段错误')
    require(isinstance(style['font'], str) and re.fullmatch(r"[\w .()-]+", style['font'])
            and style['font'].strip(), '字体名称无效')
    for key in ('bg', 'ink', 'muted', 'accent'):
        require(isinstance(style[key], str) and re.fullmatch('#[a-fA-F0-9]{6}', style[key]),
                f'无效主题颜色 {key}')
    sizes = style['sizes']
    require(isinstance(sizes, dict) and sizes.keys() == reference['sizes'].keys()
            and all(type(n) in (int, float) and n > 0 for n in sizes.values()), '字号无效')
    return style


def generate(folder, previous, project, patch, theme, sources, render, theme_file=None):
    old = checked(previous) if previous else {}
    if previous:
        project = previous / 'project'
        theme, sources = old['theme'], old['sources']
        if (previous / 'theme.json').is_file():
            theme_file = previous / 'theme.json'
    elif theme_file:
        theme = 'custom'
    locks = old.get('locks', {})
    if isinstance(patch, dict):
        require('files' not in patch, '内存补丁不支持文件替换')
        data = patch
    else:
        data = read(patch) if patch else {}
    require(isinstance(data, dict) and data.keys() <= {'edits', 'locks', 'files', 'order'}, '未知补丁字段')
    doc, layout = (read(project / (kind + '.json')) for kind in ('semantic', 'layout'))
    require(isinstance(data.get('edits', []), list), 'edits 应为数组')
    for operation in data.get('edits', []):
        edit(doc, layout, operation, locks)
    base, out = folder / 'project', folder / 'dist'
    base.mkdir()
    (out / 'svg').mkdir(parents=True)
    for kind, value in [('semantic', doc), ('layout', layout)]:
        check_data(kind, value)

    ids = {s['id'] for s in doc['slides']}
    require(len(ids) == len(doc['slides']) == len(layout['slides']), '不能有重复页 ID')
    require(ids == {s['id'] for s in layout['slides']}, '布局与内容页 ID 不一致')
    require(isinstance(sources, dict) and sources.keys() <= ids, '来源页无效')
    order = data.get('order', [s['id'] for s in doc['slides']])
    require(isinstance(order, list) and all(isinstance(s, str) for s in order)
            and len(order) == len(ids) and set(order) == ids, 'order 需完整且不重复的页 ID 数组')
    for kind, value in [('semantic', doc), ('layout', layout)]:
        pages_by_id = {s['id']: s for s in value['slides']}
        value['slides'] = [pages_by_id[sid] for sid in order]
        write(base / (kind + '.json'), value)
    style = load_style(theme, theme_file)
    write(folder / 'theme.json', style)
    engine = [digest(p) for p in sorted((ROOT / 'engine').glob('*.cjs'))]
    engine.extend([digest(Path(__file__)), digest(ROOT / 'package-lock.json')])
    replacements = data.get('files', {})
    require(isinstance(replacements, dict), 'files 应为对象')
    copied, pages, dirty = {}, {}, []
    for page in doc['slides']:
        sid = page['id']
        deps = sources.get(sid, [])
        require(isinstance(deps, list), '来源必须为路径数组')
        images = [b['src'] for b in page['blocks'] if b['type'] == 'image']
        for name in images + deps:
            dest = local(base, name)
            if name not in copied:
                src = local(patch.parent, replacements[name]) if name in replacements else local(project, name)
                dest.parent.mkdir(parents=True, exist_ok=True)
                shutil.copyfile(src, dest)
                copied[name] = digest(dest)
            if name in replacements:
                for layer, paths in [('assets', images), ('content', deps)]:
                    require(name not in paths or layer not in locks.get(sid, []),
                            f'{sid} {layer} 已锁定 {name}')
        files = {k: copied[k] for k in images + deps}
        payload = [engine, style, page, by_id(layout['slides'], sid), files]
        key = hashlib.sha256(json.dumps(payload, sort_keys=True).encode()).hexdigest()
        pages[sid] = key
        if old.get('pages', {}).get(sid) != key:
            dirty.append(sid)
    require(replacements.keys() <= copied.keys(), '替换文件未被引用')
    updates = data.get('locks', {})
    require(isinstance(updates, dict) and updates.keys() <= ids, '锁定页无效')
    for sid, layers in updates.items():
        require(isinstance(layers, list) and set(layers) <= LAYERS, '锁定范围无效')
        locks[sid] = layers
    params = dict(dirty=dirty, theme=style, previous=str(previous / 'dist') if previous else None)
    subprocess.run(['node', '-e', BUILD, base, out], cwd=ROOT, check=True,
                   input=json.dumps(params), text=True)
    check_data('scene', read(out / 'scene.json'))
    subprocess.run([sys.executable, ROOT / 'tools/verify.py', out] + (['--render'] if render else []),
                   check=True)
    subprocess.run(['node', '-e', "const dist=process.argv[1];"
                    "require('./engine/html.cjs')(require(dist+'/scene.json'),dist)", out],
                   cwd=ROOT, check=True)
    if previous:
        checked(previous)
    return dict(theme=theme, order=order, sources=sources, locks=locks, pages=pages, dirty=dirty,
                reused=[sid for sid in order if sid not in dirty], files=inventory(folder))


def history_id(history):
    first = history / 'v0001' / 'manifest.json'
    return read(first).get('history_id') or digest(first)


def latest(history):
    versions = sorted((int(p.name[1:]), p) for p in Path(history).resolve().iterdir()
                      if re.fullmatch(r'v[0-9]{4,}', p.name))
    require(versions, '未初始化')
    number, version = versions[-1]
    require(number == len(versions) and all(p.name == f'v{i:04d}' and p.is_dir() and not p.is_symlink()
            for i, (_, p) in enumerate(versions, 1)), '历史目录不连续或无效')
    return version


def initialize(history, project, *, theme='academic', theme_file=None, sources=None, render=False):
    return run(argparse.Namespace(command='init', history=Path(history), project=Path(project),
                                  theme=theme, theme_file=Path(theme_file) if theme_file else None,
                                  sources=Path(sources) if sources else None, render=render))


def apply_patch(history, patch_dict, *, expected, render=False):
    require(isinstance(patch_dict, dict) and isinstance(expected, str), '需要补丁对象与基础版本号')
    return run(argparse.Namespace(command='apply', history=Path(history), patch=patch_dict,
                                  expected=expected, render=render))


def restore(history, version, *, expected):
    require(isinstance(expected, str) and isinstance(version, str) and version, '需要版本号')
    return run(argparse.Namespace(command='restore', history=Path(history), version=version,
                                  expected=expected))


def run(args):
    history = args.history.resolve()
    if args.command == 'init':
        history.mkdir(parents=True, exist_ok=True)
        require(not any(history.iterdir()), '历史目录非空')
        number, previous = 0, None
    else:
        previous = latest(history)
        number = int(previous.name[1:])
        expected = getattr(args, 'expected', None)
        require(expected is None or expected == previous.name, f'版本冲突，当前版本为 {previous.name}')
    if args.command in ('check', 'restore'):
        version = args.version or previous.name
        require(re.fullmatch(r'v[0-9]{4,}', version), '版本号无效')
        source = history / version
        manifest = checked(source)
        if args.command == 'check':
            return source
    target = history / f'v{number+1:04d}'
    with tempfile.TemporaryDirectory(dir=history) as tmp:
        folder = Path(tmp) / 'revision'
        if args.command == 'restore':
            shutil.copytree(source, folder)
            checked(folder)
            manifest.update(restored=version, dirty=[], reused=list(manifest['pages']))
        else:
            folder.mkdir()
            init = args.command == 'init'
            manifest = generate(folder, previous, args.project if init else None,
                                None if init else args.patch, args.theme if init else None,
                                read(args.sources) if init and args.sources else {}, args.render,
                                getattr(args, 'theme_file', None))
        manifest['history_id'] = history_id(history) if previous else uuid.uuid4().hex
        manifest['parent'] = previous.name if previous else None
        write(folder / 'manifest.json', manifest)
        (folder / 'manifest.sha256').write_text(digest(folder / 'manifest.json') + '\n', 'ascii')
        checked(folder)
        if previous:
            require(latest(history) == previous, '版本冲突，请刷新后重试')
        folder.rename(target)
    return target


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    commands = parser.add_subparsers(dest='command', required=True)
    for name in ('init', 'apply', 'check', 'restore'):
        sub = commands.add_parser(name)
        sub.add_argument('history', type=Path)
        if name in ('apply', 'restore'):
            sub.add_argument('--expected')
        if name in ('init', 'apply'):
            sub.add_argument('project' if name == 'init' else 'patch', type=Path)
            sub.add_argument('--render', action='store_true')
            if name == 'init':
                themes = sub.add_mutually_exclusive_group()
                themes.add_argument('--theme', default='academic')
                themes.add_argument('--theme-file', type=Path)
                sub.add_argument('--sources', type=Path)
        else:
            sub.add_argument('version', nargs='?' if name == 'check' else None)
    try:
        print(run(parser.parse_args()))
    except subprocess.CalledProcessError as exc:
        parser.exit(1, f'修订失败 {exc.cmd[0]} 退出码 {exc.returncode}\n')
    except (ValueError, KeyError, TypeError, OSError) as exc:
        parser.exit(1, f'修订失败 {exc}\n')


if __name__ == '__main__':
    main()
