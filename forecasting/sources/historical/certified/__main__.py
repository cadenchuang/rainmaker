import argparse
from .adapter import build
from pathlib import Path
import json

p=argparse.ArgumentParser(description='Offline verified official canvass promotion')
p.add_argument('--output',type=Path,required=True)
a=p.parse_args()
r=build(a.output)
print(json.dumps({k:v for k,v in r.items() if k not in ('elections','blockers')},indent=2))
