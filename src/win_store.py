"""Generic credentials, local-machine persistence within the current Windows user."""
import ctypes as c
from ctypes import wintypes as w
import hashlib
import os

class Credential(c.Structure):
    _fields_ = [('Flags',w.DWORD),('Type',w.DWORD),('TargetName',w.LPWSTR),
                ('Comment',w.LPWSTR),('LastWritten',w.FILETIME),('CredentialBlobSize',w.DWORD),
                ('CredentialBlob',c.c_void_p),('Persist',w.DWORD),('AttributeCount',w.DWORD),
                ('Attributes',c.c_void_p),('TargetAlias',w.LPWSTR),('UserName',w.LPWSTR)]

Ptr = c.POINTER(Credential)
api = c.WinDLL('advapi32', use_last_error=True)
api.CredReadW.argtypes = [w.LPCWSTR,w.DWORD,w.DWORD,c.POINTER(Ptr)]
api.CredWriteW.argtypes = [Ptr,w.DWORD]
api.CredDeleteW.argtypes = [w.LPCWSTR,w.DWORD,w.DWORD]
api.CredFree.argtypes = [c.c_void_p]
api.CredFree.restype = None
LIBRARY = 'InkShelfCommunity.Library.v1'

def read(name):
    p = Ptr()
    if not api.CredReadW(name,1,0,c.byref(p)):
        err = c.get_last_error()
        if err == 1168:
            return None
        raise c.WinError(err)
    try:
        return c.string_at(p.contents.CredentialBlob,p.contents.CredentialBlobSize)
    finally:
        api.CredFree(p)

def write(name, value):
    if not 0 < len(value) <= 2560:
        raise ValueError('凭据长度异常')
    buf = c.create_string_buffer(value)
    record = Credential(Type=1,TargetName=name,UserName='InkShelf',Persist=2,
                        CredentialBlobSize=len(value),CredentialBlob=c.addressof(buf))
    try:
        if not api.CredWriteW(c.byref(record),0):
            raise c.WinError(c.get_last_error())
    finally:
        c.memset(buf,0,len(value))
    if read(name) != value:
        raise OSError('凭据写入校验失败')

def library_key(home):
    key = read(LIBRARY)
    if key is None and not (home/'catalog.ink').exists():
        key = os.urandom(32)
        write(LIBRARY,key)
    if not key or len(key)!=32:
        raise OSError('无法读取原书库密钥')
    return key

class Keyring:
    @staticmethod
    def name(service, account):
        return 'InkShelfCommunity.Secret.'+hashlib.sha256((service+'\0'+account).encode()).hexdigest()
    def get_password(self, service, account):
        raw=read(self.name(service,account))
        return None if raw is None else raw.decode('utf-8')
    def set_password(self, service, account, value):
        write(self.name(service,account),value.encode('utf-8'))
    def delete_password(self, service, account):
        if not api.CredDeleteW(self.name(service,account),1,0):
            raise c.WinError(c.get_last_error())
