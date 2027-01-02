"""One serial worker. Job plans and receipts live only in the encrypted catalogue."""
import json,threading,time,hashlib
from pathlib import Path
from tempfile import TemporaryDirectory

class StopJob(Exception):pass
class Offline(Exception):pass
active=('waiting','running','offline','locked','confirm')
def dump(v):return json.dumps(v,ensure_ascii=False,separators=(',',':'),sort_keys=True)

class Queue:
    def __init__(self,s):
        self.s=s
        self.current=threading.local()
        self.preview={}
        self.stopping=set()
        self.condition=threading.Condition(s.changes)
        self.pause_requested=set()
        self.paused=set()
        self.meters={}
        self.scheduled=False


    def jobs(self):
        return [json.loads(x['payload']) for x in self.s.sql('select payload from print_jobs order by position')]

    def save(self,j,c=None):
        if c is None:
            with self.s.connect() as db:self.save(j,db)
        else:
            c.execute('insert or replace into print_jobs values(?,?,?)',(j['key'],j['position'],dump(j)))

    def update(self,j,status,text,db=None):
        if db is None:
            with self.s.connect() as c:self.update(j,status,text,c)
            return
        if status in ('done','cancel','failed'):j['finished']=time.time()
        j.update(status=status,text=text)
        self.save(j,db)
        rows=self.jobs()
        if status in ('done','cancel','failed'):
            old=[a for a in rows if a['status'] in ('done','cancel','failed') and a['private']==j['private']]
            for expired in sorted(old,key=lambda x:x['created'])[:-60]:
                db.execute('delete from print_jobs where id=?',(expired['key'],))
        for i in j['ids']:
            related=[a for a in rows if i in a['ids'] and a['status'] in active]
            a=next((x for x in related if x['status']=='running'),related[0] if related else j)
            state={'waiting':'排队中','running':'制作中','done':'已完成','cancel':'已取消','failed':'失败',
                   'confirm':'发送未完成','offline':'已中断','locked':'已中断'}[a['status']]
            db.execute('update books set status=?,progress=? where id=?',(state,a['text'],i))

    def restore(self):
        s=self.s
        s.sql('create table if not exists print_jobs(id text primary key,position integer,payload text)')
        with s.changes,s.connect() as c:
            for j in self.jobs():
                if j['status'] not in active:continue
                if j.get('saved') and not j.get('account'):
                    self.update(j,'done','成品已保存，请查看版本列表。',c)
                elif j.get('account'):
                    if j.get('total') and len(j['sent'])==j['total']:
                        self.update(j,'done','发件服务器已接受全部邮件，Kindle 入库待确认',c)
                    else:self.update(j,'confirm','重启后请核对收件地址和已发送邮件。',c)
                elif j.get('held'):self.update(j,'waiting','已暂缓，等待继续',c)
                elif j['private']:self.update(j,'locked','进入秘密书架后继续',c)
                else:self.update(j,'waiting','恢复排队，等待制作',c)
        self.kick()

    def kick(self):
        with self.s.changes:
            if self.scheduled or not any(j['status']=='waiting' and not j.get('held') for j in self.jobs()):return
            self.scheduled=True
            self.s.run.submit(self.worker_guard)

    def worker_guard(self):
        try:self.work()
        except Exception:
            # An index write failure must not result in automatic retries or a stuck executor.
            with self.s.changes:
                self.scheduled=False
                self.current.job=None
                self.preview.clear()
            raise

    def enqueue(self,kind,ids,rows,plan,request,token=None):
        s=self.s
        books=[s.book(i) for i in ids]
        variants={v['member']:v['groupid'] for v in s.sql('select * from variants')}
        ranges=[[variants.get(r[0],r[0]),r[1],r[2]] for r in rows]
        account=plan.pop('account',None)
        if account:
            plan['destination']=[s.destination_key(account.get(k,'')) for k in ('sender','address')]
            plan['budget']=account['limit']
        # Compare canonical settings, never bearer tokens, account strings or transient state.
        plan=json.loads(json.dumps(plan))
        spec=hashlib.sha256(dump([kind,plan,rows]).encode()).hexdigest()
        existing=self.jobs()
        for b in books:
            if bool(b['private'])!=bool(books[0]['private']):raise s.Problem('请勿跨书架提交。')
        hits=set()
        conflicts=[]
        for other in existing:
            if other['status'] not in active or other['private']!=books[0]['private']:continue
            hit={n for n,(i,a,z) in enumerate(ranges) if any(i==k and a<=v and b<=z for k,b,v in other['ranges'])}
            if not hit:continue
            if other['spec']==spec:raise s.Problem('相同任务已在制作队列中，请点右上角查看。')
            hits.update(hit);conflicts.append(other)
        if hits:
            if kind!='collection' or account or plan.get('replace') or not request.get('queueUI'):
                raise s.Problem('所选章节与队列重叠，请先查看制作队列。')
            if len(hits)<len(rows):return dict(overlap=sorted(hits))
            if any(a['kind']!='collection' or a['ranges']!=ranges or a['plan'].get('replace') or a.get('account') for a in conflicts):
                raise s.Problem('章节范围有重叠，请改选未入队的章节。')
            proof=hashlib.sha256(dump([spec,[a['key'] for a in conflicts]]).encode()).hexdigest()
            if request.get('versionProof')!=proof:
                return dict(versionProof=proof,prior=conflicts[0]['model'],model=plan['opts'].get('model','anime'))
        for b in books:
            if b['status'] in ('排队中','制作中') and not any(b['id'] in a['ids'] and a['status'] in active for a in existing):
                raise s.Problem('原稿正被占用，请稍候。')
        j=dict(key=s.uid(),position=max([x['position'] for x in existing]+[0])+1,
            ids=ids,private=books[0]['private'],kind=kind,rows=rows,ranges=ranges,plan=plan,
            title=books[0]['series'] or books[0]['title'],spec=spec,account=bool(account),
            source={b['id']:[b['digest'],b['loc'],b['pages']] for b in books},
            model=plan.get('opts',{}).get('model','anime'),sent=[],pending=0,saved=[],created=time.time())
        with s.connect() as c:
            self.update(j,'waiting','等待处理 · '+str(len(rows))+' 章',c)
            c.executemany('insert or replace into last_jobs values(?,?)',[(i,time.time()) for i in ids])
        if token:
            cache=s.take_preview(token)
            if not self.scheduled:self.preview[j['key']]=cache
        self.kick()
        return dict(ok=True)

    def checkpoint(self):
        j=getattr(self.current,'job',None)
        if not j:return
        key=j['key']
        with self.condition:
            if key in self.pause_requested:
                self.paused.add(key)
                start=time.monotonic()
                try:
                    self.condition.wait_for(lambda:key not in self.pause_requested or key in self.stopping)
                finally:
                    self.current.idle+=time.monotonic()-start
                    self.paused.discard(key)
            if key in self.stopping:raise StopJob()

    def active_time(self):
        return time.monotonic()-getattr(self.current,'idle',0)

    def pages(self,n,total):
        j=getattr(self.current,'job',None)
        if j:
            with self.condition:
                self.meters[j['key']]=dict(done=n,total=total)
                self.checkpoint()

    def end_pages(self):
        j=getattr(self.current,'job',None)
        if j:
            with self.condition:
                self.checkpoint()
                self.meters.pop(j['key'],None)

    def event(self,status,text):
        j=getattr(self.current,'job',None)
        if not j:return False
        if status=='制作中':self.checkpoint()
        if j['key'] in self.stopping and status=='发送未完成' and not j['pending']:raise StopJob()
        state={'制作中':'running','已完成':'done','发送未完成':'confirm'}.get(status,'failed')
        if state=='failed' and j['key'] in self.stopping:raise StopJob()
        if status=='发送未完成' and not j['pending'] and not j['saved'] and j['kind']!='direct':state='failed'
        with self.s.changes:
            self.update(j,state,text)
        return True

    def commit(self,c,records):
        j=getattr(self.current,'job',None)
        if j:
            j['saved']=[{k:r[k] for k in ('name','digest')} for r in (records[1:] or records)]
            self.save(j,c)

    def check_account(self,j):
        s=self.s
        a=s.recipient()
        p=j['plan']
        if not a.get('address') or p['destination']!=[s.destination_key(a.get(k,'')) for k in ('sender','address')] or a['limit']!=p['budget']:
            raise s.Problem('邮箱或限额已改变，请取消任务并重新确认。')
        return a

    def send(self,n,total,file,address):
        j=getattr(self.current,'job',None)
        s=self.s
        if j:
            if n in j['sent']:return '发件服务器已接受邮件'
            self.check_account(j)
            self.checkpoint()
            if j.get('total',total)!=total:raise s.Problem('分册数已变化，已停止发送。')
            j.update(pending=n,total=total)
            self.save(j)
        result=s.kindle_mail.deliver(file,lambda _:None,address)
        if j and result.startswith('发件服务器已接受邮件'):
            j['sent'].append(n);j['pending']=0;self.save(j)
        elif j and any(hint in result for hint in ('尚未提交','身份验证失败','拒绝了邮件','收件地址有变','附件超出','授权码','编码后超出')):
            j['pending']=0;self.save(j)
        return result

    def resume_saved(self,j,b,account):
        s=self.s
        with TemporaryDirectory(dir=s.sessionpath,prefix='ink-resume-') as tmp:
            todo=j['saved']
            for n,r in enumerate(todo,1):
                if n in j['sent']:continue
                src=s.output_asset(b,r)
                if not s.verified(src,r['digest']):raise s.Problem('成品已变化，请重新选择版本。')
                path=Path(tmp)/(str(n)+'.epub')
                with src.open('rb') as f,path.open('xb') as out:s.shutil.copyfileobj(f,out)
                if not s.verified(path,r['digest']):raise s.Problem('成品校验失败。')
                attach=s.delivery_copy(path,Path(tmp)/('out-'+str(n)),s.delivery_title(b),True)
                if attach.stat().st_size>account['limit']*1000000:raise s.Problem('附件超限，请重新制作。')
                result=self.send(n,len(todo),attach,account['address'])
                if not result.startswith('发件服务器已接受邮件'):raise s.Problem('请核对已发送邮件。')
                s.save_submissions(account['address'],[dict(id=i,start=a,end=z) for i,a,z,*_ in j['rows']],n<len(todo))
            self.event('已完成','发件服务器已接受邮件，Kindle 入库待确认')

    def execute(self,j):
        s=self.s;p=j['plan'];rows=j['rows']
        links={v['member']:v['groupid'] for v in s.sql('select * from variants')}
        if j['ranges']!=[[links.get(i,i),a,z] for i,a,z,*_ in rows]:raise s.Problem('版本关联已改变，请重新选章。')
        self.checkpoint()
        account=self.check_account(j) if j['account'] else {}
        books={}
        for i in j['ids']:
            b=books[i]=s.book(i)
            if b['private']!=j['private'] or j['source'][i]!=[b['digest'],b['loc'],b['pages']]:
                raise s.Problem('原稿或书架已变化，请重新选章。')
            if not b['demo'] and not s.ishere(s.location(b['loc'])):raise Offline()
            if j['kind']!='direct' and not j['saved'] and not b['demo'] and not s.verified(s.folder(b)/b['source'],b['digest']):
                raise s.Problem('原稿校验失败，请检查书库后重新选章。')
        first=books[j['ids'][0]]
        if j['saved']:
            if account:return self.resume_saved(j,first,account)
            return self.event('已完成','成品已保存')
        for i,a,z,*_ in rows:
            if j['kind']!='single' and (a,z) not in set(s.chapter_bounds(books[i]))-s.hidden_ranges(i):
                raise s.Problem('章节已变化，请重新选择。')
        reuse=self.preview.pop(j['key'],None)
        if j['kind']=='direct':
            return s.deliver_existing(j['ids'],dict(p['direct'],**account))
        opts=dict(p['opts'])
        if j['kind']=='single':
            opts['marks']={int(k):v for k,v in rows[0][4].items()}
            return s.produce(first['id'],opts,p['target'],reuse,p.get('reuse',True))
        items=[(books[i],a,z,label,{int(k):v for k,v in marks.items()}) for i,a,z,label,marks in rows]
        s.replacement_record(first,items,p['replace'])
        return s.make_collection(items,opts,p['target'],p['title'],account.get('address',''),reuse,p['replace'],p['reuse'])

    def work(self):
        s=self.s
        while True:
            with s.changes:
                j=next((x for x in self.jobs() if x['status']=='waiting' and not x.get('held')),None)
                if j is None:self.scheduled=False;return
                self.current.job=j
                self.current.idle=0
                self.update(j,'running','正在核对原稿和版本')
            try:self.execute(j)
            except StopJob:
                with s.changes:self.update(j,'cancel','已停止，已保存的成品和已提交邮件保留。')
            except Offline:
                with s.changes:self.update(j,'offline','书库离线，接回后自动重试')
            except Exception as e:
                with s.changes:
                    self.update(j,'confirm' if j['account'] else 'failed',str(e) if isinstance(e,s.Problem) else '任务未完成，请核对原稿和设置。')
            finally:
                with s.changes:
                    key=j['key']
                    self.pause_requested.discard(key)
                    self.paused.discard(key)
                    self.meters.pop(key,None)
                    self.stopping.discard(key);self.preview.pop(key,None)
                    self.current.job=None

    def paused_books(self,private):
        with self.condition:
            if not self.pause_requested:return {}
            return {i:('已暂停' if j['key'] in self.paused else '正在暂停')+' · 在制作队列中继续'
                    for j in self.jobs() if j['private']==private and j['key'] in self.pause_requested and j['status']=='running'
                    for i in j['ids']}

    def release_history(self,i):
        for j in self.jobs():
            if i in j['ids']:
                if j['status'] in active:raise self.s.Problem('请先完成或取消相关任务。')
                self.s.sql('delete from print_jobs where id=?',j['key'])

    def panel(self,d):
        s=self.s
        private=d.get('mode')=='nsfw'
        with s.changes:
            alljobs=self.jobs()
            jobs=[j for j in alljobs if j['private']==private]
            action=d.get('action')
            if action:
                j=next((x for x in jobs if x['key']==d.get('key')),None)
                if not j:raise s.Problem('任务已变化，请刷新。')
                state=j['status']
                key=j['key']
                if action=='pause' and state=='running' and key in self.meters and key not in self.stopping:
                    self.pause_requested.add(key)
                elif action=='continue' and state=='running' and key in self.pause_requested:
                    self.pause_requested.discard(key)
                    self.condition.notify_all()
                elif action in ('hold','release') and state=='waiting':
                    j['held']=action=='hold'
                    self.update(j,'waiting','已暂缓，等待继续' if j['held'] else '等待处理')
                elif action in ('up','down','move') and state=='waiting':
                    waiting=[x for x in jobs if x['status']=='waiting']
                    slots=[x['position'] for x in waiting]
                    pos=waiting.index(j)+(1 if action=='down' else -1)
                    if action=='move':
                        target=next((x for x in waiting if x['key']==d.get('target')),None)
                        if not target or target==j:raise s.Problem('任务顺序已变化，请重试。')
                        waiting.remove(j)
                        pos=waiting.index(target)+int(d.get('after') is True)
                    else:waiting.remove(j)
                    waiting.insert(max(0,pos),j)
                    with s.connect() as c:
                        for other,slot in zip(waiting,slots):
                            if other['position']!=slot:
                                other['position']=slot
                                self.save(other,c)
                elif action=='cancel' and state in active and state!='running':
                    self.preview.pop(j['key'],None);self.update(j,'cancel','已取消，已保存成品和已提交邮件保留。')
                elif action=='stop' and state=='running':
                    self.stopping.add(key)
                    self.pause_requested.discard(key)
                    self.condition.notify_all()
                elif action=='resume' and state=='confirm':
                    account=self.check_account(j)
                    if d.get('address')!=account['address'] or d.get('sender')!=account.get('sender','') or j['pending']:
                        raise s.Problem('请先核对已发送邮件和邮箱设置。')
                    j.pop('held',None)
                    self.update(j,'waiting','等待继续发送')
                elif action=='dismiss' and state not in active:
                    s.sql('delete from print_jobs where id=?',j['key'])
                else:raise s.Problem('任务状态已更新，请刷新。')
            for j in jobs:
                if j['status']=='locked' or (j['status']=='offline' and all(s.ishere(s.location(x[1])) for x in j['source'].values())):
                    self.update(j,'waiting','等待恢复')
            self.kick()
            jobs=[j for j in self.jobs() if j['private']==private]
            result=[]
            for j in jobs:
                item={k:j[k] for k in ('key','title','status','text','model','kind','account','pending','sent','created')}
                key=j['key']
                item.update(owner=j['ids'][0],finished=j.get('finished'),held=j['status']=='waiting' and bool(j.get('held')))
                if j['status']=='running':
                    item.update(meter=self.meters.get(key),pausing=key in self.pause_requested,paused=key in self.paused)
                item.update(stopping=j['key'] in self.stopping,labels=[r[3] for r in j['rows']],total=j.get('total'))
                if j['plan'].get('web'):
                    item['web']=True
                    item['webCount']=len(j['saved'])
                opts=j['plan'].get('opts',{})
                if opts:
                    if opts.get('clean') is False:item['model']='off'
                    item['method']={'off':'不超分','anime':'Anime4K','cugan':'Real-CUGAN SE','fast':'OpenComic 快速','balanced':'OpenComic 均衡'}[item['model']]
                    cap='190 MB' if j['plan']['target']=='web' else str(j['plan'].get('budget',34))+' MB'
                    item['limit']=cap+' · '+{'compress':'压成一本','split':'按大小分册'}.get(opts.get('strategy'),'自动')
                result.append(item)
            return dict(jobs=result,blocked=any(x['status']=='running' and x['private']!=private for x in alljobs) and any(j['status']=='waiting' for j in jobs))
