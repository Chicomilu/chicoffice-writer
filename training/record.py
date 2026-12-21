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

if __name__=='__main__':
    print(record(Path(__file__).resolve().parents[1]/'cases',sys.argv[1],json.loads(Path(sys.argv[2]).read_text(encoding='utf-8-sig'))))
