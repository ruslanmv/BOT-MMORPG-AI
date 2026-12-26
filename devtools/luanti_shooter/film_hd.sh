#!/usr/bin/env bash
# Film one game in slow motion and check that it is smooth (dev only).
#   film_hd.sh OUT_DIR MAP SEED SECONDS 1920x1080 0.25 ai|colour-blind|random DISPLAY(3 digits)
cd "$(dirname "$0")/../.." || exit 1
 D=.dev-data/luanti-shooter
.venv/bin/python devtools/luanti_shooter/play.py --player $7 --weights $D/frozen/eyes.pt --map $2 --seeds $3 --seconds $4 --size $5 --speed $6 --quality film --film --display :$8 --port 3$8 --out $1 2>&1 | grep '"map"\|rror' | cut -c1-420
.venv/bin/python - $1/$7-$2-$3 <<'P'
import cv2,sys,numpy as np,json
f=sys.argv[1]; c=cv2.VideoCapture(f+'.mp4'); last=None; n=d=0; W=[]
while True:
    ok,im=c.read()
    if not ok: break
    g=cv2.resize(im[60:900],(320,140),interpolation=cv2.INTER_AREA).astype(int)
    if last is not None:
        same=np.abs(g-last).max()<2; W.append(same)
    last=g
W=np.array(W); t=json.load(open(f+'.times.json'))
# only while moving: windows of 15 pictures with at least 1 change
mv=[1-W[i:i+15].mean() for i in range(0,len(W)-15,15) if not W[i:i+15].all()]
print('pictures',len(W)+1,'late',t.get('late'),'new pictures while moving: median',round(float(np.median(mv)),2),'worst 10%',round(float(np.percentile(mv,10)),2))
P
