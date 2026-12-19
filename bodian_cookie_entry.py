#!/usr/bin/env python3
# -*- coding: utf-8 -*-
# -------------------------------------------------------------------------
#  项目名称：波点音乐（Cookie 直填入口 · 推荐用法）
#  脚本文件：bodian_cookie_entry.py
#  更新说明：
#    2026-12-19  Mist  仓库首发：只需一条 BD_COOKIE 即可运行，自动构造会话并调主脚本
#    2026-12-19  本地改造：运行结束后通过 PushPlus QQ 推送一条「波点音乐」日报
# -------------------------------------------------------------------------
#  Author : Mist
#  声明   : 仅供个人学习与技术研究，仅用于自己有权操作的账号，风险自负
# -------------------------------------------------------------------------
#  cron "15 8 * * *" bodian_cookie_entry.py
#  new Env('波点音乐');
# -------------------------------------------------------------------------
#
#  【用法】
#    单账号：环境变量 BD_COOKIE = 本人波点音乐 App 的完整 Cookie
#    多账号：环境变量 BD_COOKIES，每行「备注|完整Cookie」
#    青龙任务：task bodian_cookie_entry.py
#
#  【依赖文件】
#    bodian_device_profile.json   设备协议模板（随仓库提供，含伪设备指纹，不含账号凭据）
#    bodian_music_daily.py        实际执行体，由本脚本以子进程调用
#
#  【可选】BD_ACCOUNT_GAP_MIN / BD_ACCOUNT_GAP_MAX  多账号间隔（默认 60 / 180 秒）
#
#  【推送】默认开启 PushPlus QQ：读 PUSH_PLUS_TOKEN / PUSH_PLUS_OPTION / PUSH_PLUS_CHANNEL /
#         PUSH_PLUS_TEMPLATE；标题可用 BD_PUSH_TITLE 覆盖（默认「波点音乐」）；
#         关掉推送设 BD_PUSH=off
import os,sys,json,time,tempfile,random,subprocess,urllib.request,urllib.parse,base64
ROOT=os.path.dirname(os.path.abspath(__file__)); HERE=ROOT

PUSH_ON=str(os.environ.get('BD_PUSH','on')).lower()!='off'
PUSH_TOKEN=os.environ.get('PUSH_PLUS_TOKEN') or 'f62146b42000479981c2a6bf193626c5'
PUSH_OPTION=os.environ.get('PUSH_PLUS_OPTION') or '123456'
PUSH_CHANNEL=os.environ.get('PUSH_PLUS_CHANNEL') or 'qq'
PUSH_TEMPLATE=os.environ.get('BD_PUSH_TEMPLATE') or 'txt'
PUSH_TITLE=os.environ.get('BD_PUSH_TITLE') or '波点音乐'
PUSH_URL='https://www.pushplus.plus/send'

def push(title,content):
    if not PUSH_ON:return
    if not PUSH_TOKEN:print('⚠️ 未配置 PUSH_PLUS_TOKEN，跳过推送',flush=True);return
    body=json.dumps({'token':PUSH_TOKEN,'title':title,'content':content,'template':PUSH_TEMPLATE,'channel':PUSH_CHANNEL,'option':PUSH_OPTION},ensure_ascii=False).encode('utf-8')
    try:
        req=urllib.request.Request(PUSH_URL,data=body,headers={'Content-Type':'application/json'})
        with urllib.request.urlopen(req,timeout=20) as r:print('📮 推送：%s'%r.read().decode('utf-8','replace')[:160],flush=True)
    except Exception as e:print('⚠️ 推送失败：%s'%e,flush=True)

KEYWORDS=('✅','❌','⚠️','金币','余额','签到','抽奖','听歌','吃饭','宝箱','翻卡','摇钱树','汇总','升级','完成','失败','跳过')

def digest(lines,limit=45):
    keep=[]
    for ln in lines:
        s=ln.rstrip()
        if not s.strip():continue
        if any(k in s for k in KEYWORDS):
            keep.append(s if len(s)<=180 else s[:180]+'…')
    return keep[-limit:]

CHECK_URL='https://bd-api.kuwo.cn/api/advert/earning/h5/task/info'
_XOR=b'bd2025@'
def build_payload(prof,dev_id):
    """token 与设备绑定：payload 里的 devid 必须换成 Cookie 携带的 dev_id，否则一律 -101 登录失效"""
    base=prof.get('h5_payload','')
    if not dev_id or not base:return base
    try:
        raw=base64.b64decode(base)
        j=json.loads(bytes(c^_XOR[i%len(_XOR)] for i,c in enumerate(raw)).decode('utf-8'))
        hit=False
        for k in ('devid','devId','deviceId'):
            if k in j:j[k]=dev_id; hit=True
        if not hit:j['devid']=dev_id
        b=json.dumps(j,separators=(',',':'),ensure_ascii=False).encode('utf-8')
        return base64.b64encode(bytes(c^_XOR[i%len(_XOR)] for i,c in enumerate(b))).decode('utf-8')
    except Exception as e:
        print('⚠️ payload 重编码失败，沿用模板：%s'%e,flush=True); return base

def check_login(uid,tok,payload):
    """用任务列表接口验活：home 接口不鉴权，只有 task/info 能真实反映 token 有效性"""
    now=str(int(time.time()*1000))
    q=urllib.parse.urlencode({'uid':uid,'token':tok,'platform':'ip','_t':now,'timestamp':now,'taskType':'sign'})
    try:
        req=urllib.request.Request(CHECK_URL+'?'+q,headers={'payload':payload or ''})
        with urllib.request.urlopen(req,timeout=15) as r:j=json.loads(r.read().decode('utf-8','replace'))
        return j.get('code'),j.get('msg') or ''
    except Exception as e:
        return None,type(e).__name__

def parse_cookie(raw):
    ck={}
    for p in raw.strip().strip(';').split(';'):
        if '=' in p:
            k,v=p.split('=',1); ck[k.strip()]=v.strip()
    uid=ck.get('uid',''); tok=ck.get('token') or ck.get('h5_token') or ck.get('token'.upper()) or ''
    if isinstance(tok,str) and len(tok)==0:tok=''.join(chr(c) if 32<=ord(c)<127 and c not in '%' else '' for c in (ck.get('token') or ''))
    if not uid or not tok:raise ValueError('Cookie缺少uid或token')
    return uid,tok,ck.get('dev_id') or ck.get('devId') or ''

def main():
    prof=json.load(open(os.path.join(ROOT,'bodian_device_profile.json'),encoding='utf-8'))
    raw=os.environ.get('BD_COOKIE','').strip(); items=[]
    if raw:items=[('账号1',raw)]
    multi=os.environ.get('BD_COOKIES','').strip()
    if multi:
        for i,line in enumerate(multi.splitlines(),1):
            line=line.strip()
            if not line or line.startswith('#'):continue
            if '|' in line:alias,c=line.split('|',1)
            else:alias='账号%d'%i; c=line
            items.append((alias.strip(),c.strip()))
    if not items:
        msg='未找到环境变量 BD_COOKIE。请在青龙环境变量中添加：BD_COOKIE=完整Cookie；多账号用 BD_COOKIES，每行 备注|完整Cookie'
        print(msg,flush=True); push(PUSH_TITLE+' · 运行中止','%s · 运行中止\n\n原因：%s\n时间：%s'%(PUSH_TITLE,msg,time.strftime('%Y-%m-%d %H:%M:%S'))); return 2
    reports=[]
    for idx,(alias,cookie) in enumerate(items):
        try:uid,tok,dev=parse_cookie(cookie)
        except Exception as e:
            print('跳过',alias,e,flush=True); reports.append((alias,'-',1,['❌ Cookie 解析失败：%s'%e]));continue
        print('\n'+'═'*34+'\n🎯 运行账号：%s (Cookie自动建会话)\n'%alias+'═'*34,flush=True)
        payload=build_payload(prof,dev)
        code,cmsg=check_login(uid,tok,payload)
        if code in (-101,401) or code is None:
            print('❌ %s 登录态校验失败（code=%s %s），跳过任务'%(alias,code,cmsg),flush=True)
            reports.append((alias,uid,'CK失效',['❌ 登录失效：code=%s %s'%(code,cmsg),'请重新抓取波点 App Cookie 后更新环境变量 BD_COOKIE']))
            continue
        tpl={'taskType':'floatBox','id':0,'type':'video','token':'','rewardType':0,'isTest':False,'isExt':False,'kwflag':prof.get('kwflag',''),'uid':int(uid) if uid.isdigit() else uid,'platform':'ip','_t':int(time.time()*1000)}
        fd,path=tempfile.mkstemp(prefix='bd_cookie_session_',suffix='.json'); os.close(fd)
        out=[]
        try:
            json.dump({'uid':uid,'h5_token':tok,'payload':payload,'claim_template':tpl},open(path,'w',encoding='utf-8'),ensure_ascii=False)
            env=os.environ.copy(); env['BD_SESSION_FILE']=path; env['BD_CID_STATIC']=json.dumps(prof['cid_static'],ensure_ascii=False); env['BD_CID_SALT']=prof['cid_salt']; env['BD_H5_PAYLOAD']=payload; env['BD_UID']=uid; env['BD_H5_TOKEN']=tok; env['BD_KWFLAG']=prof.get('kwflag','')
            p=subprocess.Popen([sys.executable,'-I',os.path.join(ROOT,'bodian_music_daily.py')],env=env,stdout=subprocess.PIPE,stderr=subprocess.STDOUT,text=True,encoding='utf-8',errors='replace',bufsize=1)
            for line in p.stdout:
                sys.stdout.write(line); sys.stdout.flush(); out.append(line)
            rc=p.wait()
            print('%s运行退出码：%s'%(alias,rc),flush=True)
        finally:
            try:os.remove(path)
            except OSError:pass
        reports.append((alias,uid,rc,digest(out)))
        if idx+1<len(items):
            gap=random.uniform(float(os.environ.get('BD_ACCOUNT_GAP_MIN','60')),float(os.environ.get('BD_ACCOUNT_GAP_MAX','180')));print('😴 账号间冷却 %.1f秒'%gap,flush=True);time.sleep(gap)
    if reports:
        lines=['%s · 每日任务'%PUSH_TITLE,'','时间：%s'%time.strftime('%Y-%m-%d %H:%M:%S'),'账号：%d 个'%len(reports)]
        for alias,uid,rc,dig in reports:
            lines.append('')
            lines.append('【%s · uid %s · 退出码 %s】'%(alias,uid,rc))
            for x in (dig or ['无线索输出，详情见青龙日志']):
                lines.append('  '+x)
        push(PUSH_TITLE+' · 每日任务','\n'.join(lines))
    return 0

if __name__=='__main__':sys.exit(main())
