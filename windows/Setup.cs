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
    readonly Label info=new Label {Text="Windows x64 预览版   ·   "+InstallFiles.Version+"     /     完整离线安装包",Location=new Point(30,79),Size=new Size(545,31)};
    readonly Label pathLabel=new Label {Text="安装位置",Location=new Point(30,128),AutoSize=true};
    readonly TextBox dest=new TextBox {Location=new Point(32,155),Width=427,Text=InstallFiles.Previous()};
    readonly Button browse=new Button {Text="浏览…",Location=new Point(470,151),Size=new Size(98,34)};
    readonly Label hint=new Label {Location=new Point(30,191),Size=new Size(547,51),ForeColor=Color.FromArgb(50,86,70),UseMnemonic=false};
    readonly Label data=new Label {Text="书库与程序分开保存。更换安装目录不会迁移已有漫画。\n新漫画的保存位置可在墨架「设置 → 存储位置」中更改。",Location=new Point(30,250),Size=new Size(547,54)};
    readonly Label status=new Label {Location=new Point(30,326),Size=new Size(545,68),UseMnemonic=false};
    readonly Button action=new Button {Text="安装墨架",Location=new Point(422,401),Size=new Size(146,41),BackColor=Color.FromArgb(24,79,67),ForeColor=Color.White,FlatStyle=FlatStyle.Flat};
    readonly ProgressBar bar=new ProgressBar {Location=new Point(32,309),Size=new Size(536,9)};
    readonly Button migrate=new Button {Text="迁入已有书库…",Visible=false,Location=new Point(30,401),Size=new Size(165,41)};
    string folder,backup;
    long bytes;
    bool writing,done;
    void PathHint(){
        if(writing||done)return;
        hint.Text="请预留 1.5 GB 空间。安装后会创建桌面快捷方式。";
        try{
            var p=dest.Text.Trim().Trim('"');
            if(p.Length>=3&&p[1]==':'&&(p[2]=='\\'||p[2]=='/')){
                var d=new DriveInfo(Path.GetPathRoot(p));
                if(d.IsReady&&d.DriveType!=DriveType.Network)
                    hint.Text=d.Name+"  可用 "+(d.AvailableFreeSpace/1073741824d).ToString("0.0")+" GB，需预留 1.5 GB。安装后会创建桌面快捷方式。";
            }
        }catch{}
        status.Text="卸载时可在 Windows「已安装的应用」中找到墨架。\n卸载保留漫画、加密索引和凭据。";
    }
    void Choose(object sender,EventArgs e){
        if(done){
            try{Process.Start(new ProcessStartInfo(folder){UseShellExecute=true});}
            catch{MessageBox.Show(this,"请复制安装路径，在文件资源管理器中打开。");}
            return;
        }
        using(var box=new FolderBrowserDialog{Description="选择安装目录。选盘符或非空目录时会建议使用 InkShelf 子目录。",ShowNewFolderButton=true}){
            if(Directory.Exists(dest.Text))box.SelectedPath=dest.Text;
            if(box.ShowDialog(this)!=DialogResult.OK)return;
            try{dest.Text=InstallFiles.Suggest(box.SelectedPath);}
            catch{dest.Text=box.SelectedPath;}
        }
    }
    [STAThread] static void Main(){
        Application.EnableVisualStyles();
        Application.SetCompatibleTextRenderingDefault(false);
        Application.Run(new Installer());
    }
    Installer(){
        SuspendLayout();Text="安装墨架"; Font=new Font("Microsoft YaHei UI",10);
        Icon=Icon.ExtractAssociatedIcon(Application.ExecutablePath);
        AutoScaleMode=AutoScaleMode.Dpi;AutoScaleDimensions=new SizeF(96,96);ClientSize=new Size(600,470);FormBorderStyle=FormBorderStyle.FixedDialog;
        MaximizeBox=false;StartPosition=FormStartPosition.CenterScreen;
        BackColor=Color.FromArgb(247,248,244);
        Controls.AddRange(new Control[]{title,info,pathLabel,dest,browse,hint,data,action,bar,migrate,status});
        ResumeLayout(true);dest.TextChanged+=(s,e)=>PathHint();browse.Click+=Choose;PathHint();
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
                    bytes+=item.Length; int percent=++n*97/zip.Entries.Count;
                    if(percent!=prev){prev=percent;progress.Report(percent);}
                }
            }
            progress.Report(98);
            // Run an offline, disposable check before activating this build.
            var check=new ProcessStartInfo(Path.Combine(stage,"python","python.exe"),"-I -B -X utf8 selfcheck.py"){
                WorkingDirectory=Path.Combine(stage,"app"),UseShellExecute=false,CreateNoWindow=true,
                RedirectStandardOutput=true,RedirectStandardError=true
            };
            check.EnvironmentVariables["TEMP"]=Path.GetTempPath();
            using(var p=Process.Start(check)){
                p.BeginErrorReadLine();p.BeginOutputReadLine();
                if(!p.WaitForExit(120000)){p.Kill();p.WaitForExit();throw new InvalidOperationException("timeout");}
                if(p.ExitCode!=0)throw new InvalidOperationException("test");
            }
            if(!File.Exists(Path.Combine(stage,"Uninstall.exe")))throw new InvalidDataException();
            // Recheck after the slow extraction; never replace an unrelated folder.
            if(Directory.Exists(folder)){
                if((File.GetAttributes(folder)&FileAttributes.ReparsePoint)!=0||
                   (!InstallFiles.Installed(folder)&&!InstallFiles.Empty(folder)))throw new IOException();
                Directory.Move(folder,old);
            }
            try {Directory.Move(stage,folder);}
            catch {if(Directory.Exists(old)&&!Directory.Exists(folder))Directory.Move(old,folder);throw;}
            if(Directory.Exists(old)){
                backup=old;
                try{Directory.Delete(old,false);backup=null;}catch(IOException){}catch(UnauthorizedAccessException){}
            }
        }finally{if(Directory.Exists(stage))Directory.Delete(stage,true);}
    }
    async void Install(object sender,EventArgs e){
        if(done){
            try {Process.Start(Path.Combine(folder,"InkShelf.exe"));Close();}
            catch {MessageBox.Show("请从应用目录启动墨架。");}
            return;
        }
        if(writing)return;
        try{
            folder=InstallFiles.Validate(dest.Text);
            dest.Text=folder;
        }catch(ArgumentException ex){status.Text=ex.Message;return;}
        catch{status.Text="请检查盘符、路径和目录权限，或选择其他文件夹。";return;}
        writing=true;action.Enabled=browse.Enabled=false;dest.ReadOnly=true;
        bar.Value=0;bytes=0;backup=null;
        status.Text="正在安装阅读器、书库引擎和离线模型…";
        var progress=new Progress<int>(v=>{if(writing){bar.Value=v;if(v==98)status.Text="正在自检临时书库、超分和 EPUB 制作…";}});
        try{
            await Task.Run(()=>Unpack(progress));
            done=true;bar.Value=100;action.Text="打开墨架";browse.Text="打开目录";
            pathLabel.Text="已安装到";
            hint.Text="卸载可使用 Windows「已安装的应用」或此目录中的 Uninstall.exe。";
            status.Text=backup==null?"安装成功。原书库和其他目录中的旧版程序均未改动。":"安装成功。旧程序已保留在同级目录 "+Path.GetFileName(backup)+"。";
            migrate.Visible=!File.Exists(Path.Combine(InstallFiles.Data,"catalog.ink"));
            if(migrate.Visible)data.Text="首次使用可直接打开墨架。如需迁入其他设备的书库，请在首次启动前选择「迁入已有书库」。";
            try{InstallFiles.Register(folder,bytes);}
            catch{hint.Text="无法注册系统卸载入口，请使用安装目录中的 Uninstall.exe。";}
            try{InstallFiles.Shortcut(folder,false);}
            catch{status.Text+="\n桌面快捷方式创建失败，请点「打开目录」。";}
        }catch(InvalidOperationException){
            status.Text="安装自检未通过。请检查 Microsoft Visual C++ x64 运行库后重试。原书库没有被替换。";action.Text="重试";
        }catch{status.Text="安装未完成。请退出墨架，检查磁盘空间和目录权限，或另选空文件夹。";action.Text="重试";}
        finally{action.Enabled=browse.Enabled=true;dest.ReadOnly=done;writing=false;}
    }
}
