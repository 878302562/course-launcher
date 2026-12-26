"""Qingye Codex installer and updater. Only system vaults may persist device secrets."""
import argparse, contextlib, ctypes, getpass, hashlib, http.client, io, json, os
from pathlib import Path
import re, secrets, shutil, stat, subprocess, sys, tempfile, zipfile, warnings

HOST='course-installer.xingmingwang93.workers.dev'
MAX_BYTES=23*1024**2
NAME='wohu-amazon-ops-suite'
MARKETS=('qingye','course-9fd306a99f27','course-618590cf3084')
META='.codex-plugin/plugin.json'
SERVICE='qingye-course-update'
VERSION=r'2\.0\.[1-9][0-9]{0,8}'
PROOF=r'[a-f0-9]{64}'
def require(ok,message):
    if not ok: raise ValueError(message)
def sha(data):return hashlib.sha256(data).hexdigest()
def root():return Path.home()/'.course-installer'
def cache():return Path(os.environ.get('CODEX_HOME') or Path.home()/'.codex').expanduser()/'plugins/cache'
def device_id():
    if sys.platform=='darwin':
        raw=subprocess.check_output(['/usr/sbin/ioreg','-rd1','-c','IOPlatformExpertDevice'],text=True)
        uid=re.search(r'"IOPlatformUUID"\s*=\s*"([0-9A-Fa-f-]+)"',raw)
        value=uid.group(1) if uid else ''
    elif sys.platform=='win32':
        import winreg
        with winreg.OpenKey(winreg.HKEY_LOCAL_MACHINE,r'SOFTWARE\Microsoft\Cryptography',0,
                            winreg.KEY_READ|winreg.KEY_WOW64_64KEY) as k:
            value=winreg.QueryValueEx(k,'MachineGuid')[0]
    elif sys.platform.startswith('linux'):
        value=Path('/etc/machine-id').read_text().strip()
    else:
        raise RuntimeError('暂不支持此系统')
    value=value.strip().replace('-','').lower()
    if not re.fullmatch('[a-f0-9]{32}',value) or len(set(value))==1:
        raise RuntimeError('无法可靠识别设备，停止安装')
    return hashlib.sha256(('course-installer/class-50/'+value).encode()).hexdigest()


def mac_vault(name,value):
    from ctypes.util import find_library
    c=ctypes
    lib=c.CDLL(find_library('Security'))
    svc,account=SERVICE.encode(),name.encode()
    args=(None,len(svc),svc,len(account),account)
    n=c.c_uint32()
    ptr,item=c.c_void_p(),c.c_void_p()
    find=lib.SecKeychainFindGenericPassword
    find.argtypes=[c.c_void_p,c.c_uint32,c.c_char_p,c.c_uint32,c.c_char_p,c.POINTER(c.c_uint32),c.POINTER(c.c_void_p),c.POINTER(c.c_void_p)]
    result=find(*args,c.byref(n),c.byref(ptr),c.byref(item))
    if result==-25300 and value:
        if lib.SecKeychainAddGenericPassword(*args,len(value),value.encode(),None)!=0:raise OSError()
        return True
    if result:raise OSError()
    try:
        if not value:return c.string_at(ptr,n.value).decode('ascii')
        if lib.SecKeychainItemModifyAttributesAndData(item,None,len(value),value.encode())!=0:raise OSError()
        return True
    finally:
        lib.SecKeychainItemFreeContent(None,ptr)
        c.CDLL(find_library('CoreFoundation')).CFRelease(item)

def windows_vault(name,value):
    c=ctypes
    from ctypes import wintypes as w
    class Credential(c.Structure):
        _fields_=[('Flags',w.DWORD),('Type',w.DWORD),('TargetName',w.LPWSTR),('Comment',w.LPWSTR),
                  ('LastWritten',w.FILETIME),('Size',w.DWORD),('Blob',c.c_void_p),('Persist',w.DWORD),
                  ('Count',w.DWORD),('Attributes',c.c_void_p),('Alias',w.LPWSTR),('User',w.LPWSTR)]
    api=c.windll.advapi32
    target=SERVICE+'/'+name
    if value:
        blob=c.create_string_buffer(value.encode())
        entry=Credential(Type=1,TargetName=target,User='Qingye',Persist=2,Size=len(value),Blob=c.addressof(blob))
        if not api.CredWriteW(c.byref(entry),0):raise OSError()
        return True
    obj=c.POINTER(Credential)()
    if not api.CredReadW(target,1,0,c.byref(obj)):raise OSError()
    try:return c.string_at(obj.contents.Blob,obj.contents.Size).decode('ascii')
    finally:api.CredFree(obj)

def vault(value=None):
    name=sha(str(cache().resolve()).encode())[:24]
    try:
        if sys.platform=='darwin':result=mac_vault(name,value)
        elif sys.platform=='win32':result=windows_vault(name,value)
        else:
            op=['store','--label=Qingye course updates'] if value else ['lookup']
            r=subprocess.run(['secret-tool',*op,'app',SERVICE,'profile',name],input=(value or '').encode(),
                             check=True,capture_output=True,timeout=25)
            result=True if value else r.stdout.decode('ascii').strip()
        if value:return result is True
        if isinstance(result,str) and re.fullmatch(PROOF,result):return result
    except Exception:pass
    return None

def request(endpoint,body=None):
    conn=http.client.HTTPSConnection(HOST,timeout=80)
    try:
        conn.request('GET' if body is None else 'POST','/v3/'+endpoint,body=None if body is None else json.dumps(body).encode(),
                     headers={'Content-Type':'application/json','Cache-Control':'no-store'})
        res=conn.getresponse()
        if res.status!=200:
            raise RuntimeError({403:'授权被拒绝。请核对班级状态，需要重新授权时在终端用 --activate。',409:'设备名额已满。',412:'发布版本已变化，请重新检查。',503:'版本同步中，请稍后重试。'}.get(res.status,'更新服务异常，已停止。'))
        return res.read((MAX_BYTES if body else 8192)+1)
    finally:conn.close()

def latest():
    item=json.loads(request('latest'))
    require(isinstance(item,dict) and re.fullmatch(VERSION,str(item.get('version'))) and
            re.fullmatch(PROOF,str(item.get('sha'))) and isinstance(item.get('bytes'),int) and
            0<item['bytes']<=MAX_BYTES,'版本清单无效')
    return item

def unpack(data,target,market,item):
    require(len(data)==item['bytes'] and sha(data)==item['sha'],'安装包校验失败，未执行安装')
    with zipfile.ZipFile(io.BytesIO(data)) as z:
        infos=z.infolist()
        require(len(infos)<=5000 and sum(i.file_size for i in infos)<=128*1024**2,'安装包超限')
        meta=json.loads(z.read(META))
        require(meta['name']==NAME and meta['version']==item['version'] and '晴野' in meta['interface']['displayName'],'插件身份或版本不匹配')
        require('skills/wohu-suite-updater/scripts/qingye.py' in z.namelist(),'缺少升级入口')
        plugin=target/'plugins'/NAME
        seen=set()
        for i in infos:
            parts=i.filename.rstrip('/').split('/')
            if (any(p in ('','.','..') or p.endswith((' ','.')) or ':' in p or chr(92) in p for p in parts)
                or i.filename.casefold() in seen or stat.S_ISLNK(i.external_attr>>16)):
                raise ValueError('不安全的归档路径')
            seen.add(i.filename.casefold())
            if i.is_dir():continue
            dest=plugin.joinpath(*parts)
            dest.parent.mkdir(parents=True,exist_ok=True)
            with dest.open('xb') as f:f.write(z.read(i))
            if (i.external_attr>>16)&0o111:dest.chmod(0o700)
    manifest={'name':market,'interface':{'displayName':'晴野课程插件'},
              'plugins':[{'name':NAME,'source':{'source':'local','path':'./plugins/'+NAME},
                          'policy':{'installation':'AVAILABLE','authentication':'ON_INSTALL'},'category':'Productivity'}]}
    p=target/'.agents/plugins/marketplace.json'
    p.parent.mkdir(parents=True)
    p.write_text(json.dumps(manifest,ensure_ascii=False),encoding='utf8')

def read_version(src,market):
    m=json.loads((src/'plugins'/NAME/META).read_bytes())
    cfg=json.loads((src/'.agents/plugins/marketplace.json').read_bytes())
    require(m['name']==NAME and cfg['name']==market and len(cfg['plugins'])==1 and cfg['plugins'][0]['name']==NAME,'来源信息不一致')
    v=m['version']
    require(re.fullmatch(VERSION,v) or (market.startswith('course-') and v=='1.3.4'),'来源版本不兼容')
    return v

def installed(market,version):
    return cache()/market/NAME/version

def identify():
    present=[p for p in cache().glob('*/'+NAME+'/*/'+META) if p.is_file()]
    if not present:
        require(not (root()/'qingye').exists(),'存在未登记的晴野目录，已停止以保护原文件。')
        return 'qingye',None
    require(len(present)==1,'存在多个套件，未改动。请先核对插件来源。')
    p=present[0]
    market=p.parents[3].name
    require(market in MARKETS,'检测到其他来源的插件，已停止，未覆盖。')
    src=root()/market
    require(not src.is_symlink() and src.is_dir(),'未找到课程安装来源，未覆盖。')
    v=read_version(src,market)
    require(p==installed(market,v)/META and p.read_bytes()==(src/'plugins'/NAME/META).read_bytes(),'版本或来源存在差异，请先核对。')
    return market,v

def codex(*args):
    s=subprocess.run(['codex','plugin',*args],capture_output=True,timeout=90)
    require(s.returncode==0,'Codex 注册失败，请检查插件来源和命令行版本。')

def activate(target,market):
    v=read_version(target,market)
    codex('marketplace','add',str(target))
    codex('add',NAME+'@'+market)
    dest=installed(market,v)
    for p in (target/'plugins'/NAME).rglob('*'):
        if p.is_file():
            mirror=dest/p.relative_to(target/'plugins'/NAME)
            require(mirror.is_file() and mirror.read_bytes()==p.read_bytes(),'Codex 安装后校验失败。')
    return v

def replace(stage,market,had_old):
    target=root()/market
    saves=root()/'qingye-backups'
    saves.mkdir(mode=0o700,exist_ok=True)
    require(not saves.is_symlink(),'备份路径异常')
    saved=Path(tempfile.mkdtemp(dir=saves,prefix=market+'-'))/'snapshot'
    if had_old:target.rename(saved)
    try:
        stage.rename(target)
        v=activate(target,market)
    except BaseException:
        if target.exists():target.rename(saved.parent/'failed')
        if had_old:
            saved.rename(target)
            try:activate(target,market)
            except Exception as e:raise RuntimeError('旧文件已恢复，Codex 重新登记未成功，请检查插件状态。') from e
            raise RuntimeError('升级失败，已回退并验证旧版。') from None
        raise
    return v

@contextlib.contextmanager
def locked():
    root().mkdir(mode=0o700,exist_ok=True)
    require(not root().is_symlink(),'来源路径不可为链接。')
    lock=root()/'.qingye-updating'
    try:lock.mkdir()
    except FileExistsError:raise RuntimeError('更新正在进行，或上一次更新意外中断，已停止。') from None
    try:yield
    finally:lock.rmdir()

def main():
    os.umask(0o077)
    parser=argparse.ArgumentParser(description='晴野课程版安装与更新',allow_abbrev=False)
    group=parser.add_mutually_exclusive_group()
    for opt in ['check','update','activate','rollback']:group.add_argument('--'+opt,action='store_true')
    args=parser.parse_args()
    require(sys.version_info>=(3,10) and shutil.which('codex'),'需要 Python 3.10+ 和 Codex 命令行')
    if args.check:
        item=latest()
        print('晴野可用版本',item['version'],'· 仅检查，未登记设备。')
        return
    with locked():
        market,current=identify()
        if args.rollback:
            require(current,'未安装晴野套件。')
            backups=list((root()/'qingye-backups').glob(market+'-*/snapshot'))
            require(backups,'没有可用的备份。')
            chosen=max(backups,key=lambda p:p.parent.stat().st_mtime_ns)
            v=read_version(chosen,market)
            require(re.fullmatch(VERSION,v),'旧安装器不支持独立更新，已保留备份。')
            print('已回退到晴野',replace(chosen,market,True))
            return
        require(current or not args.update,'未检测到晴野套件，请先安装。')
        item=latest()
        print('当前版本',current or '未安装','· 晴野最新版本',item['version'])
        if current==item['version'] and not args.activate:
            print('已是最新版。')
            return
        if current and re.fullmatch(VERSION,current):
            require(int(current.split('.')[2])<=int(item['version'].split('.')[2]),'不允许自动降级。')
        proof=None if args.activate or not current or current=='1.3.4' else vault()
        body={'device':device_id(),'sha':item['sha'],'proof':proof or secrets.token_hex(32)}
        if not proof:
            require(sys.stdin.isatty() and sys.stdout.isatty(),'需要本人在交互终端完成授权。请在晴野安装页重新运行安装命令。')
            print('晴野授权站 https://'+HOST+' · 发送班级码和设备摘要。首次安装占用一个名额。')
            print('系统密码库只保留本机更新凭据。旧版迁移会先备份。')
            if input('确认安装或迁移晴野课程版？[y/N] ').strip().lower()!='y':return
            with warnings.catch_warnings():
                warnings.simplefilter('error',getpass.GetPassWarning)
                body['code']=getpass.getpass('班级码（输入隐藏）: ').strip()
        data=request('download',body)
        body.pop('code',None)
        with tempfile.TemporaryDirectory(dir=root()) as t:
            stage=Path(t)/'source'
            unpack(data,stage,market,item)
            v=replace(stage,market,bool(current))
        if not proof and not vault(body['proof']):print('系统密码库不可用。下次请在交互终端重新授权。')
        print('晴野',v,'已安装并核验。请重新打开 Codex 会话加载新版本。')

if __name__=='__main__':
    try:main()
    except (KeyboardInterrupt,EOFError):sys.exit('已取消。')
    except (RuntimeError,ValueError) as e:
        sys.exit(str(e) if type(e) in (ValueError,RuntimeError) else '数据格式异常，已停止。')
    except Exception as e:sys.exit('操作未完成，请核对环境、网络和安装来源。错误类型 '+type(e).__name__)
