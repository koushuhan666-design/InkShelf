using System;
using System.IO;
using System.Collections.Generic;
using System.Security.Cryptography;

// Only entries from the embedded build inventory are candidates for removal.
// No recursive directory deletion, even inside the application folder.
internal static class Inventory {
    static bool Link(string path){return (File.GetAttributes(path)&FileAttributes.ReparsePoint)!=0;}
    public static int Remove(string root,TextReader list,Action<int> progress){
        root=Path.GetFullPath(root).TrimEnd(Path.DirectorySeparatorChar);
        if(Link(root)||File.Exists(Path.Combine(root,".inkshelf-id"))||File.Exists(Path.Combine(root,"catalog.ink")))
            throw new IOException();
        var dirs=new HashSet<string>(StringComparer.OrdinalIgnoreCase);
        var paths=new List<string>();
        int kept=0;
        string line;
        while((line=list.ReadLine())!=null){
            if(line.Length<67||line[64]!=' '||line[65]!=' ')throw new InvalidDataException();
            string relative=line.Substring(66).Replace('/',Path.DirectorySeparatorChar);
            string path=Path.GetFullPath(Path.Combine(root,relative));
            if(!path.StartsWith(root+Path.DirectorySeparatorChar,StringComparison.OrdinalIgnoreCase)||
               Path.IsPathRooted(relative)||relative.Contains(":")||relative.Contains(".."+Path.DirectorySeparatorChar))
                throw new InvalidDataException();
            for(var d=Path.GetDirectoryName(path);!String.Equals(d,root,StringComparison.OrdinalIgnoreCase);d=Path.GetDirectoryName(d)){
                if(!dirs.Add(d))break;
                if(Directory.Exists(d)&&(Link(d)||File.Exists(Path.Combine(d,".inkshelf-id"))||
                   File.Exists(Path.Combine(d,"catalog.ink"))||File.Exists(Path.Combine(d,".sealed"))))
                    throw new IOException();
            }
            if(!File.Exists(path))continue;
            if(Link(path))throw new IOException();
            string actual;
            using(var f=File.OpenRead(path))
            using(var hash=SHA256.Create())actual=BitConverter.ToString(hash.ComputeHash(f)).Replace("-","");
            if(String.Equals(actual,line.Substring(0,64),StringComparison.OrdinalIgnoreCase))paths.Add(path);
            else kept++;
        }
        for(int i=0;i<paths.Count;i++){
            File.Delete(paths[i]);
            if(i%30==0)progress(10+i*88/paths.Count);
        }
        var order=new List<string>(dirs);
        order.Sort((a,b)=>b.Length.CompareTo(a.Length));
        foreach(var d in order){
            try{Directory.Delete(d,false);}catch(IOException){}catch(UnauthorizedAccessException){}
        }
        return kept;
    }
}
