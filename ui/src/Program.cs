// Program.cs - Punto de entrada de ResurgeBoot.exe.
//
// Uso normal: doble clic. Sin login ni configuración.
//
// Opciones ocultas para desarrollo y pruebas:
//   --selftest CASOS.json SALIDA.txt  Comprueba la búsqueda en C# con los mismos
//                                     casos que las pruebas del motor en Python.
//   --capturas CARPETA                Guarda imágenes PNG de las 3 ventanas.
//   --simulacion-auto MODELO MACOS SALIDA.txt [SEGUNDOS]
//                                     (con SEGUNDOS: cancela pasado ese tiempo)
//                                     Simulación (dry-run) completa a través de la
//                                     ventana de progreso, sin clics; guarda el registro.
//   --permitir-virtual                Lista también discos virtuales (VHD) para
//                                     probar con engine\tests\prueba_vhd.ps1.
//   --idioma es|en                    Fuerza el idioma (sin guardarlo).

using System;
using System.Collections;
using System.Collections.Generic;
using System.Drawing;
using System.Drawing.Imaging;
using System.IO;
using System.Linq;
using System.Text;
using System.Web.Script.Serialization;
using System.Windows.Forms;

namespace ResurgeBoot
{
    public static class Program
    {
        public static bool AllowVirtual;

        [STAThread]
        static int Main(string[] args)
        {
            Application.EnableVisualStyles();                 // barra verde y controles modernos
            Application.SetCompatibleTextRenderingDefault(false);
            L.Init();

            var list = new List<string>(args);
            AllowVirtual = list.Remove("--permitir-virtual");
            int i = list.IndexOf("--idioma");
            if (i >= 0 && i + 1 < list.Count) { L.SetLanguageForTest(list[i + 1]); list.RemoveRange(i, 2); }

            if (list.Count == 3 && list[0] == "--selftest") return RunSelfTest(list[1], list[2]);
            if (list.Count == 2 && list[0] == "--capturas") return RunCaptures(list[1]);
            if ((list.Count == 4 || list.Count == 5) && list[0] == "--simulacion-auto")
                return RunAutoSimulation(list[1], list[2], list[3], list.Count == 5 ? int.Parse(list[4]) : 0);

            Application.Run(new MainForm());
            return 0;
        }

        /// <summary>Carga la base de datos desde el motor (esperando a que termine).</summary>
        static ModelDatabase LoadDatabase()
        {
            var modelos = EngineClient.QueryAsync("modelos");
            var versiones = EngineClient.QueryAsync("versiones");
            return ModelDatabase.FromEngine(EngineClient.ResultOf(modelos.Result), EngineClient.ResultOf(versiones.Result));
        }

        // ------------------------------------------------------------------
        // --selftest: misma batería de búsquedas que engine/tests/search_cases.json
        // ------------------------------------------------------------------

        static int RunSelfTest(string casesPath, string outPath)
        {
            var report = new StringBuilder();
            int failures = 0;
            try
            {
                var db = LoadDatabase();
                var json = new JavaScriptSerializer();
                var root = json.Deserialize<Dictionary<string, object>>(File.ReadAllText(casesPath, Encoding.UTF8));
                foreach (Dictionary<string, object> c in (ArrayList)root["casos"])
                {
                    string q = (string)c["q"];
                    var ids = db.Search(q).Select(m => m.Id).ToList();
                    var problems = new List<string>();
                    object v;
                    if (c.TryGetValue("primero", out v) && (ids.Count == 0 || ids[0] != (string)v))
                        problems.Add("primero=" + (ids.Count > 0 ? ids[0] : "(nada)") + " esperado " + v);
                    if (c.TryGetValue("total", out v) && ids.Count != Convert.ToInt32(v))
                        problems.Add("total=" + ids.Count + " esperado " + v);
                    if (c.TryGetValue("contiene", out v))
                        foreach (object x in (ArrayList)v) if (!ids.Contains((string)x)) problems.Add("falta " + x);
                    if (c.TryGetValue("no_contiene", out v))
                        foreach (object x in (ArrayList)v) if (ids.Contains((string)x)) problems.Add("sobra " + x);
                    if (problems.Count > 0) failures++;
                    report.AppendLine((problems.Count == 0 ? "OK   " : "FAIL ") + "\"" + q + "\" -> " +
                                      string.Join(", ", ids.Take(6)) + (problems.Count > 0 ? "   [" + string.Join("; ", problems) + "]" : ""));
                }
                // Los desplegables deben cubrir todos los modelos.
                int total = ModelDatabase.Categories.Sum(cat => db.ByCategory(cat).Count);
                report.AppendLine((total == db.Models.Count ? "OK   " : "FAIL ") + "desplegables: " + total + " de " + db.Models.Count);
                if (total != db.Models.Count) failures++;
                // Barra de tareas (ITaskbarList3).
                report.AppendLine((Taskbar.Available ? "OK   " : "FAIL ") + "ITaskbarList3 disponible");
                if (!Taskbar.Available) failures++;
                // Ejemplo del enunciado.
                var imac = db.Get("iMac14,4");
                L.SetLanguageForTest("es");
                report.AppendLine("ES: " + imac.Display);
                L.SetLanguageForTest("en");
                report.AppendLine("EN: " + imac.Display);
                // Orden de los desplegables (para comparar con Python).
                foreach (string cat in ModelDatabase.Categories)
                    report.AppendLine(cat + ": " + string.Join(" ", db.ByCategory(cat).Select(m => m.Id)));
            }
            catch (Exception ex)
            {
                report.AppendLine("EXCEPCION: " + ex);
                failures++;
            }
            report.AppendLine(failures == 0 ? "RESULTADO: OK" : "RESULTADO: " + failures + " fallos");
            File.WriteAllText(outPath, report.ToString(), new UTF8Encoding(false));
            return failures == 0 ? 0 : 1;
        }

        // ------------------------------------------------------------------
        // --capturas: imágenes de las 3 ventanas con datos reales del motor
        // ------------------------------------------------------------------

        static int RunCaptures(string dir)
        {
            Directory.CreateDirectory(dir);
            var db = LoadDatabase();
            string suffix = "_" + L.Language;

            var main = new MainForm();
            main.UseDatabase(db);
            main.StartPosition = FormStartPosition.Manual;
            main.Location = new Point(-3000, -3000);   // fuera de la pantalla
            main.Show();
            main.SetDrives(new List<DriveItem>
            {
                new DriveItem { Number = 3, Name = "SanDisk Cruzer Blade", Size = 16008609792, Id = "X", Letters = { "E" } },
            });
            main.SelectModel(db.Get("iMac14,4"));
            Save(main, Path.Combine(dir, "1_principal" + suffix + ".png"));

            var dev = new DeviceForm(db, null);
            dev.StartPosition = FormStartPosition.Manual;
            dev.Location = new Point(-3000, -3000);
            dev.Show();
            dev.SetSearchText("imac 2014");
            Save(dev, Path.Combine(dir, "2_elegir" + suffix + ".png"));

            var prog = new ProgressForm(main, false);
            prog.StartPosition = FormStartPosition.Manual;
            prog.Location = new Point(-3000, -3000);
            prog.Show();
            prog.ShowSample(45, L.IsSpanish ? "Descargando macOS Sequoia · 380 / 843 MB" : "Downloading macOS Sequoia · 380 / 843 MB");
            Save(prog, Path.Combine(dir, "3_progreso" + suffix + ".png"));

            // Error de ejemplo durante la copia (ejecución real): texto que vería el usuario.
            var err = new ProgressForm(main, false);
            err.StartPosition = FormStartPosition.Manual;
            err.Location = new Point(-3000, -3000);
            err.Show();
            // Mensaje largo de verdad (fallo real con un pendrive) para comprobar que no se corta.
            err.ShowSampleResult(75, "formatear", "PARTICION",
                L.IsSpanish ? "No se pudo preparar el pendrive (borrar, GPT o crear la partición). PowerShell falló: Initialize-Disk : The disk has already been initialized. Activity ID: {2a3c2840-8fa0-0009-cd36-3c2aa08fdd01}"
                            : "Could not prepare the USB drive (erase, GPT or create the partition). PowerShell failed: Initialize-Disk : The disk has already been initialized. Activity ID: {2a3c2840-8fa0-0009-cd36-3c2aa08fdd01}");
            Save(err, Path.Combine(dir, "4_error" + suffix + ".png"));
            return 0;
        }

        // ------------------------------------------------------------------
        // --simulacion-auto: prueba de extremo a extremo UI -> motor (siempre simulación)
        // ------------------------------------------------------------------

        static int RunAutoSimulation(string model, string macos, string outPath, int cancelAfter)
        {
            int code = 1;
            var owner = new Form { ShowInTaskbar = false, StartPosition = FormStartPosition.Manual, Location = new Point(-3000, -3000) };
            owner.Shown += (s, e) =>
            {
                var prog = new ProgressForm(owner, true) { Unattended = true };
                prog.Finished += (ok, log, last) =>
                {
                    File.WriteAllText(outPath, (ok ? "OK" : "FALLO") + "\r\nUltimo estado: " + last + "\r\n\r\n" + log, new UTF8Encoding(false));
                    code = ok ? 0 : 1;
                };
                prog.FormClosed += (s2, e2) => Application.ExitThread();
                prog.Show(owner);
                // Nunca "--real": esta opción solo simula.
                prog.Start(new List<string> { "crear", "--modelo", model, "--macos", macos });
                if (cancelAfter > 0)
                {
                    var t = new Timer { Interval = cancelAfter * 1000 };
                    t.Tick += (s3, e3) => { t.Stop(); prog.CancelNow(); };
                    t.Start();
                }
            };
            Application.Run(owner);
            return code;
        }

        static void Save(Form f, string path)
        {
            for (int k = 0; k < 20; k++) { Application.DoEvents(); System.Threading.Thread.Sleep(25); }
            using (var bmp = new Bitmap(f.Width, f.Height))
            {
                f.DrawToBitmap(bmp, new Rectangle(0, 0, f.Width, f.Height));
                bmp.Save(path, ImageFormat.Png);
            }
        }
    }
}
