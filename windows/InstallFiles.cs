using System;
using System.IO;
using System.Collections.Generic;
using System.Security.Cryptography;
using System.Text;
using System.Windows.Forms;
using System.Reflection;
using Microsoft.Win32;

internal static class InstallFiles {
    public const string Version="2.1.29";
    const string Settings=@"Software\InkShelf\WindowsPreview";
    static readonly string Local=Environment.GetFolderPath(Environment.SpecialFolder.LocalApplicationData);
    public static readonly string Data=Path.Combine(Local,"InkShelfCommunity");
    public static readonly string Default=Path.Combine(Local,"Programs","InkShelf","WindowsPreview");
    public static bool Same(string a,string b){return String.Equals(a,b,StringComparison.OrdinalIgnoreCase);}
    public static bool Installed(string p){
        return File.Exists(Path.Combine(p,"InkShelf.exe"))&&File.Exists(Path.Combine(p,"app","server.py"))
            &&File.Exists(Path.Combine(p,"python","python.exe"))&&File.Exists(Path.Combine(p,"Windows.md"));
    }
    public static string Previous(){
        try{
            using(var k=Registry.CurrentUser.OpenSubKey(Settings)){
                var p=k?.GetValue("InstallLocation") as string;
                if(!String.IsNullOrEmpty(p)&&Installed(p))return p;
            }
        }catch{}
        return Default;
    }
    public static bool Empty(string p){
        using(var it=Directory.EnumerateFileSystemEntries(p).GetEnumerator())return !it.MoveNext();
    }
    public static string Suggest(string p){
        if(!Same(p,Path.GetPathRoot(p))&&(Installed(p)||Empty(p)))return p;
        return Path.Combine(p,"InkShelf");
    }
    public static string Validate(string value){
        string p=value.Trim().Trim('"').Replace('/','\\');
        if(p.Length<3||p[1]!=':'||p[2]!='\\'||p.IndexOf(':',2)>=0)
            throw new ArgumentException(@"请指定本机完整路径，例如 D:\应用\墨架。");
        foreach(var part in p.Substring(3).TrimEnd('\\').Split('\\'))
            if(part.Length==0||part.EndsWith(".")||part.EndsWith(" ")||part.IndexOfAny(Path.GetInvalidFileNameChars())>=0)
                throw new ArgumentException("请指定有效的程序子目录，不要直接安装到盘符根目录。");
        p=Path.GetFullPath(p).TrimEnd('\\');
        var drive=new DriveInfo(Path.GetPathRoot(p));
        if(!drive.IsReady||drive.DriveType==DriveType.Network)
            throw new ArgumentException("请选取可用的本地磁盘。漫画可另存到网络书库。");
        if(p.Length>125)
            throw new ArgumentException("路径较长，请选择离盘符更近的文件夹。");
        if(File.Exists(p))throw new ArgumentException("这里已有同名文件，请另选文件夹。");
        for(var d=new DirectoryInfo(p);d!=null;d=d.Parent){
            if(Same(d.FullName,Data)||File.Exists(Path.Combine(d.FullName,".inkshelf-id"))||
                File.Exists(Path.Combine(d.FullName,"catalog.ink"))||File.Exists(Path.Combine(d.FullName,".sealed")))
                throw new ArgumentException("程序目录不能放在书库或个人数据目录中。");
            if(d.Exists&&(d.Attributes&FileAttributes.ReparsePoint)!=0)
                throw new ArgumentException("请选择本地实际目录，不要使用目录链接。");
            if(!Same(d.FullName,p)&&Installed(d.FullName))
                throw new ArgumentException("请选择现有墨架程序目录本身，或另选空文件夹。");
        }
        if(Directory.Exists(p)&&!Empty(p)&&!Installed(p))
            throw new ArgumentException("这里已有其他文件，请选择空文件夹或已有的墨架程序目录。");
        if(drive.AvailableFreeSpace<1536L*1024*1024)
            throw new ArgumentException("所选磁盘剩余空间不足，请预留 1.5 GB 或换一个盘。");
        return p;
    }
    static string Key(string dir){
        using(var hash=SHA256.Create()){
            var id=BitConverter.ToString(hash.ComputeHash(Encoding.UTF8.GetBytes(dir.ToUpperInvariant())),0,12).Replace("-","");
            return @"Software\Microsoft\Windows\CurrentVersion\Uninstall\InkShelfPreview-"+id;
        }
    }
    public static void Register(string dir,long bytes){
        using(var k=Registry.CurrentUser.CreateSubKey(Key(dir))){
            k.SetValue("DisplayName","墨架 InkShelf · Windows 预览版 ("+Path.GetPathRoot(dir).TrimEnd('\\')+")");
            k.SetValue("DisplayVersion",Version);
            k.SetValue("InstallLocation",dir);
            k.SetValue("DisplayIcon","\""+Path.Combine(dir,"InkShelf.exe")+"\",0");
            k.SetValue("UninstallString","\""+Path.Combine(dir,"Uninstall.exe")+"\"");
            k.SetValue("EstimatedSize",(int)((bytes+1023)/1024),RegistryValueKind.DWord);
            k.SetValue("NoModify",1,RegistryValueKind.DWord);
            k.SetValue("NoRepair",1,RegistryValueKind.DWord);
        }
        using(var k=Registry.CurrentUser.CreateSubKey(Settings))k.SetValue("InstallLocation",dir);
    }
    public static bool Registered(string dir){
        try{
            using(var k=Registry.CurrentUser.OpenSubKey(Key(dir)))
                return k!=null&&Same(k.GetValue("InstallLocation") as string,dir);
        }catch{return false;}
    }
    public static void Unregister(string dir){
        using(var k=Registry.CurrentUser.OpenSubKey(Settings,true)){
            if(k!=null&&Same(k.GetValue("InstallLocation") as string,dir))k.DeleteValue("InstallLocation",false);
        }
        Registry.CurrentUser.DeleteSubKey(Key(dir),false);
    }
    public static void Shortcut(string dir,bool remove){
        string path=Path.Combine(Environment.GetFolderPath(Environment.SpecialFolder.DesktopDirectory),"墨架 InkShelf 预览版.lnk");
        if(remove&&!File.Exists(path))return;
        object shell=Activator.CreateInstance(Type.GetTypeFromProgID("WScript.Shell"));
        var link=shell.GetType().InvokeMember("CreateShortcut",BindingFlags.InvokeMethod,null,shell,new object[]{path});
        var t=link.GetType();
        string exe=Path.Combine(dir,"InkShelf.exe");
        if(remove){
            var target=t.InvokeMember("TargetPath",BindingFlags.GetProperty,null,link,null) as string;
            if(Same(target,exe))File.Delete(path);
            return;
        }
        t.InvokeMember("TargetPath",BindingFlags.SetProperty,null,link,new object[]{exe});
        t.InvokeMember("WorkingDirectory",BindingFlags.SetProperty,null,link,new object[]{dir});
        t.InvokeMember("Save",BindingFlags.InvokeMethod,null,link,null);
    }
}
