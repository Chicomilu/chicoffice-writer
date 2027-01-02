import json,sys,re
from pathlib import Path

def record(root,key,rows):
    if not re.fullmatch(r'[A-Z][0-9]{3,}',key) or not isinstance(rows,list):
        raise ValueError('case or input')
    folder=root/key
    if not (folder/'brief.md').is_file():
        raise ValueError('create brief.md first')
    path=folder/'feedback.jsonl'
    seen={}
    pending=[]
    def add(row):
        if not isinstance(row,dict) or not all(isinstance(row.get(k),str) for k in 'source section before comment after status kind'.split()) or not row['source'].strip() or type(row.get('part'))!=int or row['part']<1:
            raise ValueError('invalid row')
        key=row['source'],row['part']
        if key in seen and seen[key]!=row:
            raise ValueError('conflict '+str(key))
        if key in seen:return False
        seen[key]=row
        return True
    if path.exists():
        for line in path.read_text(encoding='utf8').splitlines():add(json.loads(line))
    for row in rows:
        if add(row):pending.append(json.dumps(row,ensure_ascii=False))
    if pending:
        with path.open('a',encoding='utf8') as f:
            for line in pending:print(line,file=f)
    return len(pending)

ROOT=Path(__file__).resolve().parents[1]

def read(name):
    return (ROOT/name).read_text(encoding='utf8')

def cards():
    # A dated section heading belongs to the following card, not the preceding card.
    parts=re.findall(r'(?ms)^### ([^\n]+\n.*?)(?=^#{1,3} |\Z)',read('references/style-lab.md'))
    result={}
    seen_urls={}
    for part in parts:
        source=re.search(r'(?m)^- 来源.*?\]\((https?://[^)]+)\)',part)
        if not source: raise ValueError('source missing: '+part.splitlines()[0])
        # A fragment selects a section of the same original article. Keep the
        # existing ID calculation unchanged; reject duplicate originals instead.
        url=source[1].split('#',1)[0]
        title=part.splitlines()[0]
        if url in seen_urls:
            raise ValueError('duplicate source URL: '+url+' ('+seen_urls[url]+' / '+title+')')
        seen_urls[url]=title
        key='S'+digest(source[1]+'\n'+title)
        if key in result: raise ValueError('duplicate '+key)
        result[key]=part.strip()
    if not result: raise ValueError('empty source library')
    return result

def digest(s):
    import hashlib
    return hashlib.sha256(s.encode()).hexdigest()[:12]

def check():
    files=list(ROOT.glob('*.md'))
    for folder in ('core','references','review','training'):
        files.extend((ROOT/folder).glob('*.md'))
    graph={}
    for file in files:
        graph[file]=set()
        for link in re.findall(r'\]\(([^)]+)\)',file.read_text(encoding='utf8')):
            if link.startswith(('https://','http://')): continue
            target=(file.parent/link.split('#')[0]).resolve()
            if not target.is_file(): raise ValueError('missing '+link)
            graph[file].add(target)
    todo=[ROOT/'SKILL.md']
    visited=set()
    while todo:
        p=todo.pop()
        if p not in visited:
            visited.add(p)
            todo.extend(graph.get(p,()))
    missing=set(files)-visited-{ROOT/'AGENTS.md'}
    if missing: raise ValueError('unreachable '+str(missing))
    src=cards()
    covered=set()
    seen=set()
    for line in read('training/candidates.jsonl').splitlines():
        row=json.loads(line)
        for k in 'id source claim scope except_when overlap status version'.split():
            if not row.get(k): raise ValueError('missing '+k)
        if row['id'] in seen or row['source'] not in src: raise ValueError(row['id'])
        if row['status'] not in ['候选','试验中','采纳','合并','停用']: raise ValueError(row['id'])
        if row['status']=='采纳' and not row.get('evaluation'): raise ValueError('missing evaluation')
        seen.add(row['id'])
        covered.add(row['source'])
    print(json.dumps(dict(sources=len(src),candidates=len(seen),pending=sorted(src.keys()-covered),
          core=digest(read('core/style-principles.md')),entry=digest(read('SKILL.md')))))

def audit(kind,**meta):
    from datetime import datetime,timezone
    try:
        folder=ROOT/'cases'
        folder.mkdir(exist_ok=True)
        event=dict(time=datetime.now(timezone.utc).isoformat(),entry=digest(read('SKILL.md')),
                   core=digest(read('core/style-principles.md')),event=kind,**meta)
        with (folder/'style-reads.jsonl').open('a',encoding='utf8') as f:
            print(json.dumps(event),file=f)
    except OSError:
        print('read log unavailable',file=sys.stderr)

def health():
    """Read-only summary of available invocation evidence; not a quality score."""
    entry=digest(read('SKILL.md'))
    core=digest(read('core/style-principles.md'))
    result=dict(entry=entry,core=core,log_status='missing',current_core_reads=None,
                other_core_reads=None,malformed_rows=None,last_current_core_read=None)
    path=ROOT/'cases'/'style-reads.jsonl'
    try:
        lines=path.read_text(encoding='utf8').splitlines()
    except FileNotFoundError:
        print(json.dumps(result))
        return
    except (OSError,UnicodeError):
        result['log_status']='unavailable'
        print(json.dumps(result))
        return
    result.update(log_status='available',current_core_reads=0,other_core_reads=0,malformed_rows=0)
    for line in lines:
        try:
            row=json.loads(line)
            if not isinstance(row,dict) or not all(isinstance(row.get(k),str) for k in ('time','event','entry','core')):
                raise ValueError('invalid audit row')
            from datetime import datetime,timezone
            timestamp=datetime.fromisoformat(row['time'])
            if timestamp.tzinfo is None:
                raise ValueError('missing timestamp timezone')
            stamp=timestamp.astimezone(timezone.utc).isoformat()
        except (ValueError,TypeError,OverflowError):
            result['malformed_rows']+=1
            continue
        if row['event']!='core_read':
            continue
        if row['entry']==entry and row['core']==core:
            result['current_core_reads']+=1
            # Keep only verified timestamps, never transcript or source contents.
            if result['last_current_core_read'] is None or stamp>result['last_current_core_read']:
                result['last_current_core_read']=stamp
        else:
            result['other_core_reads']+=1
    print(json.dumps(result))

def main():
    import argparse
    parser=argparse.ArgumentParser()
    mode=parser.add_mutually_exclusive_group()
    for name in ('style','check','sources','health'):
        mode.add_argument('--'+name,action='store_true')
    mode.add_argument('--source')
    parser.add_argument('data',nargs='*')
    args=parser.parse_args()
    if args.data and (args.style or args.check or args.sources or args.source or args.health): parser.error('conflicting modes')
    if hasattr(sys.stdout,'reconfigure'): sys.stdout.reconfigure(encoding='utf8')
    if args.style:
        s=read('core/style-principles.md')
        print(s)
        audit('core_read')
    elif args.check: check()
    elif args.health: health()
    elif args.sources:
        for key,card in cards().items(): print(key,card.splitlines()[0])
    elif args.source:
        print(cards()[args.source])
        audit("extra_reference",source=args.source)
    elif len(args.data)==2:
        count=record(ROOT/'cases',args.data[0],json.loads(Path(args.data[1]).read_text(encoding='utf-8-sig')))
        print(count)
        if count: audit('feedback_write',count=count)
    else: parser.error('provide CASE edits.json or a mode')

if __name__=='__main__':
    main()
