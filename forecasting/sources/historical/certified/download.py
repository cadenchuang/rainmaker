"""Acquire new editions separately; never replace the evaluator's reviewed pins."""
import argparse
import json
from pathlib import Path
from .adapter import HERE, ARCHIVE
from ..pipeline import acquire

p=argparse.ArgumentParser(description=__doc__)
p.add_argument('--output',type=Path,required=True)
a=p.parse_args()
review=json.loads((HERE/'review.json').read_text())
for key,record in review['sources'].items():
    base={'certified':HERE,'historical':ARCHIVE,'sources':ARCHIVE.parent}[record['location']]
    receipt=json.loads((base/'evidence'/record['receipt']).read_text())
    result=acquire(a.output,key,receipt['url'])
    print(key,result.get('status',result.get('error')))
