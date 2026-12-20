using System;
using System.IO;
using System.IO.Compression;
using System.Reflection;
using System.Windows.Forms;
using System.Diagnostics;

class Setup {
    [STAThread]
    static int Main(string[] args) {
        bool test = args.Length == 2 && args[0] == "--extract";
        string dest = test ? Path.GetFullPath(args[1]) :
            Path.Combine(Environment.GetFolderPath(Environment.SpecialFolder.LocalApplicationData),"ClassSense");
        string stage = dest + ".install-" + Guid.NewGuid().ToString("N");
        try {
            if (Directory.Exists(dest) || File.Exists(dest))
                throw new IOException("An installation already exists at " + dest +
                    ". Setup will not replace student records or settings.");
            if (!test && MessageBox.Show("Install ClassSense for this Windows account?\n\n" +
                dest + "\n\nAllow 2 GB of free space. Academic prototype for local evaluation.",
                "ClassSense setup",MessageBoxButtons.OKCancel)!=DialogResult.OK) return 0;

            Directory.CreateDirectory(stage);
            using (Stream input = Assembly.GetExecutingAssembly().GetManifestResourceStream("payload"))
            using (ZipArchive archive = new ZipArchive(input,ZipArchiveMode.Read)) {
                archive.ExtractToDirectory(stage);
            }
            if (!File.Exists(Path.Combine(stage,"runtime","python.exe")) ||
                !File.Exists(Path.Combine(stage,"src","main.py"))) throw new IOException("Incomplete payload.");
            Directory.Move(stage,dest);
            if (!test) {
                string programs = Environment.GetFolderPath(Environment.SpecialFolder.Programs);
                string shortcut = Path.Combine(programs,"ClassSense.lnk");
                try {
                    if (!File.Exists(shortcut)) {
                        dynamic shell = Activator.CreateInstance(Type.GetTypeFromProgID("WScript.Shell"));
                        dynamic link = shell.CreateShortcut(shortcut);
                        link.TargetPath = Path.Combine(dest,"runtime","pythonw.exe");
                        link.Arguments = "-E -s -B -X utf8 \"src\\main.py\"";
                        link.WorkingDirectory = dest;
                        link.Save();
                    }
                } catch (Exception) {
                    MessageBox.Show("Shortcut unavailable. Launch ClassSense.cmd in the installation folder.");
                }
                MessageBox.Show("ClassSense installed. Open Launch ClassSense.cmd or the Start menu shortcut.",
                                "ClassSense setup");
                Process.Start("explorer.exe", "\"" + dest + "\"");
            }
            return 0;
        } catch(Exception e) {
            if (Directory.Exists(stage)) {
                try { Directory.Delete(stage,true); } catch (IOException) {}
            }
            if (test) Console.Error.WriteLine(e.ToString());
            else MessageBox.Show(e.Message,"ClassSense setup failed");
            return 1;
        }
    }
}
