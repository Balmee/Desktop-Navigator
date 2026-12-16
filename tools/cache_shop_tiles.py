"""Cache public shop tiles from the local catalogue. No gameplay data is read."""
from concurrent.futures import ThreadPoolExecutor
import hashlib
import json
from pathlib import Path
import re
import sqlite3
import requests
from PIL import Image
from io import BytesIO


def fetch(row):
    ident,name,raw=row
    url=json.loads(raw)['shop_image_webp']
    if not re.fullmatch(r'https://assets-bucket\.deadlock-api\.com/assets-api-res/images/items/[a-zA-Z0-9_/-]+\.webp',url):
        raise ValueError(url)
    path=root/f'{ident}.webp'
    if not path.exists():
        response=requests.get(url,timeout=12,allow_redirects=False)
        response.raise_for_status()
        with Image.open(BytesIO(response.content)) as image:
            if image.format!='WEBP' or max(image.size)>1024:
                raise ValueError(name)
            image.load()
        path.write_bytes(response.content)
    return dict(name=name,url=url,file=path.name,sha256=hashlib.sha256(path.read_bytes()).hexdigest())


if __name__=='__main__':
    root=Path('data/knowledge/shop_tiles')
    root.mkdir(exist_ok=True)
    with sqlite3.connect('file:data/knowledge/deadlock.sqlite3?mode=ro',uri=True) as db:
        rows=db.execute('select id,name,raw_json from items where shop_eligible=1 order by id').fetchall()
    with ThreadPoolExecutor(5) as pool:
        records=list(pool.map(fetch,rows))
    (root/'manifest.json').write_text(json.dumps(records,indent=2))
    print(len(records),'verified tiles')
