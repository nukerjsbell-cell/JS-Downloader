using System;
using System.IO;
using System.Text;
using System.Security.Cryptography;
using System.Diagnostics;
using System.Collections.Generic;
using System.Web.Script.Serialization;

[assembly:System.Reflection.AssemblyTitle("JS Downloader Browser Host")]
[assembly:System.Reflection.AssemblyVersion("0.3.0.0")]
class NativeHost {
    static byte[] Read(Stream input, int length) {
        byte[] bytes = new byte[length];
        int offset = 0;
        while (offset < length) {
            int count = input.Read(bytes, offset, length - offset);
            if (count == 0) throw new EndOfStreamException();
            offset += count;
        }
        return bytes;
    }
    static int Main(string[] args) {
        try {
            string dir = Environment.GetEnvironmentVariable("JSD_HOME") ?? Path.Combine(Environment.GetFolderPath(Environment.SpecialFolder.LocalApplicationData),"JS Downloader");
            string allow = Path.Combine(dir,"browser","origins.txt");
            if (!File.Exists(allow) || !Array.Exists(args, a => Array.IndexOf(File.ReadAllLines(allow),a) >= 0)) return 2;
            Stream input = Console.OpenStandardInput(), output = Console.OpenStandardOutput();
            int n = BitConverter.ToInt32(Read(input,4),0);
            if (n < 2 || n > 262144) return 3;
            JavaScriptSerializer json = new JavaScriptSerializer();
            var msg = json.Deserialize<Dictionary<string,string[]>>(Encoding.UTF8.GetString(Read(input,n)));
            string[] links = msg["links"];
            if (links.Length == 0 || links.Length > 128) return 4;
            foreach(string link in links) {
                Uri u;
                if (link.Length > 16000 || !Uri.TryCreate(link,UriKind.Absolute,out u) || (u.Scheme!="https" && u.Scheme!="http" && u.Scheme!="magnet") || u.UserInfo!="") return 4;
            }
            string inbox = Path.Combine(dir,"inbox");
            Directory.CreateDirectory(inbox);
            string file = Path.Combine(inbox,Guid.NewGuid().ToString("N"));
            byte[] encrypted = ProtectedData.Protect(Encoding.UTF8.GetBytes(json.Serialize(links)),null,DataProtectionScope.CurrentUser);
            File.WriteAllText(file+".tmp",Convert.ToBase64String(encrypted));
            File.Move(file+".tmp",file+".links");
            byte[] reply = Encoding.UTF8.GetBytes("{\"accepted\":true}");
            output.Write(BitConverter.GetBytes(reply.Length),0,4);
            output.Write(reply,0,reply.Length);
            output.Flush();
            return 0;
        } catch { return 1; }
    }
}
