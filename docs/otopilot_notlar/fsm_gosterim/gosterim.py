"""FSM gösterimi: red sahne sahne uçar, blue beklenen duruma geçince sonraki sahne. gosterim.py <kontrol portu> <hız>"""
import csv,io,json,socket,sys,time
from pathlib import Path
port,speed,NOTCH,KIND=int(sys.argv[1]),float(sys.argv[2]),float(sys.argv[3]),sys.argv[4];S6=sys.argv[5];DELAY=float(sys.argv[6])   # final: füze NOTCH NM'ye gelince KIND (notch/beam)
def ctl(**r):
    for _ in range(6):
        try:
            with socket.create_connection(('127.0.0.1',port),timeout=2) as c:
                c.sendall((json.dumps(r)+'\n').encode());a=json.loads(c.makefile('rb').readline())
            assert a['ok'],a
            return a['status']
        except (OSError,ValueError): time.sleep(.05)
    print('sim kapandı',flush=True);raise SystemExit
d=Path(ctl(type='status')['recording']);head=None
def tail():
    global head
    with (d/'calculations.csv').open('rb') as f:
        if head is None: head=f.readline().decode('utf-8-sig')
        f.seek(0,2);n=f.tell();f.seek(max(len(head.encode()),n-24000));x=f.read().decode('utf-8','ignore')
    return list(csv.DictReader(io.StringIO(head+'\n'.join(l for l in x.split('\n')[1:-1] if l[:1].isdigit()))))
cur=None;asked=0;scene=1;t0=0;seen=[];last_t=-1;m={}
def say(x): print(f'{t:6.1f} R={R:4.1f} blue={B:24} tehdit={thr:4.1f}/M{mach:.1f} | {x}',flush=True)
def order(name,**p):
    global cur
    if cur!=(name,p): ctl(type='order',maneuver=name,**p);cur=(name,p);say(f'red → {name}')
def fire():
    global asked
    ctl(type='fire');asked+=1;say(f'red ATEŞ {asked}')
pure=lambda: order('pursuit',mode='pure')
def nxt(x):
    global scene,t0,seen,m
    say(f'=== SAHNE {scene} bitti: {x}');scene+=1;t0=t;seen=[];m={}
def saw(*xs): return all(any(x in s for s in seen) for x in xs)
def defend(near=12,far=17):                      # füze yakınsa kaç, ölünce dön
    m['d']=mach>.95 and 0<thr<(far if m.get('d') else near)
    if m['d']: order('out')
    return m['d']
ctl(type='speed',value=speed);ctl(type='resume')
while True:
    s=ctl(type='status')
    if s['finished']: break
    try: rows=tail();ev=[json.loads(x) for x in (d/'events.jsonl').read_text(encoding='utf-8').splitlines() if x.endswith('}')]
    except (OSError,ValueError): continue
    rr=[r for r in rows if r['id']=='red'];bb=[r for r in rows if r['id']=='blue']
    if not rr or not bb: continue
    r=rr[-1];g=lambda k:float(r[k] or 0);B=bb[-1]['state']
    t,R,asp,ata,thr,mach=g('time_s'),g('range_3d_nm'),abs(g('aspect_deg')),abs(g('ata_deg')),g('threat_range_nm'),g('threat_mach')
    for x in bb:
        if float(x['time_s'])>last_t: seen.append(x['state']+' # '+x['decision'])
    last_t=float(bb[-1]['time_s'])
    S=lambda ty:{e.get('slot') for e in ev if e['agent']=='red' and e['type']==ty}
    flying=S('launch_accepted')-S('missile_lost')-S('missile_hit');unguided=flying-S('missile_pitbull')
    warned=sum(e['agent']=='red' and e['type']=='missile_launch_warning' for e in ev)
    if scene==1:                                  # 1. angajman: önce red atar → TRADE
        if not defend():
            if asked==0:
                pure()
                if R<42 and ata<15 and asp<60: fire()   # erken atış: mavi crank ile söndürsün
            else: order('crank') if unguided else pure()
        if asked==1 and saw('TRADE: CRANK') and not flying and B=='COMMIT': nxt('red erken attı: TRADE, crank ile savunma')
    elif scene==2:                                # 2. angajman: önce mavi atar, red karşılık verir
        m.setdefault('w',warned)
        if not defend():
            if asked==1:
                pure()
                if warned>m['w'] and R<27.8 and ata<15: fire()
            else: order('crank') if unguided else pure()
        if asked==2 and saw('SUPPORT #','SUPPORT_W_THREAT #','COLD_DEFEND #','RECOMMIT #') and B=='COMMIT': nxt('mavi önce attı: SUPPORT → SUPPORT_W_THREAT → savunma → geri dönüş')
    elif scene==3:                                # düşman cold
        m.setdefault('w',warned)
        if warned>m['w'] or m.get('c'): m['c']=1;order('out')
        else: pure()
        if saw('düşman cold') and mach<1.0 and t-t0>30: nxt('düşman cold: baskı')
    elif scene==4:                                # OUT ve geri dönüş
        if not defend(10,15): order(S6) if warned>m.setdefault('w',warned) else pure()
        if saw('OUT #','RECOMMIT #') and B=='COMMIT': nxt('OUT → AFTER_OUT → RECOMMIT → COMMIT')
    elif scene==5:                                # final: normal uçuş — at, crank ile destekle, gelen füzeyi notch'la
        hit=any(e['type']=='hit_received' and e['agent']=='red' for e in ev)
        if hit and not m.get('h'): m['h']=1;say('RED VURULDU')
        if hit: order('hold')
        elif not m.get('clean'):                  # önce havadaki eski füzeler bitsin
            if not any(e['type']=='launch_accepted' and e['agent']=='blue' and not any(x['type'] in('missile_lost','missile_hit') and x['agent']=='blue' and x['slot']==e['slot'] for x in ev) for e in ev): m['clean']=1;m['w']=warned;say('temiz, hot dönüyor')
            else: order('out')
        elif m.get('n'): order(KIND)              # savunmaya girdi: sonuna kadar sürdürür
        elif thr>0 and thr<NOTCH: m['n']=1;order(KIND)
        elif warned>m['w']:                       # blue attı: karşılık ver, crank ile destekle (açgözlü)
            m.setdefault('a',t)
            if not m.get('f') and t-m['a']>=DELAY and ata<15 and asked<6: m['f']=1;fire()
            elif m.get('f'): order('crank')
        else: pure()
        if B=='ABORT' and (hit or t-t0>250): nxt('ABORT: '+bb[-1]['decision'].strip())
    else: break
    time.sleep(.01)
print('SON sahne',scene,flush=True);ctl(type='speed',value=20)
