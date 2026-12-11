"""Install business and side skills from the portable package; never change model/security config."""
import argparse
from datetime import datetime
import hashlib,json,re,shutil
from pathlib import Path

PACKAGE=Path(__file__).resolve().parent.parent/'发布包'

def verify(package=PACKAGE):
    manifest=json.loads((package/'发布清单.json').read_text(encoding='utf-8'))
    for entry in manifest['files']:
        path=(package/entry['path']).resolve()
        if not path.is_relative_to(package.resolve()):
            raise ValueError('Package path escaped release directory')
        if hashlib.sha256(path.read_bytes()).hexdigest()!=entry['sha256']:
            raise ValueError(f'Hash mismatch: {entry["path"]}')
    if len(manifest['skills'])!=10:
        raise ValueError('Expected ten business skills')
    if len(manifest.get('side_skills',[]))!=2:
        raise ValueError('Expected two side skills')
    return manifest

def main():
    parser=argparse.ArgumentParser(description=__doc__)
    # shared keeps rules under ~/.config/paper-workflow for any host (Claude Code, Codex, ...); codex is its old name.
    parser.add_argument('--target',choices=['dsh','shared','codex'],default='dsh')
    parser.add_argument('--dsh-home',type=Path,default=Path.home()/'.dsh')
    parser.add_argument('--skills-dir',type=Path,action='append',help='Discovery directory; repeat it to write entries for several hosts at once')
    parser.add_argument('--runtime-home',type=Path,help='Override the release, receipt and backup directory')
    parser.add_argument('--check',action='store_true',help='Verify package only; writes nothing')
    parser.add_argument('--replace',action='store_true',help='Back up and replace existing paper-* discovery entries')
    args=parser.parse_args()
    manifest=verify()
    if args.check:
        print(f'Package OK: 10 business skills, 2 side skills, {len(manifest["files"])} resources.')
        return
    if args.target=='dsh':
        host=args.dsh_home.expanduser().resolve()
        runtime=args.runtime_home or host/'integrations/paper-workflow'
        discoveries=args.skills_dir or [host/'skills']
    else:
        # Keep shared configuration outside app-specific Windows virtualization.
        runtime=args.runtime_home or Path.home()/'.config/paper-workflow'
        discoveries=args.skills_dir or [Path.home()/'.agents/skills']
    runtime=runtime.expanduser().resolve()
    discoveries=[d.expanduser().absolute() for d in discoveries]
    release=runtime/'releases'/manifest['version']
    plans=[]
    shared=[]
    written={}
    side=set(manifest['side_skills'])
    for relative in manifest['skills']+manifest['side_skills']:
        source=PACKAGE/relative
        text=source.read_text(encoding='utf-8')
        match=re.match(r'\A---\n(.*?)\n---\n',text,re.S)
        if not match:
            raise ValueError(f'Missing frontmatter: {relative}')
        target=release/relative
        if relative in side:
            # Side skills (reproduction, component notes) are not stages; each skill's own rules govern start and stop.
            label='规则'
            control='本 Skill 不属于八个阶段，开始与收尾按其规则，当前阶段原地保留；完成本次请求后停止等待。'
        else:
            label='阶段规则'
            control=('用户明确调用并下令开始后才启动业务阶段；完成后停止等待。'
                     '当前阶段内部的对齐读取与日常保存按阶段控制约定返回调用方。')
        content=(match.group(0)+'\n# 论文工作流执行入口\n\n'
                 f'执行前完整读取 [{label}](<{target.as_posix()}>)，并按其中条件读取引用资源。'
                 '相对路径相对于被引用的发布文件所在目录解析。'
                 '实际状态目录与论文从当前工作区及用户请求取得。'
                 +control+
                 f'首次接入当前宿主或工具调用失败时读取 [宿主接入约定](<{(release/"宿主接入约定.md").as_posix()}>)。\n')
        for index,discovery in enumerate(discoveries):
            entry=discovery/source.parent.name/'SKILL.md'
            # Junctioned or repeated directories resolve to one file: write it once.
            real=entry.resolve()
            if real in written:
                shared.append({'entry':str(entry),'same_as':written[real]})
                continue
            if entry.exists() and not args.replace:
                raise FileExistsError(f'{entry}: use --replace to back up and replace')
            written[real]=str(entry)
            plans.append((index,entry,content))
    if release.exists():
        existing=json.loads((release/'发布清单.json').read_text(encoding='utf-8'))
        if existing!=manifest:
            raise FileExistsError('Same version already installed with different contents')
        verify(release)
    else:
        release.parent.mkdir(parents=True,exist_ok=True)
        shutil.copytree(PACKAGE,release)
        verify(release)
    backup=runtime/'backups'/datetime.now().strftime('%Y%m%d-%H%M%S-%f')
    records=[]
    for index,entry,content in plans:
        previous=None
        if entry.exists():
            old=backup/str(index)/entry.parent.name/'SKILL.md'
            old.parent.mkdir(parents=True,exist_ok=True)
            shutil.copy2(entry,old)
            previous=str(old)
        entry.parent.mkdir(parents=True,exist_ok=True)
        entry.write_text(content,encoding='utf-8',newline='\n')
        assert entry.read_text(encoding='utf-8')==content
        records.append({'entry':str(entry),'previous':previous})
    receipt=runtime/'installation.json'
    receipt.write_text(json.dumps({'target':args.target,'version':manifest['version'],'release':str(release),'discovery':[str(d) for d in discoveries],'entries':records,'shared':shared},ensure_ascii=False,indent=2),encoding='utf-8')
    print(f'Installed 10 business and 2 side skills: {len(records)} entries in {len(discoveries)} directories'
          +(f', {len(shared)} already covered through a shared location' if shared else '')+f'. Receipt: {receipt}')
    print('Tool adapters and account connections are configured separately; model/security settings unchanged.')

if __name__=='__main__':
    main()
