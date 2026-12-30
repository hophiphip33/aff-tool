"""Mở lần lượt các chat gần đây của server (tab tạm), tìm chat VIDEO theo từ khóa; ghi {mã: [url, context]}."""
import asyncio,json,sys,time,urllib.request,websockets
sys.stdout.reconfigure(encoding='utf-8')
OUT=sys.argv[1]; WANT=dict(a.split('=',1) for a in sys.argv[2:]); B='http://127.0.0.1:19210'
get=lambda p: json.load(urllib.request.urlopen(B+p,timeout=5))
class S:
    def __init__(s,ws): s.u=ws; s.n=0
    async def __aenter__(s): s.c=await websockets.connect(s.u,max_size=None); return s
    async def __aexit__(s,*a): await s.c.close()
    async def __call__(s,m,p=None,t=10):
        s.n+=1; i=s.n; await s.c.send(json.dumps({'id':i,'method':m,'params':p or {}}))
        while True:
            r=json.loads(await asyncio.wait_for(s.c.recv(),t))
            if r.get('id')==i: return r.get('result',{})
async def main():
    async with S(get('/json/version')['webSocketDebuggerUrl']) as root:
        ctx={t['targetId']:t.get('browserContextId') for t in (await root('Target.getTargets'))['targetInfos']}
        urls={}
        for t in get('/json'):
            if t['type']!='page': continue
            async with S(t['webSocketDebuggerUrl']) as p:
                for e in (await p('Page.getNavigationHistory')).get('entries',[]):
                    if '/thread/' in e['url'] and '/new' not in e['url']: urls[e['url']]=ctx.get(t['id'])
        json.dump(urls,open(OUT+'.all','w')); print(len(urls),'chat'); found={}; sem=asyncio.Semaphore(4)
        async def look(u,x):
            async with sem:
                i=(await root_new(x)); r=None
                try:
                    async with S(f'ws://127.0.0.1:19210/devtools/page/{i}') as p:
                        await p('Emulation.setFocusEmulationEnabled',{'enabled':True}); await p('Page.navigate',{'url':u})
                        for _ in range(8):
                            await asyncio.sleep(1.5)
                            js="(()=>{const t=document.body?document.body.innerText.normalize('NFC'):'';return {n:t.length,v:t.includes('ANH_DAU'),k:"+json.dumps(list(WANT.values()))+".filter(x=>t.includes(x))}})()"
                            r=(await p('Runtime.evaluate',{'expression':js,'returnByValue':True}))['result'].get('value')
                            if r and r['v']: break
                except Exception as e: r=repr(e)[:80]
                finally:
                    async with S(get('/json/version')['webSocketDebuggerUrl']) as q: await q('Target.closeTarget',{'targetId':i})
                print(u.split('/thread/')[1][:8],r,flush=True)
                if isinstance(r,dict) and r['v']:
                    for c,k in WANT.items():
                        if k in r['k']: found.setdefault(c,[]).append(u)
        async def root_new(x):
            async with S(get('/json/version')['webSocketDebuggerUrl']) as q: return (await q('Target.createTarget',{'url':'about:blank','browserContextId':x,'background':True}))['targetId']
        await asyncio.gather(*[look(u,x) for u,x in urls.items()])
        print(found); json.dump(found,open(OUT,'w'))
asyncio.run(main())
