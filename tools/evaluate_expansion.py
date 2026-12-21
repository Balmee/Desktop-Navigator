"""Offline validation on the reserved development session only."""
from pathlib import Path
import json
root=Path('data/perception')
out=Path('data/validation/perception/expanded-v1')
def read(path):
    return json.loads(path.read_bytes())

labels=read(out/'visual-checks.json')
session=labels['session']
assert read(root/'splits/expanded-v1.json')['val']==[session]
equipment=read(out.parent/'equipment-20261221-162410.json')
assert equipment['session']==session
pred=equipment['frames']
assert session in read(root/'health_exclusions.json')
results=dict(session=session,health='Excluded - recording of another player')

def compare(actual,expected):
    return dict(expected=len(expected),reported=len(actual),correct=len(actual&expected),
                unexpected=sorted(actual-expected),missing=sorted(expected-actual))
heroes=list(labels['board150'])
def role(hero):
    return 'self' if hero=='Seven' else 'enemy' if heroes.index(hero)<6 else 'ally'
expected={(role(h),h,i,name) for h,names in labels['board150'].items() for i,name in enumerate(names)}
actual={(a['role'],a['hero'],a['slot'],a['item']) for a in pred[150]['detections']}
results['board150']=compare(actual,expected)
results['board150']['heroes_detected']=sorted({a[1] for a in actual})
expected=set()
actual=set()
for i in [4,14,44,74,114,164,194,224,254,294]:
    assert not pred[i]['tab']
    order=[0,1,2,3,9,6,7,8] if i<44 else [0,1,2,3,4,6,7,8,9]
    names=labels['hud']['37' if i<44 else '150']
    expected.update((i,j,n) for j,n in zip(order,names,strict=True))
    actual.update((i,h['slot'],h['item']) for h in pred[i]['detections'])
results['observed_inventory']=compare(actual,expected)
(out/'evaluation.json').write_text(json.dumps(results,indent=2))
for key,row in results.items():
    print(key, {k:v for k,v in row.items() if k != 'missing'} if isinstance(row, dict) else row)
