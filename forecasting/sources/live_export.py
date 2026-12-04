"""Export immutable prospective receipts for review; never backdate or accept them."""
import argparse
from hashlib import sha256
import json
from pathlib import Path
import sqlite3


def export(database,directory):
    directory=Path(directory);directory.mkdir(parents=True,exist_ok=True)
    db=sqlite3.connect(f'file:{Path(database).resolve()}?mode=ro',uri=True)
    manifest=[]
    try:
        for row in db.execute('''SELECT r.receipt_id,r.source_id,r.url,r.received_at,r.sha256,r.metadata,b.raw
            FROM source_receipts r JOIN source_blobs b USING(sha256) ORDER BY r.ordinal'''):
            rid,source,url,at,digest,metadata,raw=row
            if sha256(raw).hexdigest()!=digest:raise ValueError('Corrupt retained bytes')
            name=digest+'.raw';target=directory/name
            if target.exists() and target.read_bytes()!=raw:raise ValueError('Immutable export collision')
            if not target.exists():target.write_bytes(raw)
            manifest.append(dict(receipt_id=rid,source_id=source,url=url,received_at=at,sha256=digest,
                file=name,metadata=json.loads(metadata)))
        payload=json.dumps(manifest,sort_keys=True,indent=2)+'\n'
        name='receipts-'+sha256(payload.encode()).hexdigest()+'.json'
        target=directory/name
        if not target.exists():target.write_text(payload)
        events=[dict(zip(('ordinal','at','url','state','receipt_id','details'),r)) for r in db.execute('SELECT * FROM collector_events ORDER BY ordinal')]
        encoded=json.dumps(events,sort_keys=True,indent=2)+'\n'
        target=directory/('events-'+sha256(encoded.encode()).hexdigest()+'.json')
        if not target.exists():target.write_text(encoded)
        return dict(receipts=len(manifest),manifest=name)
    finally:db.close()


if __name__=='__main__':
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--database',required=True);parser.add_argument('--directory',required=True)
    a=parser.parse_args();print(json.dumps(export(a.database,a.directory)))
