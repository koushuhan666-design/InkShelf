using System;
using System.IO;
using System.Diagnostics;
using System.Drawing;
using System.Net;
using System.Text;
using System.Text.RegularExpressions;
using System.Threading.Tasks;
using System.Web.Script.Serialization;
using System.Windows.Forms;
using Microsoft.Web.WebView2.Core;
using Microsoft.Web.WebView2.WinForms;

internal sealed class InkShelf : Form {
    readonly WebView2 web = new WebView2 { Dock=DockStyle.Fill, Visible=false };
    readonly Label state = new Label { Dock=DockStyle.Fill, TextAlign=ContentAlignment.MiddleCenter,
        Text="墨架   /   正在打开本机书库…", ForeColor=Color.FromArgb(22,87,68), BackColor=Color.FromArgb(247,248,244) };
    readonly JavaScriptSerializer json = new JavaScriptSerializer();
    readonly string root = AppDomain.CurrentDomain.BaseDirectory;
    Process server;
    string address, profile;
    bool closing, picking, full, checking;
    Form comicWindow;
    [STAThread] static void Main(){
        Application.EnableVisualStyles();
        Application.SetCompatibleTextRenderingDefault(false);
        Application.Run(new InkShelf());
    }
    InkShelf(){
        Text="墨架 · InkShelf   /   Windows 预览版";
        Icon=Icon.ExtractAssociatedIcon(Application.ExecutablePath);
        StartPosition=FormStartPosition.CenterScreen;
        Size=new Size(1190,772);
        MinimumSize=new Size(820,580);
        Font=new Font("Microsoft YaHei UI",10);
        Controls.Add(web);
        Controls.Add(state);
        Shown+=Start;
        // WebView2 owns HTML file dialogs, so our native "picking" flag is not set.
        Deactivate+=(s,e)=>{ if(!picking&&!full) Call("inkWindowFocus",false); };
        Activated+=(s,e)=>{ if(!full) Call("inkWindowFocus",true); };
        FormClosing+=CheckJobs;
        FormClosed+=(s,e)=>{
            closing=true;
            web.Dispose();
            try { server.StandardInput.Close(); if(!server.WaitForExit(2500)) server.Kill(); } catch {}
            if(profile!=null) try{Directory.Delete(profile,true);}catch{}
        };
    }
    void Error(string text){
        if(closing||IsDisposed)return;
        web.Visible=false; state.Visible=true;state.Text=text;
    }
    async void Start(object sender, EventArgs args){
        try {
            var start = new ProcessStartInfo(Path.Combine(root,"python","python.exe"),"-I -B -u -X utf8 server.py"){
                WorkingDirectory=Path.Combine(root,"app"), UseShellExecute=false,
                RedirectStandardInput=true, RedirectStandardOutput=true, CreateNoWindow=true,
                StandardOutputEncoding=Encoding.UTF8
            };
            start.EnvironmentVariables.Remove("INKSHELF_COMMUNITY_HOME");
            server=Process.Start(start);
            var line=server.StandardOutput.ReadLineAsync();
            if(await Task.WhenAny(line,Task.Delay(60000))!=line)throw new TimeoutException();
            address=await line;
            if(address==null||!Regex.IsMatch(address,@"^http://127\.0\.0\.1:\d{1,5}/[a-zA-Z0-9_-]{40}/$"))throw new IOException();
            server.Exited+=(s,e)=>{if(!closing&&IsHandleCreated)BeginInvoke(new Action(()=>Error("本机书库服务已退出。请关闭窗口后重试。")));};
            server.EnableRaisingEvents=true;
            _=server.StandardOutput.BaseStream.CopyToAsync(Stream.Null);
        } catch {Error("书库启动失败。请确认没有重复运行，系统凭据可用，并已安装 Visual C++ x64 运行库。\n请保留原有书库及凭据。");return;}
        try{
            profile=Path.Combine(Environment.GetFolderPath(Environment.SpecialFolder.LocalApplicationData),
                "InkShelfCommunity","View",Guid.NewGuid().ToString("N"));
            var env=await CoreWebView2Environment.CreateAsync(null,profile);
            var options=env.CreateCoreWebView2ControllerOptions();
            options.IsInPrivateModeEnabled=true;
            options.ProfileName="InkShelf";
            await web.EnsureCoreWebView2Async(env,options);
            var core=web.CoreWebView2;
            core.Settings.AreDevToolsEnabled=false;
            core.Settings.AreDefaultContextMenusEnabled=false;
            core.Settings.AreBrowserAcceleratorKeysEnabled=false;
            core.Settings.IsPasswordAutosaveEnabled=false;
            core.Settings.IsGeneralAutofillEnabled=false;
            core.Settings.IsStatusBarEnabled=false;
            core.Settings.AreHostObjectsAllowed=false;
            core.NavigationStarting+=(s,e)=>e.Cancel=e.Uri!=address;
            core.FrameNavigationStarting+=(s,e)=>e.Cancel=true;
            core.NewWindowRequested+=(s,e)=>e.Handled=true;
            core.PermissionRequested+=(s,e)=>e.State=CoreWebView2PermissionState.Deny;
            core.DownloadStarting+=(s,e)=>e.Cancel=true;
            core.WebMessageReceived+=Message;
            core.NavigationCompleted+=(s,e)=>{
                if(!e.IsSuccess){Error("未能加载本地书架，请关闭后重试。");return;}
                state.Visible=false; web.Visible=true; web.Focus();
            };
            web.Visible=true;web.BringToFront();
            core.Navigate(address);
        }catch{Error("无法创建阅读窗口。请安装或更新 Microsoft Edge WebView2 运行时，然后重试。");}
    }
    async void Call(string name,params object[] values){
        try{
            if(!closing&&address!=null&&web.CoreWebView2?.Source==address)
                await web.ExecuteScriptAsync("window."+name+"?.(..."+json.Serialize(values)+")");
        }catch{}
    }
    public class Request {public string action {get;set;} public string value {get;set;} }
    void Message(object sender, CoreWebView2WebMessageReceivedEventArgs args){
        if(closing||picking||args.Source!=address||web.CoreWebView2.Source!=address)return;
        Request req;
        try{req=json.Deserialize<Request>(args.WebMessageAsJson);}catch{return;}
        if(req==null)return;
        // Leave the WebView event loop before starting a modal native dialog.
        BeginInvoke(new Action(()=>{
            if(closing||picking||web.CoreWebView2.Source!=address)return;
            picking=true;
            try {
                switch(req.action){
                case "direct":
                    using(var f=new OpenFileDialog{Title="打开本地漫画",Filter="漫画文件|*.epub;*.cbz;*.zip;*.pdf",RestoreDirectory=true})
                        if(f.ShowDialog(this)==DialogResult.OK)Call("readLocal",f.FileName);
                    break;
                case "choose":
                    using(var f=new FolderBrowserDialog{Description="选择漫画存储位置，可使用映射盘或同步目录",ShowNewFolderButton=true})
                        if(f.ShowDialog(this)==DialogResult.OK)Call("receiveFolder",f.SelectedPath);
                    break;
                case "webUpload":
                    var copyPath=req.value;
                    if(String.IsNullOrEmpty(copyPath)||!Path.IsPathRooted(copyPath)||copyPath.Contains("\"")||
                        !copyPath.EndsWith(".epub",StringComparison.OrdinalIgnoreCase)||!File.Exists(copyPath)||
                        !Path.GetFileName(Path.GetDirectoryName(copyPath)).StartsWith("ink-web-",StringComparison.Ordinal))break;
                    Process.Start(new ProcessStartInfo(Path.Combine(Environment.GetFolderPath(Environment.SpecialFolder.Windows),"explorer.exe"),
                        "/select,\""+Path.GetFullPath(copyPath)+"\""){UseShellExecute=false});
                    Process.Start(new ProcessStartInfo("https://www.amazon.com/sendtokindle"){UseShellExecute=true});
                    break;
                case "reveal":
                    var p=req.value;
                    if(!string.IsNullOrEmpty(p)&&p.IndexOf('"')<0&&Path.IsPathRooted(p)&&
                       (p.EndsWith(".epub",StringComparison.OrdinalIgnoreCase)||
                        Array.IndexOf(new[]{"original.pdf","original.cbz","original.zip"},Path.GetFileName(p))>=0)&&File.Exists(p))
                        Process.Start(new ProcessStartInfo(Path.Combine(Environment.GetFolderPath(Environment.SpecialFolder.Windows),"explorer.exe"),
                            "/select,\""+Path.GetFullPath(p)+"\""){UseShellExecute=false});
                    break;
                case "fullscreen": Toggle(req.value=="on");break;
                case "keySheet": using(var f=new KeyWindow())f.ShowDialog(this);break;
                }
            }catch{MessageBox.Show(this,"此操作未完成，请检查系统设置和文件位置。","墨架");}
            finally{picking=false;}
        }));
    }
    void Toggle(bool on){
        if(full==on)return;
        full=on;
        if(on){
            comicWindow=new Form { FormBorderStyle=FormBorderStyle.None,StartPosition=FormStartPosition.Manual,
                Bounds=Screen.FromControl(this).Bounds,ShowInTaskbar=false,BackColor=Color.Black,KeyPreview=true };
            comicWindow.FormClosing+=(s,e)=>{if(full&&!closing){e.Cancel=true;BeginInvoke(new Action(()=>Toggle(false)));}};
            comicWindow.Deactivate+=(s,e)=>{if(full&&!picking)Call("hidePrivate");};
            comicWindow.Controls.Add(web);
            comicWindow.Show(this);
        }else{
            Controls.Add(web);web.BringToFront();
            comicWindow.Close();comicWindow.Dispose();comicWindow=null;
            Activate();
        }
        web.Focus();
        Call("screenChanged",on);
    }
    async void CheckJobs(object sender,FormClosingEventArgs e){
        if(closing||address==null||e.CloseReason==CloseReason.WindowsShutDown)return;
        e.Cancel=true;
        if(checking)return;
        checking=true;
        bool busy=false;
        try{
            var req=(HttpWebRequest)WebRequest.Create(address+"busy");
            req.Proxy=null;req.AllowAutoRedirect=false;
            var task=req.GetResponseAsync();
            if(await Task.WhenAny(task,Task.Delay(2200))!=task)req.Abort();
            using(var response=await task)
            using(var reader=new StreamReader(response.GetResponseStream()))
                busy=Regex.IsMatch(await reader.ReadToEndAsync(),@"\btrue\b");
        }catch{busy=server!=null&&!server.HasExited;}
        checking=false;
        if(busy&&MessageBox.Show(this,"制作或发送可能尚未结束。退出会中断任务，仍要退出吗？","墨架",MessageBoxButtons.YesNo,
             MessageBoxIcon.Warning,MessageBoxDefaultButton.Button2)!=DialogResult.Yes)return;
        closing=true;BeginInvoke(new Action(Close));
    }
}
