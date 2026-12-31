"""A serial queue for already accepted attachments. No mail or upload implementation here."""
import html,re,time,threading,unicodedata,uuid,json
from urllib.parse import urljoin,urlsplit
from pathlib import Path
DOCS='https://www.amazon.com/hz/mycd/digital-console/contentlist/pdocs/dateDsc/'
HOME='https://www.amazon.com/hz/mycd/myx#/home/content/collection/modDateDsc/'
def norm(s):return ' '.join(unicodedata.normalize('NFC',html.unescape(s)).split())
class Login(Exception):pass
class Wait(Exception):pass
class Manual(Exception):pass
def rx(pattern):return re.compile('^(?:'+pattern+')$',re.I)
def only(loc,issue='网页控件不唯一，请打开 Edge 核对'):
    loc=loc.filter(visible=True)
    if loc.count()!=1:raise Manual(issue)
    return loc.first
def safe_url(url):
    u=urlsplit(url)
    return u.scheme=='https' and u.netloc=='www.amazon.com' and u.path.startswith('/hz/mycd/')
def guard(p):
    if not safe_url(p.url):raise Login()
    if p.locator('input[type=password], #captchacharacters').filter(visible=True).count():raise Login()
    if p.get_by_text(rx(r'I am human|Continue shopping|Verify you are human|Enter the characters you see below|Sign in or create account')).filter(visible=True).count():raise Login()
def visit(p,url):
    if not safe_url(url):raise Manual('未确认亚马逊内容管理页面')
    p.goto(url,wait_until='domcontentloaded',timeout=32000)
    guard(p)
def searchbox(p):
    for _ in range(30):
        guard(p)
        q=p.get_by_role('combobox',name=rx('Search your content|搜索您的内容|搜索内容'))
        if q.count()==1 and q.is_visible():return q
        p.wait_for_timeout(400)
    raise Wait('文档列表加载超时')
def dialog(p,stem):
    visit(p,DOCS)
    q=searchbox(p)
    token=re.search(r'-[ABC]-([0-9a-f]{10,16})(?:-|$)',stem)
    if not token:raise Manual('成品缺少唯一版本编号')
    q.fill(token[1]);q.press('Enter')
    # Match the complete rendered title, including the part and version, never the first search hit.
    exact=rx(re.escape(norm(stem))+r'(?:\.epub)?')
    locator=p.get_by_text(exact).filter(visible=True)
    for _ in range(25):
        guard(p)
        if locator.count()>1:raise Manual('云端有多个同名版本，请核对')
        if locator.count()==1:
            row=locator.locator('xpath=ancestor::*[self::tr or @role="row"][1]')
            if not row.count():row=locator.locator('xpath=ancestor::*[.//button[normalize-space(.)="More actions"]][1]')
            more=only(row.get_by_role('button',name=rx('More actions|更多操作')),'未定位到这一册的操作菜单')
            if not exact.fullmatch(norm(locator.inner_text())):raise Manual('云端标题已变更')
            more.click()
            menu=p.get_by_role('menuitem',name=re.compile(r'^(Add or Remove from Collection|添加到收藏夹或从中移除)',re.I))
            menu.first.wait_for(state='visible',timeout=5000)
            item=only(menu)
            label=html.unescape(item.get_attribute('aria-label') or '')
            if ',' in label and token[1] not in label:raise Manual('操作菜单与目标版本不一致')
            item.click()
            box=p.get_by_role('dialog',name=rx('Add or Remove from Collection|添加到收藏夹或从中移除'))
            box.wait_for(state='visible',timeout=6500)
            box.get_by_role('button',name=rx('Make Changes|保存更改|确认更改')).wait_for(state='visible',timeout=6000)
            guard(p);return box
        p.wait_for_timeout(500)
    raise Wait('等待 Kindle 云端入库')
def selections(p,box,name):
    # The dialog can show only a subset. Never guess a collection by its position.
    search=box.locator('input[type=search],input[placeholder*="Search" i]').filter(visible=True)
    if search.count()==1:
        search.fill(name);p.wait_for_timeout(750)
    for _ in range(30):
        guard(p)
        check=box.get_by_role('checkbox',name=name,exact=True)
        if check.count()>1:raise Manual('发现同名收藏夹，请在亚马逊核对')
        if check.count()==1:return check.first
        words=box.get_by_text(name,exact=True).filter(visible=True)
        if words.count()>1:raise Manual('发现多个同名收藏夹')
        if words.count()==1:
            parent=words.locator('xpath=ancestor-or-self::*[.//input[@type="checkbox"] or .//*[@role="checkbox"]][1]')
            checks=parent.get_by_role('checkbox')
            if checks.count()==1:return checks.first
            raise Manual('无法确认收藏夹复选框')
        nxt=box.get_by_role('button',name=rx('Next|Next page|下一页')).filter(visible=True)
        if nxt.count()!=1 or not nxt.is_enabled():return None
        nxt.click();p.wait_for_timeout(700)
    raise Manual('收藏夹列表过长，请手动确认')
def create(p,box,name,reserve):
    link=box.get_by_role('link',name=rx('Collections page|收藏夹页面'))
    url=urljoin(p.url,link.get_attribute('href')) if link.count()==1 else HOME
    if not safe_url(url) or 'collection' not in url.lower():raise Manual('无法确认收藏夹页面')
    visit(p,url)
    create=rx(r'\+?\s*(?:Create (?:a )?(?:New )?Collection|New Collection|新建收藏夹|创建收藏夹)')
    opener=p.get_by_text(create).filter(visible=True)
    for _ in range(28):
        guard(p)
        if opener.count():break
        p.wait_for_timeout(400)
    if p.get_by_text(name,exact=True).filter(visible=True).count():
        raise Manual('亚马逊已有该收藏夹，文档窗口暂未列出，请核对后重试')
    only(opener,'亚马逊未显示新建入口，请先在 Edge 新建同名收藏夹').click()
    p.get_by_role('dialog').filter(visible=True).first.wait_for(state='visible',timeout=5500)
    form=only(p.get_by_role('dialog').filter(visible=True),'请在 Edge 核对新建收藏夹窗口')
    field=only(form.locator('input:not([type]),input[type=text]'))
    field.fill(name)
    if field.input_value()!=name:raise Manual('收藏夹名称超出亚马逊限制')
    guard(p)
    submit=only(form.get_by_role('button',name=rx('Create|Create Collection|Create New Collection|Save|创建|保存')))
    if not submit.is_enabled():raise Manual('收藏夹名称不可用')
    reserve()
    submit.click()
    form.wait_for(state='hidden',timeout=9000)
    guard(p)
def archive(p,stem,name,may_create,reserve):
    box=dialog(p,stem)
    cb=selections(p,box,name)
    if cb is None:
        if not may_create:raise Wait('等待新收藏夹同步，未重复创建')
        create(p,box,name,reserve)
        box=dialog(p,stem);cb=selections(p,box,name)
        if cb is None:raise Wait('等待新收藏夹同步')
    if cb.is_checked():return
    guard(p)
    cb.check(timeout=4500)
    if not cb.is_checked():raise Manual('未能确认勾选状态')
    guard(p)
    only(box.get_by_role('button',name=rx('Make Changes|保存更改|确认更改'))).click()
    box.wait_for(state='hidden',timeout=9500)
    guard(p)
    cb=selections(p,dialog(p,stem),name)
    if cb is None or not cb.is_checked():raise Wait('归档后复核中')
class Queue:
    def __init__(self,sql,home):
        self.sql=sql;self.profile=home/'AmazonEdge'
        self.wake=threading.Event();self.show=threading.Event()
        self.start_lock=threading.Lock();self.thread=None
        sql("""create table if not exists archive_jobs(id text primary key,book text,stem text unique,folder text,
           state text,detail text,due real,tries integer,added real)""")
        sql('create table if not exists made_folders(name text primary key,stamp real)')
        sql("update archive_jobs set state='waiting',detail='恢复入库核对' where state='checking'")
    def start(self):
        with self.start_lock:
            if self.thread is None:
                self.thread=threading.Thread(target=self.run,daemon=True);self.thread.start()
        self.wake.set()
    def accepted(self,book,stem,folder):
        if not folder:return
        self.sql("insert or ignore into archive_jobs values(?,?,?,?,'waiting','等待 Kindle 云端入库',?,0,?)",
                 uuid.uuid4().hex,book,stem,folder,time.time()+40,time.time())
        self.wake.set()
    def listing(self):
        return self.sql('select id,book,stem,folder,state,detail from archive_jobs order by added desc')
    def retry(self,job):
        self.sql("update archive_jobs set state='waiting',tries=0,due=0,detail='重新核对归档，不重发邮件' where id=? and state in ('manual','login','waiting')",job)
        self.start()
    def login(self):
        self.show.set();self.start()
    def state(self,j,s,msg,delay=0):
        self.sql('update archive_jobs set state=?,detail=?,due=?,tries=tries+1 where id=?',s,msg,time.time()+delay,j['id'])
    def step(self,j,p):
        self.sql("update archive_jobs set state='checking',detail='核对个人文档和收藏夹' where id=?",j['id'])
        try:
            name=j['folder']
            def reserve():
                self.sql('insert into made_folders values(?,?)',name,time.time())
            archive(p,j['stem'],name,not self.sql('select 1 from made_folders where name=?',name),reserve)
            self.state(j,'done','已归档')
        except Login:self.state(j,'login','需要登录或人工验证')
        except Manual as e:self.state(j,'manual',str(e))
        except Exception as e:
            if p:
                try:guard(p)
                except Login:self.state(j,'login','需要登录或人工验证');return
                except Exception:pass
            msg=str(e) if isinstance(e,Wait) else '暂时无法核实亚马逊页面'
            delays=[45,90,180,300,600,1200,2400,3600]
            if j['tries']>=len(delays):self.state(j,'manual',msg+'，请手动重试')
            else:self.state(j,'waiting',msg+'，稍后自动重试',delays[j['tries']])
    def interact(self,ctx):
        p=ctx.new_page();p.set_default_timeout(8500)
        try:
            p.goto(DOCS,wait_until='domcontentloaded',timeout=35000);p.bring_to_front()
            for _ in range(600):
                if p.is_closed():break
                try:
                    guard(p)
                    if p.get_by_role('combobox',name=rx('Search your content|搜索您的内容|搜索内容')).is_visible():
                        self.sql("update archive_jobs set state='waiting',detail='已登录，等待复核',tries=0,due=0 where state='login'")
                        p.wait_for_timeout(1700);break
                except Login:pass
                p.wait_for_timeout(1000)
        finally:
            if not p.is_closed():p.close()
    def run(self):
        from playwright.sync_api import sync_playwright
        while True:
            self.wake.wait(6);self.wake.clear()
            manual=self.show.is_set()
            jobs=self.sql("select * from archive_jobs where state='waiting' and due<=? order by added limit 5",time.time())
            if not manual and not jobs:continue
            if not manual and self.sql("select 1 from archive_jobs where state='login'"):
                self.sql("update archive_jobs set state='login',detail='需要登录或人工验证' where state='waiting' and due<=?",time.time())
                continue
            if manual:self.show.clear()
            try:
                with sync_playwright() as driver:
                    ctx=driver.chromium.launch_persistent_context(str(self.profile),channel='msedge',headless=not manual,locale='en-US',accept_downloads=False)
                    try:
                        if manual:self.interact(ctx)
                        else:
                            for j in jobs:
                                if self.show.is_set():break
                                page=ctx.new_page();page.set_default_timeout(8500)
                                try:self.step(j,page)
                                finally:page.close()
                                if self.sql("select 1 from archive_jobs where state='login'"):break
                    finally:ctx.close()
            except Exception:
                if not manual:
                    for j in jobs:
                        if self.sql("select 1 from archive_jobs where id=? and state in ('waiting','checking') and due<=?",j['id'],time.time()):
                            self.state(j,'manual','独立 Edge 启动失败或已关闭，请重试')
