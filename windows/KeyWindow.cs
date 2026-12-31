using System;
using System.Drawing;
using System.Runtime.InteropServices;
using System.Runtime.InteropServices.WindowsRuntime;
using System.Threading.Tasks;
using System.Windows.Forms;
using Windows.Foundation;
using Windows.Security.Credentials.UI;

[ComImport,Guid("39E050C3-4E74-441A-8DC0-B81104DF949C"),InterfaceType(ComInterfaceType.InterfaceIsIInspectable)]
interface IVerifier {
    [return:MarshalAs(UnmanagedType.IInspectable)]
    object RequestVerificationForWindowAsync(IntPtr window,[MarshalAs(UnmanagedType.HString)] string message, ref Guid iid);
}
internal sealed class KeyWindow:Form {
    [DllImport("advapi32.dll",CharSet=CharSet.Unicode,SetLastError=true)]
    static extern bool CredReadW(string target,uint type,uint flags,out IntPtr credential);
    [DllImport("advapi32.dll")] static extern void CredFree(IntPtr credential);
    [DllImport("user32.dll")] static extern bool SetWindowDisplayAffinity(IntPtr hwnd,uint affinity);
    [StructLayout(LayoutKind.Sequential)]
    struct Credential {
        public uint flags,type;
        public IntPtr target,comment;
        public long lastWrite;
        public uint size;
        public IntPtr blob;
    }
    readonly Label hint=new Label{Dock=DockStyle.Top, Height=58,TextAlign=ContentAlignment.MiddleCenter};
    readonly Label value=new Label{Dock=DockStyle.Fill,Font=new Font("Consolas",15),TextAlign=ContentAlignment.MiddleCenter};
    readonly Button toggle=new Button{Dock=DockStyle.Bottom,Height=44};
    readonly Timer timer=new Timer{Interval=30000};
    bool visibleKey;
    public KeyWindow(){
        Text="书库密钥 · 墨架";
        Font=new Font("Microsoft YaHei UI",10);
        ClientSize=new Size(500,214);Padding=new Padding(18);
        StartPosition=FormStartPosition.CenterParent;FormBorderStyle=FormBorderStyle.FixedDialog;
        ShowInTaskbar=false;MinimizeBox=MaximizeBox=false;
        Controls.Add(value);Controls.Add(hint);Controls.Add(toggle);
        toggle.Click+=Verify;
        timer.Tick+=(s,e)=>HideKey();
        Deactivate+=(s,e)=>HideKey();
        Shown+=(s,e)=>SetWindowDisplayAffinity(Handle,0x11);
        FormClosed+=(s,e)=>{HideKey();timer.Dispose();};
        HideKey();
    }
    void HideKey(){
        timer.Stop();visibleKey=false;
        value.Text="••••••••  ••••••••  ••••••••  ••••••••";
        hint.Text="请先停止屏幕共享。验证后显示 30 秒。";
        toggle.Text="使用 Windows Hello 验证";
    }
    static async Task<bool> VerifyOwner(IntPtr window){
        var factory=(IVerifier)WindowsRuntimeMarshal.GetActivationFactory(typeof(UserConsentVerifier));
        // IAsyncOperation<UserConsentVerificationResult>
        var iid=new Guid("fd596ffd-2318-558f-9dbe-d21df43764a5");
        var op=(IAsyncOperation<UserConsentVerificationResult>)factory.RequestVerificationForWindowAsync(window,"查看墨架书库密钥",ref iid);
        try{
            while(op.Status==AsyncStatus.Started)await Task.Delay(100);
            return op.Status==AsyncStatus.Completed&&op.GetResults()==UserConsentVerificationResult.Verified;
        }finally{op.Close();}
    }
    async void Verify(object sender,EventArgs args){
        if(visibleKey){HideKey();return;}
        toggle.Enabled=false;
        try{
            if(!await VerifyOwner(Handle)||IsDisposed||ActiveForm!=this){
                if(!IsDisposed)hint.Text="未完成验证，密钥保持隐藏。";
                return;
            }
            IntPtr pointer;
            if(!CredReadW("InkShelfCommunity.Library.v1",1,0,out pointer))throw new InvalidOperationException();
            try{
                var item=Marshal.PtrToStructure<Credential>(pointer);
                if(item.size!=32)throw new InvalidOperationException();
                var bytes=new byte[32];
                try {
                    Marshal.Copy(item.blob,bytes,0,32);
                    value.Text=BitConverter.ToString(bytes,0,16).Replace("-","")+"\n"+BitConverter.ToString(bytes,16,16).Replace("-","");
                }finally{Array.Clear(bytes,0,bytes.Length);}
            }finally{CredFree(pointer);}
            visibleKey=true;toggle.Text="立即隐藏";hint.Text="30 秒后自动隐藏。请勿截图或分享。";timer.Start();
        }catch{if(!IsDisposed)hint.Text="无法验证。查看密钥需要 Windows 11 并已设置 Windows Hello。";}
        finally{if(!IsDisposed)toggle.Enabled=true;}
    }
}
