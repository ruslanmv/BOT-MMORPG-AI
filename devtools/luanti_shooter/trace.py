import json
import math
import bisect
import sys
f=sys.argv[1]; every=int(sys.argv[2]); lo,hi=map(float,sys.argv[3:5])
A=[json.loads(x) for x in open(f+'.truth.jsonl')]; S=[e for e in A if 'yaw' in e]; R=[json.loads(x) for x in open(f+'.decisions.jsonl')]
ts=[s['t'] for s in S]
print([(e['event'],e.get('by'),e.get('on'),e['t']) for e in A if 'event' in e and lo<=e['t']<=hi and (e['event']!='hit' or e.get('down') or 'player' in (e['by'],e['on']))])
for i,r in enumerate(R):
    if i%every or not lo<=r['t']<=hi: continue
    s=S[min(len(S)-1,bisect.bisect(ts,r['t']-.03))]; yaw=-math.degrees(s['yaw'])
    q=[]
    for w,t,x,y,z in s.get('people') or []:
        dx,dz=x-s['x'],z-s['z']; q.append((round(math.hypot(dx,dz)),round((-math.degrees(math.atan2(-dx,dz))-yaw+180)%360-180),'F' if t==1 else 'E'))
    E=sorted(a for a in q if a[2]=='E')[:2]; F=sorted(a for a in q if a[2]=='F')[:2]
    print(r['t'],r['mode'],''.join(r['keys']).replace('space','_'),(round(s['x']),round(s['y']),round(s['z'])),'hp',s['hp'],'E',[a[:2] for a in E],'F',[a[:2] for a in F],'T',r.get('target'),'clip',r.get('clip'))
