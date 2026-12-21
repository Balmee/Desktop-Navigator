from pathlib import Path
from datetime import datetime
from collections import Counter
from PIL import Image
import json,hashlib,itertools

base=Path("data/perception")
out=Path("data/validation/perception/expanded-v1")
out.mkdir(exist_ok=True)
roles=['train']*4+['val','test']
heroes=['Infernus','Seven','Abrams','Haze','Seven','Shiv']
scenarios=['health-variation','inventory-purchases','combat-variation','scoreboard-equipment','validation-mixed','test-mixed']
sources={json.loads(p.read_bytes())['scenario']:p.parent for p in (base/'raw').glob('*/000000.json')}
plan={k:[sources[s].name for s,r in zip(scenarios,roles) if r==k] for k in ['train','val','test']}
def freeze(path,obj):
    if path.exists():
        assert json.loads(path.read_bytes())==obj,path
    else:
        path.write_text(json.dumps(obj,indent=2))
freeze(base/'splits/expanded-v1.json',plan)
seen={}
audit=[]
for hero,scenario,role in zip(heroes,scenarios,roles):
    folder=sources[scenario]
    images=sorted(folder.glob('*.webp'))
    assert len(list(folder.glob('*.json')))==len(images)
    log=list(map(json.loads,(base/'collection_logs'/(folder.name+'.jsonl')).read_text().splitlines()))
    assert [v['frame'] for v in log if v['saved']]==list(range(len(images)))
    times=[];tabs=[]; duplicates=0; manifest=[]
    for i,p in enumerate(images):
        side=p.with_suffix('.json')
        m=json.loads(side.read_bytes())
        assert (m['hero'],m['scenario'],m['session'],m['frame'],m['image'],m['source'])==(hero,scenario,folder.name,i,p.name,'foreground_deadlock')
        with Image.open(p) as im:
            assert im.size==(m['width'],m['height'])==(1920,1080)
            im.load()
            h=hashlib.sha256(im.tobytes()).hexdigest()
        if h in seen:
            duplicates+=1
            assert seen[h]==role, ('cross split',p)
        seen[h]=role
        manifest.append([p.name,h,hashlib.sha256(side.read_bytes()).hexdigest()])
        tabs.append(m['tab_held'])
        times.append(datetime.fromisoformat(m['utc']))
    assert all(y>x for x,y in zip(times,times[1:]))
    freeze(out/(folder.name+'.json'),manifest)
    runs=[len(list(g)) for k,g in itertools.groupby(tabs) if k]
    audit.append(dict(hero=hero,session=folder.name,split=role,frames=len(images),attempts=len(log),span=round((times[-1]-times[0]).total_seconds(),1),tab=sum(tabs),holds=len(runs),multiple=sum(n>=2 for n in runs),duplicates=duplicates))
    print(audit[-1],flush=True)
freeze(out/'audit.json',audit)
