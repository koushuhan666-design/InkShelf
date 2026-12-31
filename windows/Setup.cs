using System;
using System.Drawing;
using System.IO;
using System.IO.Compression;
using System.Reflection;
using System.Diagnostics;
using System.Threading.Tasks;
using System.Windows.Forms;

sealed class Installer:Form {
    readonly Label title=new Label {Text="墨架   InkShelf", Font=new Font("Microsoft YaHei UI",21,FontStyle.Bold), ForeColor=Color.FromArgb(24,79,67),AutoSize=true,Location=new Point(26,23)};
    readonly Label info=new Label {Text="Windows x64 预览版   ·   2.1.12\n\n安装到当前用户的应用文件夹，并在桌面创建快捷方式。\n请预留 1.5 GB 空间。更新不会替换你的书库和凭据。",Location=new Point(30,90),Size=new Size(477,107)};
    readonly Button action=new Button {Text="安装墨架",Location=new Point(345,244),Size=new Size(146,41),BackColor=Color.FromArgb(24,79,67),ForeColor=Color.White,FlatStyle=FlatStyle.Flat};
    readonly ProgressBar bar=new ProgressBar {Location=new Point(32,204),Size=new Size(460,9)};
    readonly Button migrate=new Button {Text="迁入已有书库…",Visible=false,Location=new Point(30,244),Size=new Size(165,41)};
    readonly string folder=Path.Combine(Environment.GetFolderPath(Environment.SpecialFolder.LocalApplicationData),"Programs","InkShelf","WindowsPreview");
    bool writing,done;
    [STAThread] static void Main(){
        Application.EnableVisualStyles();
        Application.SetCompatibleTextRenderingDefault(false);
        Application.Run(new Installer());
    }
    Installer(){
        Text="安装墨架"; Font=new Font("Microsoft YaHei UI",10);
        Icon=Icon.ExtractAssociatedIcon(Application.ExecutablePath);
        ClientSize=new Size(525,312);FormBorderStyle=FormBorderStyle.FixedDialog;
        MaximizeBox=false;StartPosition=FormStartPosition.CenterScreen;
        BackColor=Color.FromArgb(247,248,244);
        Controls.AddRange(new Control[]{title,info,action,bar,migrate});
        FormClosing+=(s,e)=>e.Cancel=writing;
        action.Click+=Install;
        migrate.Click+=(s,e)=>{
            try{
                var p=new ProcessStartInfo(Path.Combine(folder,"python","python.exe"),"-I -B -X utf8 transfer.py import"){
                    WorkingDirectory=Path.Combine(folder,"app"),UseShellExecute=false};
                p.EnvironmentVariables.Remove("INKSHELF_COMMUNITY_HOME");
                Process.Start(p);Close();
            }catch{MessageBox.Show("请在程序目录中打开迁移工具。");}
        };
    }
    void Unpack(IProgress<int> progress){
        var parent=Directory.CreateDirectory(Path.GetDirectoryName(folder));
        string stage=Path.Combine(parent.FullName,"stage-"+Guid.NewGuid().ToString("N").Substring(0,12));
        string old=stage+".old";
        Directory.CreateDirectory(stage);
        try{
            using(var stream=Assembly.GetExecutingAssembly().GetManifestResourceStream("InkShelf.zip"))
            using(var zip=new ZipArchive(stream,ZipArchiveMode.Read)){
                int n=0,prev=-1;
                foreach(var item in zip.Entries){
                    var path=Path.GetFullPath(Path.Combine(stage,item.FullName));
                    if(!path.StartsWith(stage+Path.DirectorySeparatorChar,StringComparison.OrdinalIgnoreCase))
                        throw new InvalidDataException();
                    Directory.CreateDirectory(Path.GetDirectoryName(path));
                    using(var input=item.Open()) using(var output=new FileStream(path,FileMode.CreateNew,FileAccess.Write))input.CopyTo(output);
                    int percent=++n*97/zip.Entries.Count;
                    if(percent!=prev){prev=percent;progress.Report(percent);}
                }
            }
            progress.Report(98);
            // Run an offline, disposable check before activating this build.
            var check=new ProcessStartInfo(Path.Combine(stage,"python","python.exe"),"-I -B -X utf8 selfcheck.py"){
                WorkingDirectory=Path.Combine(stage,"app"),UseShellExecute=false,CreateNoWindow=true,
                RedirectStandardOutput=true,RedirectStandardError=true
            };
            using(var p=Process.Start(check)){
                p.BeginErrorReadLine();p.BeginOutputReadLine();
                if(!p.WaitForExit(120000)){p.Kill();p.WaitForExit();throw new InvalidOperationException("timeout");}
                if(p.ExitCode!=0)throw new InvalidOperationException("test");
            }
            if(Directory.Exists(folder)){
                if(!File.Exists(Path.Combine(folder,"InkShelf.exe"))||!File.Exists(Path.Combine(folder,"app","server.py"))||
                   (File.GetAttributes(folder)&FileAttributes.ReparsePoint)!=0)throw new IOException();
                Directory.Move(folder,old);
            }
            try {Directory.Move(stage,folder);}
            catch {if(Directory.Exists(old)&&!Directory.Exists(folder))Directory.Move(old,folder);throw;}
            // Keep the previous installation intact in case it contains user-added files.
        }finally{if(Directory.Exists(stage))Directory.Delete(stage,true);}
    }
    void Shortcut(){
        object shell=Activator.CreateInstance(Type.GetTypeFromProgID("WScript.Shell"));
        string shortcut=Path.Combine(Environment.GetFolderPath(Environment.SpecialFolder.DesktopDirectory),"墨架 InkShelf 预览版.lnk");
        var link=shell.GetType().InvokeMember("CreateShortcut",BindingFlags.InvokeMethod,null,shell,new object[]{shortcut});
        var t=link.GetType();
        t.InvokeMember("TargetPath",BindingFlags.SetProperty,null,link,new object[]{Path.Combine(folder,"InkShelf.exe")});
        t.InvokeMember("WorkingDirectory",BindingFlags.SetProperty,null,link,new object[]{folder});
        t.InvokeMember("Save",BindingFlags.InvokeMethod,null,link,null);
    }
    async void Install(object sender,EventArgs e){
        if(done){
            try {Process.Start(Path.Combine(folder,"InkShelf.exe"));Close();}
            catch {MessageBox.Show("请从应用目录启动墨架。");}
            return;
        }
        writing=true;action.Enabled=false;info.Text="正在安装阅读器、书库引擎和离线模型…";
        var progress=new Progress<int>(v=>{bar.Value=v;if(v==98)info.Text="正在自检临时书库、超分和 EPUB 制作…";});
        try{
            await Task.Run(()=>Unpack(progress));
            done=true;bar.Value=100;action.Text="打开墨架";
            info.Text="已安装。首次使用可直接打开墨架。\n\n如果要接着使用 Mac 版书库，请先迁入加密索引和文件夹。\n已有 Windows 书库不会被覆盖。";
            migrate.Visible=!File.Exists(Path.Combine(Environment.GetFolderPath(Environment.SpecialFolder.LocalApplicationData),"InkShelfCommunity","catalog.ink"));
            try{Shortcut();}catch{info.Text="安装成功，桌面快捷方式创建失败。程序位置为\n"+folder;}
        }catch(InvalidOperationException){
            info.Text="安装自检未通过。请先安装 Microsoft Visual C++ x64 运行库，再重试。原书库没有被替换。";action.Text="重试";
        }catch{info.Text="安装未完成。请关闭正在运行的墨架，检查可用空间和目录权限后重试。";action.Text="重试";}
        finally{action.Enabled=true;writing=false;}
    }
}
