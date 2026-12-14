"""Bounded sequential traffic generator; run only against your authorized lab."""
import argparse,json,time,urllib.request,urllib.error,os
p=argparse.ArgumentParser();p.add_argument('url');p.add_argument('--phase',choices=['baseline','incident','recovery'],default='baseline');p.add_argument('--count',type=int,default=30);a=p.parse_args()
if not 1<=a.count<=200: p.error('count must be 1–200')
for i in range(a.count):
    mode='normal'; pid='1'
    if a.phase=='incident':
        if i%5==0: mode='payment_failure'
        elif i%5==1: mode='slow'
        elif i%5==2: pid='3'
    req=urllib.request.Request(a.url.rstrip('/')+'/api/checkout',data=json.dumps({'mode':mode,'items':[{'product_id':pid,'quantity':1}]}).encode(),headers={'Content-Type':'application/json','X-Demo-Token':os.getenv('DEMO_TOKEN','')})
    start=time.monotonic()
    try:
        with urllib.request.urlopen(req,timeout=15) as r: status=r.status
    except urllib.error.HTTPError as e: status=e.code
    except urllib.error.URLError as e: print(e);break
    print(i+1,mode,pid,status,round(time.monotonic()-start,2));time.sleep(.5)
