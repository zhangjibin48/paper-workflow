"""Verify package references and real isolated installation/replacement behavior."""
import hashlib,json,re,struct,subprocess,sys,tempfile
import xml.etree.ElementTree as ET
from pathlib import Path
from urllib.parse import unquote
from install import PACKAGE,verify

def verify_drawio(path):
    document=ET.parse(path)
    pages=document.findall('diagram')
    assert document.getroot().tag=='mxfile' and pages,path
    for page in pages:
        root=page.find('mxGraphModel/root')
        assert root is not None,(path,page.get('name'),'uncompressed model required')
        cells={c.get('id'):c for c in root}
        assert len(cells)==len(root) and None not in cells,(path,'duplicate/missing IDs')
        for cell in root:
            parent=cell.get('parent')
            assert parent is None or parent in cells,(path,'missing parent',parent)
            seen={cell.get('id')}
            while parent is not None:
                assert parent not in seen,(path,'parent cycle')
                seen.add(parent);parent=cells[parent].get('parent')
            if cell.get('edge')=='1':
                assert cell.get('source') in cells and cell.get('target') in cells,(path,'missing connector terminal')
                assert cell.find('mxGeometry') is not None,(path,'missing edge geometry')

def verify_canvas(path):
    # JSON Canvas 1.0: unique IDs, edges between existing nodes, valid ends; samples use text nodes, never real file links.
    data=json.loads(path.read_text(encoding='utf-8'))
    nodes={n['id']:n for n in data['nodes']}
    edges=data.get('edges',[])
    ids=[n['id'] for n in data['nodes']]+[e['id'] for e in edges]
    assert len(ids)==len(set(ids)),(path,'duplicate IDs')
    for n in nodes.values():
        assert all(isinstance(n.get(k),int) for k in ('x','y','width','height')),(path,'node geometry',n['id'])
    for e in edges:
        assert e['fromNode'] in nodes and e['toNode'] in nodes,(path,'missing edge endpoint',e['id'])
        ends=(e.get('fromEnd','none'),e.get('toEnd','arrow'))
        # Similarity edges have no direction; lineage edges point only at the later work.
        similar=e.get('label','').startswith(('方法相似','问题相似'))
        assert ends==(('none','none') if similar else ('none','arrow')),(path,'edge ends',e['id'])
    assert all(n['type'] in ('text','group') for n in nodes.values()),(path,'sample must not link real files')
    assert '演示' in path.read_text(encoding='utf-8'),(path,'sample must say it is a demo')

def main():
    manifest=verify()
    archive=(PACKAGE/'workflow搭建组件/08-归档与关系图/归档约定.md').read_text(encoding='utf-8')
    assert all(s in archive for s in ('关系图/方法沿革.canvas','关系图/问题与方法相似.canvas','论文写作/写作范例/','「无写作范例」','「无关系」'))
    # Category growth control: one registry page, candidates become collections on the second archived paper.
    stage6=PACKAGE/'workflow搭建组件/06-分类，积累写作范例'
    classify=(stage6/'内容分类约定.md').read_text(encoding='utf-8')
    assert '`文献导航/类别总表.md`' in archive and '转正' in archive
    assert all(s in classify for s in ('## 类别总表','**候选**','**转正**','## 类别整理','方法最多归 3 类'))
    assert '类别总表' in (stage6/'Skill草稿/paper-classify-content/SKILL.md').read_text(encoding='utf-8')
    declared={(PACKAGE/item['path']).resolve() for item in manifest['files']}
    for item in manifest['files']:
        path=PACKAGE/item['path']
        if path.suffix=='.png':
            data=path.read_bytes()
            assert data[:8]==b'\x89PNG\r\n\x1a\n' and data[12:16]==b'IHDR' and data[-8:-4]==b'IEND',path
            width,height=struct.unpack('>II',data[16:24])
            assert width>0 and height>0,path
            continue
        text=path.read_text(encoding='utf-8')
        assert not re.search(r'\b[A-Za-z]:[\\/]|@gmail|sk-[A-Za-z0-9]{12,}',text),path
        if path.suffix=='.drawio':
            verify_drawio(path)
            continue
        if path.suffix=='.canvas':
            verify_canvas(path)
            continue
        # The package uses Markdown inline links, with snippets fenced out.
        plain=re.sub(r'```.*?```','',text,flags=re.S)
        for link in re.findall(r'\]\(([^)]+)\)',plain):
            link=link.strip('<>').split('#',1)[0]
            if not link or re.match(r'^[a-z]+:',link):
                continue
            target=(path.parent/unquote(link)).resolve()
            assert target.is_relative_to(PACKAGE.resolve()) and target.is_file() and target in declared,(path,link)
    scripts=Path(__file__).resolve().parent
    with tempfile.TemporaryDirectory(prefix='paper-workflow-release-') as temp:
        root=Path(temp)
        dsh=root/'dsh'
        command=[sys.executable,str(scripts/'install.py'),'--dsh-home',str(dsh)]
        subprocess.run(command,check=True,capture_output=True)
        receipt=json.loads((dsh/'integrations/paper-workflow/installation.json').read_text(encoding='utf-8'))
        assert len(receipt['entries'])==12
        release=Path(receipt['release'])
        verify(release)
        for item in manifest['files']:
            assert (release/item['path']).read_bytes()==(PACKAGE/item['path']).read_bytes(),item['path']
        entries={p:Path(p).read_bytes() for p in (x['entry'] for x in receipt['entries'])}
        blocked=subprocess.run(command,capture_output=True)
        assert blocked.returncode!=0 and all(Path(p).read_bytes()==v for p,v in entries.items())
        subprocess.run(command+['--replace'],check=True,capture_output=True)
        replaced=json.loads((dsh/'integrations/paper-workflow/installation.json').read_text(encoding='utf-8'))
        assert all(Path(x['previous']).read_bytes()==entries[x['entry']] for x in replaced['entries'])
        # Shared installs serve any host from one runtime; one run writes several hosts' discovery directories.
        runtime=root/'shared-runtime'
        source=root/'host-a'/'skills'
        other=root/'host-b'/'skills'
        repeated=root/'host-b'/'..'/'host-b'/'skills'
        command=[sys.executable,str(scripts/'install.py'),'--target','shared','--runtime-home',str(runtime),
                 '--skills-dir',str(source),'--skills-dir',str(other),'--skills-dir',str(repeated)]
        subprocess.run(command,check=True,capture_output=True)
        codex=json.loads((runtime/'installation.json').read_text(encoding='utf-8'))
        assert codex['target']=='shared' and len(codex['discovery'])==3
        # A directory that resolves to an already listed one is written once and reported as shared.
        assert len(codex['entries'])==24 and len(codex['shared'])==12
        assert all(Path(x['entry']).parent.parent.resolve()==other.resolve() for x in codex['shared'])
        names=[Path(p).parent.name for p in manifest['skills']+manifest['side_skills']]
        assert all((source/n/'SKILL.md').read_bytes()==(other/n/'SKILL.md').read_bytes() for n in names)
        verify(Path(codex['release']))
        before_entries={x['entry']:Path(x['entry']).read_bytes() for x in codex['entries']}
        assert all(str(runtime).replace('\\','/') in Path(x).read_text(encoding='utf-8') for x in before_entries)
        assert subprocess.run(command,capture_output=True).returncode!=0
        subprocess.run(command+['--replace'],check=True,capture_output=True)
        codex=json.loads((runtime/'installation.json').read_text(encoding='utf-8'))
        assert all(Path(x['previous']).read_bytes()==before_entries[x['entry']] for x in codex['entries'])
        # Side skills are not stages: their entries defer to each skill's own rules instead of the stage gate.
        side={Path(p).parent.name for p in manifest['side_skills']}
        assert side=={'paper-reproduce','paper--model-component-notes'}
        for x in codex['entries']:
            name=Path(x['entry']).parent.name
            text=Path(x['entry']).read_text(encoding='utf-8')
            assert ('不属于八个阶段' in text)==(name in side) and ('下令开始后才启动业务阶段' in text)==(name not in side),name
        # Host access is host-neutral: shared rules first, host tool names only as examples.
        host_rules=(PACKAGE/'宿主接入约定.md').read_text(encoding='utf-8')
        assert '## 任何宿主都一样' in host_rules and '## 第一次接入检查' in host_rules and '--skills-dir' in host_rules
        assert '## Codex' not in host_rules and 'Claude Code' in host_rules
        stage_rules=(PACKAGE/'阶段控制约定.md').read_text(encoding='utf-8')
        assert '流程外工作约定.md' in stage_rules and '组件库独立于工作流' in stage_rules
        assert '| 补习记录 |' in (PACKAGE/'workflow搭建组件/01-对齐当前状态/临时成果约定.md').read_text(encoding='utf-8')
        assert '续跑入口' in (PACKAGE/'workflow搭建组件/流程外-复现/Skill草稿/paper-reproduce/SKILL.md').read_text(encoding='utf-8')
        # The component library is independent of the workflow, not out-of-stage work tracked in task state.
        assert '组件库独立于论文工作流' in (PACKAGE/'workflow搭建组件/组件库笔记/Skill草稿/paper--model-component-notes/SKILL.md').read_text(encoding='utf-8')
        workspace=root/'workspace'
        init=[sys.executable,str(scripts/'init_workspace.py'),'--workspace',str(workspace),'--vault',str(root/'vault')]
        subprocess.run(init,check=True,capture_output=True)
        before={p:hashlib.sha256(p.read_bytes()).hexdigest() for p in workspace.rglob('*') if p.is_file()}
        assert '尚未开始' in (workspace/'当前任务.md').read_text(encoding='utf-8')
        assert '任务标识：无' in (workspace/'当前任务.md').read_text(encoding='utf-8')
        assert '当前任务临时限制：无' in (workspace/'行为规则.md').read_text(encoding='utf-8')
        # Layered state: current entry, task list and monthly log directory exist from the start.
        assert '活跃文献：无' in (workspace/'当前任务.md').read_text(encoding='utf-8')
        # Tiered saves: no per-save receipt in the current entry; the state-save checklist is self-contained.
        assert '最近保存结果' not in (workspace/'当前任务.md').read_text(encoding='utf-8')
        rules=(PACKAGE/'workflow搭建组件/01-对齐当前状态/状态约定.md').read_text(encoding='utf-8')
        assert '**状态保存**' in rules and '| 待补保存 |' in rules and '最近保存结果' not in rules
        assert '## 状态保存清单' in (PACKAGE/'workflow搭建组件/01-对齐当前状态/Skill草稿/paper-update-state/SKILL.md').read_text(encoding='utf-8')
        assert '| 任务标识 | 目标 | 状态 | 任务索引 | 最近快照 |' in (workspace/'任务成果/任务列表.md').read_text(encoding='utf-8')
        assert (workspace/'日志').is_dir() and (workspace/'归档记录').is_dir()
        assert subprocess.run(init,capture_output=True).returncode!=0
        assert all(hashlib.sha256(p.read_bytes()).hexdigest()==h for p,h in before.items())
    print(f'Passed: {len(manifest["files"])} hashes and local links; DSH install of 12 entries (2 side skills), shared install into 2 hosts with a repeated directory written once, conflict protection, backup/replace, empty workspace, no overwrite.')

if __name__=='__main__':
    main()
