import argparse
import json
import random
import time
import csv
from pathlib import Path
from .core import Assertion, Catalog


def load_graph(path):
    data = json.loads(Path(path).read_text())
    return Catalog(data['nodes'],[Assertion(**a) for a in data['assertions']])


def demo():
    nodes = {'Cal':'calibration','Run1':'execution','Run2':'execution','Fig':'analysis'}
    c = Catalog(nodes,[Assertion('c1','Cal','Run1',((0,12),)),
                       Assertion('c2','Cal','Run2',((0,12),)),
                       Assertion('a7','Run1','Fig',((2,8),)),
                       Assertion('a8','Run2','Fig',((5,10),))])
    old = c.build(0,['Run1','Run2'],((0,12),))
    c.publish(old)
    before = c.query('Cal',((0,12),),kind='analysis')
    c.correct(1,['a7'],[Assertion('a7-revised','Run1','Fig',((2,4),),start=1)])
    new = c.build(1,['Run1','Run2'],((0,12),),previous=old)
    c.publish(new)
    after = c.query('Cal',((0,12),),kind='analysis')
    historical = c.query('Cal',((0,12),),generation=old,kind='analysis')
    assert before == historical == {'Fig':((2,10),)}
    assert after == {'Fig':((2,4),(5,10))}
    return {'before':before,'after':after,'pinned_historical':historical,'checks':'passed'}


def synthetic(n,seed):
    rng = random.Random(seed)
    nodes = {f'v{i}':('analysis' if i>=n*3//4 else 'artifact') for i in range(n)}
    pairs = set()
    for i in range(n-1):
        pairs.add((i,i+1))
        for _ in range(2):
            pairs.add((i,rng.randrange(i+1,min(n,i+25))))
    records = []
    for j,(u,v) in enumerate(sorted(pairs)):
        lo = rng.randrange(0,20)
        hi = rng.randrange(60,101)
        records.append(Assertion(f'a{j}',f'v{u}',f'v{v}',((lo,hi),)))
    return Catalog(nodes,records)


def benchmark(config):
    rows = []
    for size in config['sizes']:
        for seed in config['seeds']:
            c = synthetic(size,seed)
            frontiers = [f'v{i}' for i in range(size//4,size*3//4,max(1,size//config['frontiers']))]
            start = time.perf_counter()
            g = c.build(0,frontiers,((0,100),))
            build_ms = (time.perf_counter()-start)*1000
            c.publish(g)
            roots = [f'v{i%max(1,size//4)}' for i in range(config['queries'])]
            raw,fast = [],[]
            timings = {}
            for mode,output in [('temporal_traversal',raw),('qlineage',fast)]:
                start = time.perf_counter()
                for root in roots:
                    output.append(c.query(root,((10,80),),snapshot=0,kind='analysis',raw=mode=='temporal_traversal'))
                timings[mode] = (time.perf_counter()-start)*1000/len(roots)
            assert raw == fast
            rows.append({'nodes':size,'seed':seed,'queries':len(roots),'frontiers':len(frontiers),
                         'build_ms':build_ms,'traversal_ms':timings['temporal_traversal'],
                         'qlineage_ms':timings['qlineage'],
                         'summary_interval_count':sum(len(s) for m in g.summaries.values() for s in m.values()),
                         'exact_match':True})
    return rows


def main():
    parser = argparse.ArgumentParser(description='Q-Lineage temporal provenance engine')
    sub = parser.add_subparsers(dest='command',required=True)
    d = sub.add_parser('demo'); d.add_argument('--output',default='results/demo.json')
    b = sub.add_parser('benchmark'); b.add_argument('--config',default='configs/smoke.json'); b.add_argument('--output',default='results/benchmark.csv')
    q = sub.add_parser('query'); q.add_argument('--graph',required=True); q.add_argument('--root',required=True); q.add_argument('--snapshot',type=int,default=0); q.add_argument('--window',nargs=2,type=float,required=True); q.add_argument('--orientation',choices=['impact','ancestry'],default='impact'); q.add_argument('--kind'); q.add_argument('--frontiers',nargs='*',default=[]); q.add_argument('--output',default='results/query.json')
    args = parser.parse_args()
    if args.command == 'demo':
        result = demo()
    elif args.command == 'query':
        c = load_graph(args.graph)
        window = (tuple(args.window),)
        c.publish(c.build(args.snapshot,args.frontiers,window,args.orientation))
        result = c.query(args.root,window,args.snapshot,args.orientation,args.kind)
    else:
        result = benchmark(json.loads(Path(args.config).read_text()))
    out = Path(args.output); out.parent.mkdir(parents=True,exist_ok=True)
    if args.command == 'benchmark':
        with out.open('w',newline='') as f:
            writer = csv.DictWriter(f,fieldnames=list(result[0])); writer.writeheader(); writer.writerows(result)
    else:
        out.write_text(json.dumps(result,indent=2)+'\n')
    print(json.dumps(result,indent=2))

if __name__ == '__main__':
    main()
