"""Plot measured query latency from benchmark CSV rows."""
import argparse
import csv
from collections import defaultdict
from pathlib import Path
from statistics import mean
import matplotlib
matplotlib.use('Agg')
import matplotlib.pyplot as plt

p=argparse.ArgumentParser(); p.add_argument('--input',required=True); p.add_argument('--output',default='results/latency.png'); a=p.parse_args()
rows=list(csv.DictReader(open(a.input)))
groups=defaultdict(list)
for r in rows:
    if r['exact_match']!='True': raise ValueError('unverified answer comparison')
    groups[int(r['nodes'])].append(r)
fig,ax=plt.subplots(figsize=(7,4))
for field,label in [('traversal_ms','Exact traversal'),('qlineage_ms','First-frontier')]:
    ax.plot(sorted(groups),[mean(float(r[field]) for r in groups[n]) for n in sorted(groups)],'o-',label=label)
ax.set(xlabel='Artifacts',ylabel='Mean query latency (ms)',title='Q-Lineage · local synthetic benchmark')
ax.legend(); ax.grid(alpha=.2); fig.tight_layout()
Path(a.output).parent.mkdir(parents=True,exist_ok=True); fig.savefig(a.output,dpi=180); print(a.output)
