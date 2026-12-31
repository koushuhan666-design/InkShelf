"""Offline library hand-off between two installations. No network and no web bridge."""
import sys
import os
import getpass
import secrets
import tempfile
import re
import hashlib
from pathlib import Path
ROOT = Path(__file__).resolve().parent
if __name__ == '__main__':
    sys.path[:0] = [str(ROOT), str(ROOT/'packages')]
    os.environ.pop('INKSHELF_COMMUNITY_HOME',None)
    if not sys.stdin.isatty():raise SystemExit('请使用本机交互终端。')
import desktop
import vault
from cryptography.hazmat.primitives.kdf.scrypt import Scrypt
from cryptography.hazmat.primitives.ciphers.aead import AESGCM

MAGIC=b'InkShelf-transfer-v1\0'
LIMIT=256*1024*1024

def wrap(key, catalog, password):
    if len(password)<12 or not key or len(key)!=32 or not 28<len(catalog)<=LIMIT:
        raise ValueError('迁移口令至少 12 位，且必须有有效的书库。')
    salt=secrets.token_bytes(16)
    nonce=secrets.token_bytes(12)
    cipher=AESGCM(Scrypt(salt=salt,length=32,n=2**16,r=8,p=1).derive(password.encode()))
    return MAGIC+salt+nonce+cipher.encrypt(nonce,key+catalog,MAGIC)

def unwrap(data,password):
    if not data.startswith(MAGIC) or len(data)>LIMIT+256:
        raise ValueError('不是墨架迁移文件。')
    data=data[len(MAGIC):]
    cipher=AESGCM(Scrypt(salt=data[:16],length=32,n=2**16,r=8,p=1).derive(password.encode()))
    plain=cipher.decrypt(data[16:28],data[28:],MAGIC)
    return plain[:32],plain[32:]

def source_key():
    if desktop.WINDOWS:
        from win_store import read,LIBRARY
        return read(LIBRARY)
    return bytes.fromhex(getpass.getpass('请输入在墨架设置中验证后显示的书库密钥（可含空格，不回显）\n'))

def save_key(key):
    if desktop.WINDOWS:
        from win_store import read,write,LIBRARY
        old=read(LIBRARY)
        if old is None:write(LIBRARY,key)
    else:
        # The Mac app stores 32 raw bytes. Never call a password setter that
        # deletes an existing item before writing, even if it's unreadable.
        import ctypes as c
        from keyring.backends.macOS import api
        attrs=dict(kSecClass=api.k_('kSecClassGenericPassword'),
                   kSecAttrService='org.inkshelf.community.library',
                   kSecAttrAccount='InkShelf AES-256 v1')
        def current():
            obj=c.c_void_p()
            result=api.SecItemCopyMatching(api.create_query(**attrs,kSecReturnData=True),c.byref(obj))
            if result==api.error.item_not_found:return None
            api.Error.raise_for_status(result)
            return c.string_at(api.CFDataGetBytePtr(obj),api.CFDataGetLength(obj))
        old=current()
        if old is None:
            create=api._found.CFDataCreate
            create.argtypes=[c.c_void_p,c.c_char_p,c.c_long]
            create.restype=c.c_void_p
            blob=create(None,key,len(key))
            api.Error.raise_for_status(api.SecItemAdd(api.create_query(**attrs,kSecValueData=blob),None))
            if current()!=key:raise OSError('密钥保存校验失败。')
    if old is not None and old!=key:
        raise ValueError('目标系统已有不同密钥，已停止。')

def rebind(index,pick):
    # Select existing directories, never create a replacement for a disconnected library.
    with index.connect() as db:
        for loc in list(db.execute('select * from locations')):
            folder=pick(loc).resolve(strict=True)
            marker=folder/'.inkshelf-id'
            if marker.is_symlink() or marker.read_text().strip()!=loc['id']:
                raise ValueError('目录标识与来源不符。')
            rows=db.execute('select id,source,digest,private from books where loc=? and demo=0',(loc['id'],))
            for b in rows:
                if not re.fullmatch(r'[0-9a-f]{32}',b['id']) or not re.fullmatch(r'original\.(pdf|zip|cbz|epub)',b['source']):
                    raise ValueError('来源记录格式无效。')
                p=folder/b['id']
                if p.is_symlink() or (hasattr(p,'is_junction') and p.is_junction()):
                    raise ValueError('不支持书籍目录链接。')
                if b['private'] and not vault.sealed(p):
                    raise ValueError('秘密书架原稿缺少加密标记。')
                f=(vault.Locker(p) if vault.sealed(p) else p)/b['source']
                if f.is_symlink() or not f.is_file():raise ValueError('原稿缺失。')
                with f.open('rb') as stream:
                    if hashlib.file_digest(stream,'sha256').hexdigest()!=b['digest']:
                        raise ValueError('原稿不匹配。')
            db.execute('update locations set path=? where id=?',(str(folder),loc['id']))

def restore(home, key, catalog, pick, save):
    target=home/'catalog.ink'
    if target.exists() or target.is_symlink():raise ValueError('目标已经有书库，不执行覆盖或合并。')
    vault.setup(key)
    with tempfile.TemporaryDirectory(dir=home) as tmp:
        work=Path(tmp)
        (work/'catalog.ink').write_bytes(catalog)
        index=vault.Index(work)
        try:rebind(index,pick)
        finally:index.db.close()
        save(key)
        # Atomic creation without replacing a catalog that appeared during verification.
        os.link(work/'catalog.ink',target)

def main():
    home=desktop.home()
    home.mkdir(parents=True,exist_ok=True)
    print('请先退出墨架。仅迁移书库索引和密钥。漫画目录须单独复制，勿同时操作同一共享书库。')
    with (home/'.running').open('a+b') as lock:
        desktop.lock(lock)
        def path(prompt):
            return Path(input(prompt+'\n').strip().strip('"')).expanduser()
        action=sys.argv[1] if len(sys.argv)>1 else ''
        if action=='export':
            key=source_key()
            vault.setup(key)
            if not (home/'catalog.ink').exists():raise ValueError('未找到原书库。')
            db=vault.Index(home)
            for row in db.db.execute('select path from locations'):print('请完整复制目录（包括隐藏文件）',row['path'])
            db.db.close()
            dest=path('新迁移文件的完整路径（建议以 .inkmove 结尾）')
            password=getpass.getpass('设置至少 12 位的独立迁移口令，不回显：')
            if password!=getpass.getpass('再输入一次：'):raise ValueError('两次输入不一致。')
            data=wrap(key,(home/'catalog.ink').read_bytes(),password)
            with dest.open('xb') as f:f.write(data)
        elif action=='import':
            source=path('加密迁移文件或原版 catalog.ink 的完整路径')
            if not source.is_file() or source.stat().st_size>LIMIT+256:raise ValueError('文件大小或类型无效。')
            data=source.read_bytes()
            if data.startswith(MAGIC):
                key,data=unwrap(data,getpass.getpass('迁移口令（不回显）：'))
            else:
                key=bytes.fromhex(getpass.getpass('来源设备的 64 位十六进制书库密钥（可含空格，不回显）：'))
            restore(home,key,data,lambda row:path('对应以下目录的新路径（包含 .inkshelf-id 的文件夹）\n'+row['path']),save_key)
        else:raise ValueError('请选择 export 或 import。')
        print('迁移操作完成。请核对书架并保留原备份。')

if __name__=='__main__':
    try:main()
    except (Exception,KeyboardInterrupt) as e:
        print(str(e) if type(e)==ValueError else '操作未完成。请检查口令、密钥、书库路径和使用权限，确认已退出墨架。')
        if desktop.WINDOWS:input('按回车键关闭')
        sys.exit(1)
    if desktop.WINDOWS:input('按回车键关闭')
