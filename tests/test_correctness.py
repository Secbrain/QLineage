import itertools
import random
import unittest
from qlineage import Assertion, Catalog, union, intersection, difference, select_plans
from qlineage.cli import demo


def oracle(nodes,records,root,window,snapshot,reverse=False):
    """Independent Boolean reachability on every valid-time cell."""
    visible = [a for a in records if a.start<=snapshot and (a.end is None or snapshot<a.end)]
    points = sorted({x for a in visible for pair in a.valid for x in pair} |
                    {x for pair in window for x in pair})
    result = {}
    for lo,hi in zip(points,points[1:]):
        t=(lo+hi)/2
        if not any(a<=t<b for a,b in window):
            continue
        edges={v:[] for v in nodes}
        for a in visible:
            if any(x<=t<y for x,y in a.valid):
                u,v=(a.v,a.u) if reverse else (a.u,a.v)
                edges[u].append(v)
        seen={root}; queue=[root]
        for u in queue:
            for v in edges[u]:
                if v not in seen:
                    seen.add(v); queue.append(v)
        for v in seen-{root}:
            spans=result.setdefault(v,[])
            if spans and spans[-1][1]==lo:
                spans[-1]=(spans[-1][0],hi)
            else:
                spans.append((lo,hi))
    return {v:tuple(s) for v,s in result.items()}


class Correctness(unittest.TestCase):
    def test_intervals(self):
        self.assertEqual(union(((0,2),(2,5),(1,3))),((0,5),))
        self.assertEqual(intersection(((0,4),(6,9)),((2,7),)),((2,4),(6,7)))
        self.assertEqual(difference(((0,10),),((2,4),(6,8))),((0,2),(4,6),(8,10)))
        with self.assertRaises(ValueError): union(((1,1),))

    def test_worked_correction_and_pin(self):
        self.assertEqual(demo()['checks'],'passed')

    def test_randomized_cell_oracle(self):
        rng=random.Random(414)
        # 250 graphs x 2 snapshots x 2 orientations x 2 roots = 2,000 checks.
        for case in range(250):
            nodes={str(i):'artifact' for i in range(8)}
            records=[]
            for u in range(7):
                for v in range(u+1,8):
                    if rng.random()<.25:
                        lo=rng.randrange(8); hi=rng.randrange(lo+1,11)
                        end=1 if rng.random()<.3 else None
                        records.append(Assertion(str(len(records)),str(u),str(v),((lo,hi),),end=end))
                        if end:
                            records.append(Assertion(str(len(records)),str(u),str(v),((lo,hi+1),),start=1))
            # Preserve a committed snapshot even when no assertion changes.
            c=Catalog(nodes,records)
            if c.latest==0: c.correct(1)
            frontiers=[v for v in nodes if rng.random()<.35]
            for snapshot in [0,1]:
                for direction in ['impact','ancestry']:
                    g=c.build(snapshot,frontiers,((0,12),),direction)
                    c.publish(g)
                    for root in rng.sample(list(nodes),2):
                        window=((rng.randrange(0,5),rng.randrange(7,13)),)
                        expected=oracle(nodes,records,root,window,snapshot,direction=='ancestry')
                        with self.subTest(case=case,snapshot=snapshot,direction=direction,root=root):
                            self.assertEqual(c.query(root,window,snapshot,direction),expected)

    def test_incremental_rederivation(self):
        nodes={v:'x' for v in ['f','a','b','v','z']}
        c=Catalog(nodes,[Assertion('fa','f','a',((0,10),)),Assertion('fb','f','b',((0,10),)),
          Assertion('av','a','v',((2,8),)),Assertion('bv','b','v',((5,10),))])
        old=c.build(0,['f','a'],((0,12),))
        c.correct(1,['av'],[Assertion('av2','a','v',((2,4),),start=1),Assertion('vz','v','z',((0,12),),start=1)])
        inc=c.build(1,['f','a'],((0,12),),previous=old)
        full=c.build(1,['f','a'],((0,12),))
        self.assertEqual(dict(inc.summaries),dict(full.summaries))
        self.assertEqual(inc.summaries['f']['z'],((2,4),(5,10)))

    def test_out_of_order_publish_and_scope_fallback(self):
        c=Catalog({'a':'x','b':'x'},[Assertion('ab','a','b',((0,10),))])
        old=c.build(0,['a'],((0,5),))
        c.correct(1,['ab'],[Assertion('ab2','a','b',((8,10),),start=1)])
        new=c.build(1,['a'],((0,10),)); c.publish(new); c.publish(old)
        self.assertEqual(c.pin().snapshot,1)
        self.assertEqual(c.query('a',((0,10),),snapshot=0),{'b':((0,10),)})
        self.assertEqual(c.query('a',((0,10),),generation=old),{'b':((0,10),)})

    def test_cycle_in_history_union_and_transaction_rollback(self):
        c=Catalog({'a':'x','b':'x'},[Assertion('ab','a','b',((0,1),))])
        with self.assertRaises(ValueError):
            c.correct(1,['ab'],[Assertion('ba','b','a',((1,2),),start=1)])
        self.assertEqual(c.latest,0)
        self.assertEqual(c.query('a',((0,2),),0),{'b':((0,1),)})

    def test_output_filter_does_not_prune_intermediate(self):
        c=Catalog({'a':'input','b':'intermediate','c':'analysis'},[
          Assertion('ab','a','b',((0,9),)),Assertion('bc','b','c',((2,8),))])
        self.assertEqual(c.query('a',((0,10),),kind='analysis'),{'c':((2,8),)})

    def test_multiple_assertions_preserve_support(self):
        c=Catalog({'a':'x','b':'x'},[Assertion('one','a','b',((2,6),)),Assertion('two','a','b',((1,8),))])
        old=c.build(0,['a'],((0,10),))
        c.correct(1,['one'])
        new=c.build(1,['a'],((0,10),),previous=old)
        self.assertEqual(new.summaries,old.summaries)

    def test_budget_selector_against_exhaustive(self):
        shards=[[('a',1,3),('b',2,5)],[('c',1.6,4),('d',3,5)]]
        self.assertEqual(select_plans(shards,4),(9.0,('b','c')))
        for budget in range(8):
            expected=max(g1+g2 for _,s1,g1 in [('empty',0,0)]+shards[0]
                         for _,s2,g2 in [('empty',0,0)]+shards[1]
                         if __import__('math').ceil(s1)+__import__('math').ceil(s2)<=budget)
            self.assertEqual(select_plans(shards,budget)[0],expected)

if __name__=='__main__': unittest.main()
