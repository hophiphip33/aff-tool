"""Mở đúng thread trong tab mới, lấy video qua khung xem to, rồi đóng tab đó."""
import asyncio,base64,json,sys,time,urllib.request,websockets
sys.path.insert(0,'../local-video-api/src')
from muse2api.drivers.browser import dom
URL=open(sys.argv[1]).read().strip(); OUT=sys.argv[2]; MAX=int(sys.argv[3])
B='http://127.0.0.1:19210'; get=lambda p: json.load(urllib.request.urlopen(B+p,timeout=5))
async def call(ws,method,params=None,s=15):
    async with websockets.connect(ws,max_size=None) as c:
        await c.send(json.dumps({'id':1,'method':method,'params':params or {}}))
        while True:
            m=json.loads(await asyncio.wait_for(c.recv(),s))
            if m.get('id')==1: return m.get('result',{})
async def ev(ws,js,s=15):
    return (await call(ws,'Runtime.evaluate',{'expression':js,'returnByValue':True,'awaitPromise':True},s)).get('result',{}).get('value')
async def main():
    root=get('/json/version')['webSocketDebuggerUrl']; t0=time.time()
    ctx={json.load(open(sys.argv[4]))[URL]}
    ids=[]; hold=[]
    for x in ctx:
        i=(await call(root,'Target.createTarget',{'url':'about:blank','browserContextId':x,'background':True}))['targetId']; ids.append(i)
        c=await websockets.connect(f'ws://127.0.0.1:19210/devtools/page/{i}',max_size=None); hold.append(c)
        await c.send(json.dumps({'id':1,'method':'Emulation.setFocusEmulationEnabled','params':{'enabled':True}}))
        await c.send(json.dumps({'id':2,'method':'Page.navigate','params':{'url':URL}}))
    print(len(ids),'tab thu',flush=True); good=None
    try:
        while time.time()-t0<60 and not good:
            await asyncio.sleep(3)
            for i in ids:
                try:
                    r=await ev(f'ws://127.0.0.1:19210/devtools/page/{i}',"(()=>{const t=document.body.innerText;return {u:location.pathname.slice(0,18),n:t.length,ok:t.includes('Always Fresh')||t.includes('ANH_DAU'),v:document.querySelectorAll('video').length,nf:/not found|does not exist|unavailable/i.test(t)}})()",5)
                    print(round(time.time()-t0),i[:4],r,flush=True)
                    if r and r['ok'] and URL.split('/thread/')[1][:8] in r['u']: good=i
                except Exception as e: print(i[:4],repr(e)[:80],flush=True)
        print('thread:',bool(good),flush=True)
        if not good: return 1
        for i in ids:
            if i!=good: await call(root,'Target.closeTarget',{'targetId':i})
        ids[:]=[good]; ws=f'ws://127.0.0.1:19210/devtools/page/{good}'; last=0
        while time.time()-t0<MAX:
            try:
                v=await ev(ws,dom.VIEWER_VIDEO)
                if isinstance(v,dict) and v.get('src'):
                    d=await ev(ws,dom.fetch_as_base64(v['src']),90)
                    if d and d.get('ok'):
                        b=base64.b64decode(d['b64']); assert b[4:8]==b'ftyp'; open(OUT,'wb').write(b); print('XONG',len(b),v.get('w'),v.get('h'),round(time.time()-t0),'s'); return 0
                elif time.time()-last>150:
                    if last: await ev(ws,'location.reload()'); await asyncio.sleep(10)
                    print('mo',await ev(ws,dom.OPEN_VIDEO_VIEWER),flush=True); last=time.time()
            except AssertionError: print('khong phai mp4')
            except Exception as e: print('loi',repr(e)[:120],flush=True)
            await asyncio.sleep(3)
        print('HET GIO'); return 1
    finally:
        for i in ids: await call(root,'Target.closeTarget',{'targetId':i})
sys.exit(asyncio.run(main()))
