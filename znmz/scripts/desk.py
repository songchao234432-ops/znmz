"""终南木作·单文员本地台账。Python 3.10+ 标准库。只从 stdin 读一条 JSON，不联网、不发布。"""
import json, sys, sqlite3, calendar, re, unicodedata, datetime as dt
from pathlib import Path
from collections import Counter

def require(ok,msg):
    if not ok: raise ValueError(msg)

def fields(o,names):
    for k in names.split():
        require(isinstance(o.get(k),str) and o[k].strip(),'缺少有效字段 '+k)

def day(d):
    require(dt.date.fromisoformat(d).isoformat()==d,'日期格式应为 YYYY-MM-DD')
    return d

def platform(p):
    p=''.join(unicodedata.normalize('NFKC',p).lower().split())
    p={'头条':'今日头条','头条号':'今日头条','今日头条号':'今日头条','微信公众号':'公众号','微信公众平台':'公众号','微信视频号':'视频号','抖音号':'抖音','小红书号':'小红书','b站':'哔哩哔哩'}.get(p,p)
    require(p not in ('','待定','无','未知','其他','待确认','待补'),'平台未定')
    return p

def key(x):
    fields(x,'platform account');return platform(x['platform']),x['account'].strip()

def pending(value):
    # Reject explicit missing-evidence markers. This cannot authenticate a document.
    s=''.join(unicodedata.normalize('NFKC',value).casefold().split()).strip('【】[]()。.!！')
    if s in {'无','暂无','未知','未定','空','待定','-','—','/','n/a','none','null','todo','tbd'}:return True
    return bool(re.match(r'^(?:(?:图片|成图|成片|素材|平台|平台规则|授权|权限|凭据|来源|实拍)[:：]?)?(?:(?:尚|暂)?未(?:提供|取得|获得|核|实拍|授权|确认|上传|完成|拍摄|制作|提交)|待(?:补|配|核|确认|制作|提供|上传|拍|授权)|暂无(?:图|授权|凭据|成片)|占位)',s))

class Desk:
    def __init__(self):
        self.auth={};self.jobs={};self.lessons={};self.facts={}
    def apply(self,x):
        op=x['op']
        if op=='grant':
            fields(x,'who role identity evidence');k=key(x)
            require(x.get('consent') is True and x['identity'] in ('个人','官方'),'缺少本人同意或官方授权')
            old=self.auth.get(k)
            if old:
                require(old['identity']==x['identity'] and (x['identity']=='官方' or old['who']==x['who']),'私人号不可移交或改归属')
                require(not old['active'] or (old['who']==x['who'] and old['role']==x['role']),'调岗或换负责人须先撤销原授权')
            self.auth[k]={**x,'active':True}
        elif op=='revoke':
            fields(x,'reason');k=key(x);a=self.auth[k];a['active']=False
            for t in self.jobs.values():
                if key(t)==k and not t['sent']:t['paused']=x['reason']
        elif op=='plan':
            require(isinstance(x['rows'],list) and x['rows'],'无计划行')
            for r in x['rows']:
                fields(r,'id day who topic form');day(r['day']);k=key(r);a=self.auth[k]
                require(a['active'] and a['who']==r['who'],'未获该账号授权')
                require(r['form'] in ('文章','图集','视频'),'未知形式')
                base={k:r[k] for k in ('id','day','who','topic','form')};base.update(platform=k[0],account=k[1]);uid=r['id']
                require(uid not in self.lessons and uid not in self.facts,'不能使用资料编号建任务')
                if uid in self.jobs:
                    require(all(self.jobs[uid][i]==v for i,v in base.items()),'同一编号内容不同，拒绝覆盖');continue
                require(not any(all(t[i]==base[i] for i in base if i!='id') and not t['paused'] for t in self.jobs.values()),'同一任务疑似重复')
                self.jobs[uid]=dict(base,identity=a['identity'],paused=None,sent=None,readings=[],version=0,review=None,draft=None,transferred=False)
        elif op=='pause':
            fields(x,'reason');t=self.jobs[x['id']];require(not t['sent'],'实发历史不能暂停');t['paused']=x['reason']
        else:return self.more(x)
        return {'recorded':op}
    def daily(self,d):
        day(d);tasks=[t for t in self.jobs.values() if t['day']==d or t['sent']==d]
        planned=sorted({t['platform'] for t in tasks if t['day']==d and not t['paused']})
        published=sorted({t['platform'] for t in tasks if t['sent']==d})
        return dict(planned=planned,published=published,planned_gap=max(0,3-len(planned)),published_gap=max(0,3-len(published)),tasks=tasks)
    def roster(self,start,end):
        first=dt.date.fromisoformat(day(start));span=(dt.date.fromisoformat(day(end))-first).days
        require(0<=span<31,'一次查一至三十一天')
        days={};rows=[]
        for n in range(span+1):
            d=(first+dt.timedelta(days=n)).isoformat();a=self.daily(d);tasks=a.pop('tasks');days[d]=a
            for t in tasks:
                if t['day']!=d and start<=t['day']<=end:continue
                v=(t['review'] or {}).get('verdict')
                if t['sent']:s='已确认实发'
                elif t['paused']:s='已暂停'
                elif not t['draft']:s='待写'
                elif v in ('退回','待补'):s=v
                elif self.audit(t,t['draft']) or t.get('issues'):s='待补或复核'
                elif v!='通过':s='待独立审核'
                elif t['transferred']:s='已转交，实发未确认'
                else:s='审核通过，待转交'
                rows.append(dict({k:t[k] for k in ('id','who','day','account','identity','platform','topic','form','version','sent')},
                    status=s,alert=t.get('alert',[]),transferred=t['transferred'],paused=t['paused'],verdict=v))
        return dict(days=days,rows=rows)
    def month(self,m):
        start=dt.date.fromisoformat(m+'-01');days={m+f'-{i:02d}':self.daily(m+f'-{i:02d}') for i in range(1,calendar.monthrange(start.year,start.month)[1]+1)}
        return dict(gaps={d:s['planned_gap'] for d,s in days.items() if s['planned_gap']},actual_gaps={d:s['published_gap'] for d,s in days.items() if s['published_gap']},by_person=Counter(t['who'] for t in self.jobs.values() if t['day'][:7]==m and not t['paused']))
    def audit(self,t,x):
        issues=[]
        def need(o,k):
            if not isinstance(o.get(k),str) or not o[k].strip():issues.append('缺 '+k)
            elif not getattr(self,'replaying',False) and k in ('asset','rights','platform_check','footage') and pending(o[k]):
                issues.append('缺 '+k)
        for k in ['title','body','author','idea','platform_check']:need(x,k)
        text=x.get('title','')+'\n'+x.get('body','')+'\n'+x.get('caption','')
        for pat,note in [(r'【(?:插图|封面|待补|占位|审核)|生图提示词|内部立意|待审核|合规自检','发布文字混入编辑说明'),(r'1[3-9]\d{9}|加微信|扫码下单|私信我|https?://','核查隐私或引流'),(r'全网最低|零甲醛|绝对安全|百分百保证|终身免费','核查夸大承诺')]:
            if re.search(pat,text,re.I):issues.append(note)
        if not x.get('facts') and re.search('质保|检测报告|工厂直营|[0-9]+元|免费送|承诺|本店采用',text):issues.append('缺可核事实依据')
        require(isinstance(x.get('facts'),list),'facts 须为清单')
        for fid in x['facts']:
            f=self.facts.get(fid)
            if not f or not f['active'] or not (f['since']<=t['day']<=f['until']):issues.append('事实未核或不在有效期')
        imgs=x.get('images',[]);require(isinstance(imgs,list),'images 须为列表')
        if t['form']=='视频':
            for k in ['shoot','caption','footage','rights']:need(x,k)
            if imgs or '生图提示词' in x.get('shoot',''):issues.append('视频不套文章图位')
        else:
            if not imgs or imgs[0].get('at')!=0:issues.append('缺封面或首图')
            last=-1
            for i,im in enumerate(imgs):
                for k in ['guide','asset','rights']:need(im,k)
                at=im['at'];require(type(at)==int,'图序必须为整数')
                if at<=last or (t['form']=='图集' and at!=i) or (t['form']=='文章' and at>len(re.split(r'\n\s*\n',x['body'].strip()))):issues.append('图位次序或段落不符')
                last=at
                if im['kind']=='实证':
                    if im.get('prompt') or im.get('real') is not True:issues.append('实证须授权实拍，禁用生成词')
                elif im['kind']=='示意':
                    need(im,'prompt')
                    if im.get('label') is not True:issues.append('核实示意标识')
                elif im['kind']=='实拍':
                    if im.get('real') is not True or im.get('prompt'):issues.append('核实实拍来源')
                else:issues.append('未知素材类型')
        if any(q['id']!=t['id'] and q.get('draft') and q['draft'].get('body','').strip()==x.get('body','').strip() for q in self.jobs.values()):issues.append('其他任务有相同正文，须查重')
        return list(dict.fromkeys(issues))
    def propose(self,x):
        m=x['month'];gaps=self.month(m)['gaps'];allowed={platform(p) for p in x['platforms']}
        current=[t for t in self.jobs.values() if t['day'][:7]==m and not t['paused']]
        load=Counter(t['who'] for t in current);freq=Counter(t['platform'] for t in current)
        pool=[(p,acc,a['who']) for (p,acc),a in self.auth.items() if p in allowed and a['active']]
        used={t['topic'] for t in current};entries=[];missing={};seq=len(self.jobs)
        for d,short in gaps.items():
            present={t['platform'] for t in current if t['day']==d}
            busy={t['who'] for t in current if t['day']==d}
            yesterday=(dt.date.fromisoformat(d)-dt.timedelta(days=1)).isoformat()
            recent={t['who'] for t in current if t['day']==yesterday}
            for j in range(short):
                found=None
                for p,acc,w in sorted(pool,key=lambda a:(a[0] in present,a[2] in busy,freq[a[0]],load[a[2]],a[2] in recent,a)):
                    if p in present or d in x.get('off',{}).get(w,[]):continue
                    for idea in x['topics']:
                        fields(idea,'topic form')
                        if idea['form'] not in ('文章','视频','图集') or idea['topic'] in used:continue
                        if 'platform' in idea and platform(idea['platform'])!=p:continue
                        if 'who' in idea and idea['who']!=w:continue
                        found=idea;break
                    if found:break
                if not found:missing[d]=short-j;break
                seq+=1
                while any(f'{d}:{seq}' in pool for pool in (self.jobs,self.lessons,self.facts)):seq+=1
                row=dict(id=f'{d}:{seq}',platform=p,account=acc,who=w,day=d,form=found['form'],topic=found['topic'])
                entries.append(row);current.append(row);used.add(found['topic']);present.add(p);busy.add(w);load[w]+=1;freq[p]+=1
        return dict(rows=entries,gaps=missing,by_person=load)
    def knowledge(self,x):
        op=x['op'];uid=x['id']
        if op in ('fact','learn'):require(uid not in self.jobs and uid not in self.facts and uid not in self.lessons,'编号已存在，禁止覆盖')
        if op=='fact':
            fields(x,'claim scope owner evidence since until')
            require(x.get('confirmed') is True and day(x['since'])<=day(x['until']),'缺确认或日期不符')
            self.facts[uid]=dict(x,active=True)
        elif op=='withdraw':
            fields(x,'reason');self.facts[uid]['active']=False
        elif op=='learn':
            fields(x,'scope lesson source evidence');require(self.jobs[x['source']]['draft'],'须关联原稿')
            self.lessons[uid]=dict(x,state='待验证')
        else:
            fields(x,'approver evidence state');l=self.lessons[uid]
            require(x['state'] in ('采用','停用'),'未知状态')
            if x['state']=='采用':
                a=self.jobs[l['source']];b=self.jobs[x['trial']]
                require(b['draft'] and a['topic']!=b['topic'] and b['draft']['body']!=a['draft']['body'],'须有不同选题的复验稿')
            l.update(state=x['state'],decision=x)
        return {'recorded':op}
    def more(self,x):
        op=x['op'];fields(x,'id');uid=x['id']
        if op in ('fact','withdraw','learn','decide'):return self.knowledge(x)
        t=self.jobs[uid]
        if op=='publish':
            fields(x,'actual evidence');date=day(x['actual'])
            if t['sent']:
                require(date==t['sent'],'已记录其他实发日，人工核对');return {'duplicate':True,'alert':t['alert']}
            t['sent']=date;t['alert']=[]
            if not t['review'] or t['review']['verdict']!='通过':t['alert'].append('缺通过记录，需核查')
            if t['paused'] or not self.auth[key(t)]['active']:t['alert'].append('暂停或撤权后实发，需核查')
            if t['draft'] and (self.audit(t,t['draft']) or date!=t['day']):t['alert'].append('实发时间或依据变化，复核适用范围')
            return {'actual':date,'alert':t['alert']}
        if op=='metrics':
            fields(x,'window evidence');require(t['sent'] and type(x['views'])==int and x['views']>=0,'须有实发且阅读量有效');t['readings'].append(x);return {'views':x['views']}
        require(not t['paused'] and not t['sent'] and self.auth[key(t)]['active'],'任务已暂停、已发或无授权')
        if op=='draft':
            issues=self.audit(t,x);t.update(version=t['version']+1,draft=x,review=None,transferred=False,issues=issues)
            return {'version':t['version'],'issues':issues,'status':'退回或待补' if issues else '待独立审核'}
        require(t['draft'] and type(x.get('version'))==int and x['version']==t['version'],'版本不一致，请读最新稿')
        issues=self.audit(t,t['draft'])
        if op=='review':
            fields(x,'reviewer evidence verdict meaning proof reason')
            require(x['reviewer'].strip()!=t['draft']['author'].strip(),'主笔不能自批')
            require(x['verdict'] in ('退回','待补','通过'),'未知结论')
            if x['verdict']=='通过':require(not issues and not t['issues'],'机检问题未清，重交修订稿')
            t.update(review=x,transferred=False);return {'recorded':x['verdict']}
        if op=='transfer':
            require(not issues and t['review'] and t['review']['verdict']=='通过','待独审或依据变化')
            if t['transferred']:return {'duplicate':True,'transferred':True,'published':False}
            t['transferred']=True;return {'transferred':True,'published':False}
        raise ValueError('不支持的操作')

def workspace(con, root, x, selected):
    # A paired marker detects accidental project mixing. It is not authentication.
    import uuid
    marker=root/'.znmz-project'
    require(not marker.is_symlink(),'工作区标记不能是链接')
    present=con.execute("SELECT 1 FROM sqlite_master WHERE type='table' AND name='workspace_id'").fetchone()
    tag=con.execute('SELECT tag FROM workspace_id WHERE slot=1').fetchone()[0] if present else None
    if x['op']=='bind':
        require(not selected and x.get('confirm') is True,'由部署人员指定已核对的资料区，仅首次绑定')
        if tag is None:
            require(not marker.exists(),'旧标记尚在，先核对原库')
            tag=uuid.uuid4().hex
            con.execute('CREATE TABLE workspace_id(slot INTEGER PRIMARY KEY CHECK (slot=1), tag TEXT NOT NULL)')
            con.execute('INSERT INTO workspace_id VALUES(1,?)',(tag,));con.commit()
        if not marker.exists():
            with marker.open('x',encoding='ascii') as f:f.write(tag)
    if selected or present or marker.exists():
        require(tag and marker.is_file() and marker.stat().st_size==32 and marker.read_text(encoding='ascii')==tag,
                '未绑定或资料库与当前项目不符，拒绝读写；请核对原工作区')
    return bool(tag)

def receipt(root,x,tag,t):
    # Match the reviewer's saved decision; this does not authenticate the human or model.
    name=x['receipt']
    require(isinstance(name,str) and re.fullmatch('[A-Za-z0-9_-]{1,72}',name),'无效回执代号')
    folder=root/'独审';file=folder/(name+'.json')
    require(folder.resolve()==folder and not folder.is_symlink() and file.is_file() and not file.is_symlink()
            and file.resolve()==file and file.stat().st_size<=65536,'未找到本项目独审原件或文件不合规')
    data=json.loads(file.read_text(encoding='utf-8-sig'))
    keys='reviewer meaning proof verdict reason evidence alignment source'
    require(type(data) is dict and set(data)==set(keys.split())|{'id','version','workspace','materials','rights_checked','platform_checked'},'回执字段不完整或含多余资料')
    fields(data,keys)
    require(t['draft'] and t['id']==data['id'] and type(data['version']) is type(x['version']) is int
            and data['version']==x['version']==t['version'] and data['workspace']==tag,'回执不是本项目本版')
    def ident(s):return ''.join(unicodedata.normalize('NFKC',s).casefold().split())
    require(ident(data['reviewer'])!=ident(t['draft']['author']) and data['source'] in ('独立会话','人工'),'不接受自审或不明来源')
    checks=[data[k] for k in ('materials','rights_checked','platform_checked')]
    require(all(type(v) is bool for v in checks) and (data['verdict']!='通过' or all(checks)),'素材、权限与平台未全部核对')
    return dict(data,op='review',receipt=name)

def handle(root,x,selected=False):
    require(root.is_dir() and not root.is_relative_to(Path(__file__).resolve().parents[1]),'须指定 Skill 目录外已有的获准业务区')
    db=root/'znmz.db';op=x['op'];fresh=op=='init'
    require(not db.is_symlink(),'不接受链接数据库')
    if fresh:
        require(not selected and not (root/'.znmz-project').exists(),'不得在未指定位置或残留标记处创建资料库')
        with db.open('xb'):pass
    else:require(db.is_file(),'未找到运营库，不能当成空记录')
    rd=op in ('blind','roster','day','month','recall','history','propose')
    con=sqlite3.connect(db.as_uri()+('?mode=ro' if rd else '?mode=rw'),uri=True,timeout=5)
    try:
        con.execute('BEGIN' if rd else 'BEGIN IMMEDIATE')
        if fresh:
            con.execute('CREATE TABLE events(seq INTEGER PRIMARY KEY, at TEXT DEFAULT CURRENT_TIMESTAMP, payload TEXT NOT NULL)');con.execute('PRAGMA user_version=1');con.commit();return {'created':True}
        require(con.execute('PRAGMA user_version').fetchone()[0]==1,'不兼容的资料版本，停止写入')
        bound=workspace(con,root,x,selected)
        if op=='bind':return {'bound':bound}
        st=Desk();st.replaying=True
        used_receipts=set()
        for (s,) in con.execute('SELECT payload FROM events ORDER BY seq'):
            event=json.loads(s);st.apply(event)
            if event['op']=='review' and isinstance(event.get('receipt'),str):used_receipts.add(event['receipt'].casefold())
        # Old passes remain historical facts. Re-check the active draft before release.
        st.replaying=False
        if op=='propose':return st.propose(x)
        if op=='blind':
            require(bound,'请先核对绑定的工作区')
            t=st.jobs[x['id']];g=t['draft']
            require(g and not t['paused'] and not t['sent'] and type(x['version']) is int and t['version']==x['version'],'不是当前可审稿件')
            packet={k:t[k] for k in ('id','version','form','identity','platform','topic')}
            packet.update({k:g[k] for k in ('title','body','shoot','caption') if k in g})
            packet['images']=[{k:i[k] for k in ('at','kind','guide','label') if k in i} for i in g.get('images',[])]
            packet['workspace']=con.execute('SELECT tag FROM workspace_id').fetchone()[0]
            return packet
        if bound and op=='review':raise ValueError('已绑定项目须收独审回执，不接受直接签字')
        if op=='accept_review':
            require(bound,'须核对已绑定的资料库');t=st.jobs[x['id']]
            tag=con.execute('SELECT tag FROM workspace_id').fetchone()[0]
            x=receipt(root,x,tag,t);op='review'
            if x==t['review']:return dict(duplicate=True,written=False,recorded=x['verdict'])
            require(x['receipt'].casefold() not in used_receipts,'回执已用过，不覆盖后续结论，须独审另存')
        if bound and op=='transfer':
            t=st.jobs[x['id']];review=t['review'] or {}
            require(review.get('receipt'),'本版缺独审回执，需重新核查')
            tag=con.execute('SELECT tag FROM workspace_id').fetchone()[0]
            require(receipt(root,dict(x,receipt=review['receipt']),tag,t)==review,'回执与存档不符')
        if op=='roster':
            summary=st.roster(x['start'],x['end'])
            if bound:
                tag=con.execute('SELECT tag FROM workspace_id').fetchone()[0]
                for row in summary['rows']:
                    if row['verdict']!='通过':continue
                    t=st.jobs[row['id']];rv=t['review']
                    try:ok=receipt(root,dict(row,receipt=rv.get('receipt')),tag,t)==rv
                    except (ValueError,KeyError,TypeError,OSError):ok=False
                    if not ok:
                        row['alert']=[*row['alert'],'历史审核缺匹配原件，需复核']
                        if not row['sent'] and not row['paused']:
                            row['status']='已转交，审核待复核' if row['transferred'] else '审核待复核'
            return summary
        if op=='day':
            result=st.daily(x['day'])
            for task in result['tasks']:
                if task['draft']:
                    task['issues']=list(dict.fromkeys([*task.get('issues',[]),*st.audit(task,task['draft'])]))
            return result
        if op=='month':return st.month(x['month'])
        if op=='recall':return dict(accounts=list(st.auth.values()),lessons=st.lessons,facts=st.facts)
        if op=='history':return [dict(seq=i,utc=a,event=json.loads(p)) for i,a,p in con.execute('SELECT * FROM events ORDER BY seq') if json.loads(p).get('id')==x['id'] or any(r['id']==x['id'] for r in json.loads(p).get('rows',[]))]
        # Never apply new deduplication to replay: old draft versions are audit references.
        if op=='retitle':
            require(set(x)=={'op','id','title','version'},'单改标题仅传 id、version 和 title')
            fields(x,'id title')
            t=st.jobs[x['id']]; v=x['version']
            require(t['draft'] and type(v) is int and v>=1,'请先读当前稿和版本')
            require(v==t['version'] or (v+1==t['version'] and x['title']==t['draft']['title']),
                    '版本已变化，请核对最新稿再修改')
            # Store the complete draft as before, not a delta that a prior reader cannot replay.
            x=dict(t['draft'],title=x['title']);op='draft'
        if op=='draft':
            t=st.jobs[x['id']]
            require(not t['paused'] and not t['sent'] and st.auth[key(t)]['active'],'任务已暂停、已发或无授权')
            needed={'title','author','body','idea','facts','images','platform_check'}
            if t['form']=='视频':needed.update(['shoot','caption','footage','rights'])
            require(needed<=x.keys(),'缺少整稿字段：'+','.join(sorted(needed-x.keys()))+'；只改标题请用 retitle')
            fields(x,'body')
            prev=t['draft'] or {}
            for name in needed-{'images','facts'}:
                if isinstance(prev.get(name),str) and prev[name].strip():fields(x,name)
            if t['form']!='视频':require(not prev.get('images') or x['images'],'原稿有图，不能用空图清单覆盖')
            require(set(x)<=needed|{'id','op','base_version'}|set(prev),'整稿含未知字段，请核对后再交')
            base=x.pop('base_version',t['version'])
            require(type(base) is int and 0<=base<=t['version'],'原版本不正确，请读最新稿')
            if json.dumps(x,sort_keys=True)==json.dumps(t['draft'],sort_keys=True):
                con.rollback()
                return dict(duplicate=True,written=False,version=t['version'],issues=st.audit(t,x),
                            status='稿件未变，原审核及转交状态保留，请查当日记录')
            require(base==t['version'],'已有更新稿，不能用旧版本覆盖')
        out=st.apply(x)
        if out.get('duplicate'):
            con.rollback()
            return dict(out, written=False)
        seq=con.execute('INSERT INTO events(payload) VALUES(?)',(json.dumps(x,ensure_ascii=False),)).lastrowid
        con.commit();return dict(out,seq=seq)
    finally:con.close()

if __name__=='__main__':
    sys.stdout.reconfigure(encoding='utf8')
    try:print(json.dumps(handle(Path(sys.argv[1]).resolve() if len(sys.argv)>1 else Path.cwd().resolve(),json.loads(sys.stdin.buffer.read().decode('utf-8-sig')),len(sys.argv)==1),ensure_ascii=False))
    except Exception as e:
        print(json.dumps({'error':str(e) if isinstance(e,(ValueError,OSError,sqlite3.Error)) else '缺少字段、账号或任务，未完成操作'},ensure_ascii=False));sys.exit(2)