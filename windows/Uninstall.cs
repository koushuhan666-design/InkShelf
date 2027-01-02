using System;
using System.IO;
using System.Drawing;
using System.Reflection;
using System.Diagnostics;
using System.Threading.Tasks;
using System.Windows.Forms;

sealed class Uninstaller:Form {
    readonly string dir=AppDomain.CurrentDomain.BaseDirectory.TrimEnd('\\');
    readonly Button action=new Button {Text="卸载墨架",Location=new Point(400,278),Size=new Size(126,40)};
    readonly Button cancel=new Button {Text="取消",Location=new Point(278,278),Size=new Size(106,40)};
    readonly ProgressBar bar=new ProgressBar {Location=new Point(30,161),Size=new Size(496,9)};
    readonly Label message=new Label {Location=new Point(27,189),Size=new Size(502,78),Text="将移除程序和对应的快捷方式。漫画、加密索引、密钥、缓存和个人设置会保留。请先退出墨架。"};
    bool busy,done;
    [STAThread] static void Main(){
        Application.EnableVisualStyles();
        Application.SetCompatibleTextRenderingDefault(false);
        Application.Run(new Uninstaller());
    }
    Uninstaller(){
        SuspendLayout();Text="卸载墨架";Font=new Font("Microsoft YaHei UI",10);
        AutoScaleMode=AutoScaleMode.Dpi;AutoScaleDimensions=new SizeF(96,96);
        ClientSize=new Size(558,346);FormBorderStyle=FormBorderStyle.FixedDialog;
        StartPosition=FormStartPosition.CenterScreen;MaximizeBox=false;BackColor=Color.FromArgb(247,248,244);
        Controls.AddRange(new Control[]{new Label{Text="卸载墨架",Font=new Font("Microsoft YaHei UI",19,FontStyle.Bold),
            ForeColor=Color.FromArgb(24,79,67),Location=new Point(24,21),AutoSize=true},
            new Label{Text="程序位置",AutoSize=true,Location=new Point(27,79)},
            new TextBox{Text=dir,ReadOnly=true,Location=new Point(30,107),Width=496},bar,message,action,cancel});
        ResumeLayout(true);action.Click+=Remove;cancel.Click+=(s,e)=>Close();CancelButton=cancel;
        FormClosing+=(s,e)=>e.Cancel=busy;
        FormClosed+=(s,e)=>{if(done)Finish();};
    }
    int Clean(IProgress<int> progress){
        foreach(var p in Process.GetProcessesByName("InkShelf")){
            using(p){
                try{if(InstallFiles.Same(Path.GetDirectoryName(p.MainModule.FileName),dir))throw new IOException();}
                catch(InvalidOperationException){}
            }
        }
        using(var stream=Assembly.GetExecutingAssembly().GetManifestResourceStream("InstalledFiles"))
        using(var list=new StreamReader(stream))return Inventory.Remove(dir,list,progress.Report);
    }
    async void Remove(object sender,EventArgs e){
        if(done){Close();return;}
        if(busy)return;
        if(!InstallFiles.Same(Path.Combine(dir,"Uninstall.exe"),Application.ExecutablePath)||
           (!InstallFiles.Installed(dir)&&!InstallFiles.Registered(dir))||InstallFiles.Same(dir,InstallFiles.Data)||!File.Exists(Path.Combine(dir,"Uninstall.exe"))){
            message.Text="请从原安装目录运行 Uninstall.exe。";return;
        }
        busy=true;action.Enabled=cancel.Enabled=false;bar.Value=4;
        message.Text="正在核对安装文件，保留新增或已修改的文件…";
        var progress=new Progress<int>(v=>{if(busy)bar.Value=v;});
        try{
            int kept=await Task.Run(()=>Clean(progress));
            bool shortcut=true;try{InstallFiles.Shortcut(dir,true);}catch{shortcut=false;}
            InstallFiles.Unregister(dir);
            done=true;bar.Value=100;action.Text="完成";cancel.Visible=false;
            message.Text="卸载完成，书库和个人数据已保留。"+(shortcut?"":"请手动检查快捷方式。")+(kept>0?"保留了 "+kept+" 个已修改的文件。":"")+
                "\n关闭此窗口后将清理卸载程序，非空文件夹会保留。";
        }catch{message.Text="卸载未完成。请先退出墨架，检查文件是否被占用、目录是否可写，再重试。";action.Text="重试";}
        finally{busy=false;action.Enabled=cancel.Enabled=true;}
    }
    void Finish(){
        // Windows locks the running image. A system shell removes just that file
        // after exit and attempts a nonrecursive removal of the empty directory.
        var p=new ProcessStartInfo(Path.Combine(Environment.SystemDirectory,"cmd.exe"),
            "/d /v:off /q /c ping.exe -n 3 127.0.0.1 >nul & del /q \"%INK_UNINSTALL_FILE%\" && rd \"%INK_UNINSTALL_DIR%\""){
            WorkingDirectory=Environment.SystemDirectory,UseShellExecute=false,CreateNoWindow=true};
        p.EnvironmentVariables["INK_UNINSTALL_FILE"]=Application.ExecutablePath;
        p.EnvironmentVariables["INK_UNINSTALL_DIR"]=dir;
        try{Process.Start(p);}catch{MessageBox.Show("卸载完成。关闭后可手动移除 Uninstall.exe。");}
    }
}
