import json,sys
for path in sys.argv[1:]:
    s=json.loads(open(path).read())
    L=[x for x in s['samples'] if all(st and st['link']==3 for st in x['states'])]
    if len(L)<3: print(path,'not linked');continue
    a,b=L[1],L[-1];dt=b['seconds']-a['seconds']
    fr=[(b['states'][i]['frame']-a['states'][i]['frame'])/dt for i in (0,1)]
    tx=[(b['sent'][i]-a['sent'][i])/dt for i in (0,1)]
    first=L[0]['seconds']
    print(f"{path}: linked at {first:.0f}s, window {dt:.0f}s, frame/s {fr[0]:.1f} {fr[1]:.1f}, sent/s {tx[0]:.1f} {tx[1]:.1f}, rpc {s['rpc_counts']}")
