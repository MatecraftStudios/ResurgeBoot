// EngineClient.cs - Cómo la interfaz habla con el motor (el programa en Python).
//
// La interfaz no hace el trabajo pesado: lanza el motor como un proceso hijo,
// le pasa la orden por la línea de comandos y lee lo que escribe. El motor
// escribe UNA línea JSON por mensaje (formato "JSON Lines"), por ejemplo:
//     {"tipo":"progreso","porcentaje":45,"paso":"Descargando..."}
// Cancelar = terminar el proceso del motor.
//
// Nota: este código usa C# 5 (el compilador que trae .NET Framework 4.8),
// por eso no aparecen cosas modernas como $"texto {variable}".

using System;
using System.Collections.Generic;
using System.ComponentModel;
using System.Diagnostics;
using System.IO;
using System.Text;
using System.Threading.Tasks;
using System.Web.Script.Serialization;

namespace ResurgeBoot
{
    /// <summary>Un mensaje del motor: su "tipo" y el resto de campos.</summary>
    public sealed class EngineMessage
    {
        public string Tipo;
        public Dictionary<string, object> Data;

        public string Str(string key)
        {
            object v;
            return Data.TryGetValue(key, out v) && v != null ? Convert.ToString(v) : "";
        }

        public int Int(string key)
        {
            object v;
            return Data.TryGetValue(key, out v) && v != null ? Convert.ToInt32(v) : 0;
        }

        public bool Bool(string key)
        {
            object v;
            return Data.TryGetValue(key, out v) && v is bool && (bool)v;
        }

        public object Get(string key)
        {
            object v;
            return Data.TryGetValue(key, out v) ? v : null;
        }

        /// <summary>Convierte una línea JSON en un mensaje (o null si no es válida).</summary>
        public static EngineMessage Parse(string line)
        {
            if (string.IsNullOrWhiteSpace(line)) return null;
            try
            {
                var json = new JavaScriptSerializer { MaxJsonLength = int.MaxValue };
                var data = json.Deserialize<Dictionary<string, object>>(line);
                object tipo;
                data.TryGetValue("tipo", out tipo);
                return new EngineMessage { Tipo = Convert.ToString(tipo), Data = data };
            }
            catch (Exception)
            {
                // Una línea que no es JSON: la tratamos como texto de registro.
                var d = new Dictionary<string, object>();
                d["mensaje"] = line;
                return new EngineMessage { Tipo = "log", Data = d };
            }
        }
    }

    /// <summary>Encuentra el motor y prepara el proceso para lanzarlo.</summary>
    public static class EngineLocator
    {
        /// <summary>Argumentos extra que se añaden a todas las órdenes (p. ej. para pruebas).</summary>
        public static readonly List<string> ExtraArgs = new List<string>();

        /// <summary>
        /// Orden de búsqueda:
        ///  1. Variable de entorno RESURGEBOOT_ENGINE (ruta a un .exe o a resurgeboot_engine.py).
        ///  2. engine\resurgeboot_engine.exe junto a ResurgeBoot.exe (versión distribuida).
        ///  3. engine\resurgeboot_engine.py en una carpeta superior (modo desarrollo; usa python.exe).
        /// </summary>
        public static string Describe(out string fileName, out string prefixArgs)
        {
            prefixArgs = "";
            string env = Environment.GetEnvironmentVariable("RESURGEBOOT_ENGINE");
            if (!string.IsNullOrEmpty(env) && File.Exists(env))
                return Resolve(env, out fileName, out prefixArgs);

            string baseDir = AppDomain.CurrentDomain.BaseDirectory;
            string exe = Path.Combine(baseDir, "engine", "resurgeboot_engine.exe");
            if (File.Exists(exe))
                return Resolve(exe, out fileName, out prefixArgs);

            var dir = new DirectoryInfo(baseDir);
            while (dir != null)
            {
                string py = Path.Combine(dir.FullName, "engine", "resurgeboot_engine.py");
                if (File.Exists(py))
                    return Resolve(py, out fileName, out prefixArgs);
                dir = dir.Parent;
            }
            fileName = null;
            return null;
        }

        static string Resolve(string path, out string fileName, out string prefixArgs)
        {
            if (path.EndsWith(".py", StringComparison.OrdinalIgnoreCase))
            {
                fileName = "python.exe";
                prefixArgs = Quote(path) + " ";
            }
            else
            {
                fileName = path;
                prefixArgs = "";
            }
            return path;
        }

        public static ProcessStartInfo CreateStartInfo(IEnumerable<string> args)
        {
            string fileName, prefix;
            string where = Describe(out fileName, out prefix);
            if (where == null)
                throw new FileNotFoundException(L.T("Err_EngineMissing"));

            var sb = new StringBuilder(prefix);
            // El idioma va ANTES del comando: así los pasos y errores del motor
            // salen en el mismo idioma que la interfaz.
            sb.Append("--idioma ").Append(L.Language).Append(' ');
            foreach (string a in args) sb.Append(Quote(a)).Append(' ');
            foreach (string a in ExtraArgs) sb.Append(Quote(a)).Append(' ');

            var psi = new ProcessStartInfo(fileName, sb.ToString().TrimEnd())
            {
                UseShellExecute = false,
                CreateNoWindow = true,          // sin ventana negra de consola
                RedirectStandardOutput = true,  // aquí llegan los mensajes JSON
                RedirectStandardError = true,
                RedirectStandardInput = true,
                StandardOutputEncoding = new UTF8Encoding(false),
                StandardErrorEncoding = new UTF8Encoding(false),
                WorkingDirectory = Path.GetDirectoryName(where),
            };
            psi.EnvironmentVariables["PYTHONIOENCODING"] = "utf-8";
            psi.EnvironmentVariables["PYTHONUTF8"] = "1";
            return psi;
        }

        /// <summary>Pone comillas a un argumento según las reglas de Windows.</summary>
        public static string Quote(string arg)
        {
            if (arg.Length > 0 && arg.IndexOfAny(new[] { ' ', '\t', '"' }) < 0) return arg;
            var sb = new StringBuilder("\"");
            int backslashes = 0;
            foreach (char c in arg)
            {
                if (c == '\\') { backslashes++; continue; }
                if (c == '"') sb.Append('\\', backslashes * 2 + 1);
                else sb.Append('\\', backslashes);
                backslashes = 0;
                sb.Append(c);
            }
            sb.Append('\\', backslashes * 2).Append('"');
            return sb.ToString();
        }
    }

    /// <summary>Órdenes cortas (consultas): se espera a que terminen y se devuelven todos los mensajes.</summary>
    public static class EngineClient
    {
        public static Task<List<EngineMessage>> QueryAsync(params string[] args)
        {
            return Task.Run(() =>
            {
                var result = new List<EngineMessage>();
                using (var p = Process.Start(EngineLocator.CreateStartInfo(args)))
                {
                    p.StandardInput.Close();
                    // stderr se lee en paralelo para que el proceso nunca se bloquee.
                    var errTask = p.StandardError.ReadToEndAsync();
                    string line;
                    while ((line = p.StandardOutput.ReadLine()) != null)
                    {
                        var m = EngineMessage.Parse(line);
                        if (m != null) result.Add(m);
                    }
                    p.WaitForExit();
                    errTask.Wait();
                }
                return result;
            });
        }

        /// <summary>Busca el primer mensaje "resultado"; si hubo "error", lanza una excepción con su texto.</summary>
        public static EngineMessage ResultOf(List<EngineMessage> messages)
        {
            foreach (var m in messages)
                if (m.Tipo == "error") throw new EngineException(m.Str("codigo"), m.Str("mensaje"));
            foreach (var m in messages)
                if (m.Tipo == "resultado") return m;
            throw new EngineException("SIN_RESULTADO", L.T("Err_EngineNoResult"));
        }
    }

    public sealed class EngineException : Exception
    {
        public readonly string Code;
        public EngineException(string code, string message) : base(message) { Code = code; }
    }

    /// <summary>
    /// Trabajo largo (crear el pendrive). Los mensajes llegan mientras el motor
    /// trabaja y se entregan en el hilo de la ventana (para poder tocar controles).
    /// </summary>
    public sealed class EngineJob : IDisposable
    {
        public event Action<EngineMessage> MessageReceived;
        public event Action<int> Exited;   // código de salida del motor

        readonly ISynchronizeInvoke _ui;
        Process _process;
        bool _cancelled;

        public EngineJob(ISynchronizeInvoke ui) { _ui = ui; }

        public bool Cancelled { get { return _cancelled; } }
        public bool Running { get { return _process != null && !_process.HasExited; } }

        public void Start(IEnumerable<string> args)
        {
            _process = new Process { StartInfo = EngineLocator.CreateStartInfo(args), EnableRaisingEvents = true };
            _process.OutputDataReceived += (s, e) =>
            {
                if (e.Data == null) return;
                var m = EngineMessage.Parse(e.Data);
                if (m != null) Post(() => { if (MessageReceived != null) MessageReceived(m); });
            };
            _process.ErrorDataReceived += (s, e) =>
            {
                if (string.IsNullOrEmpty(e.Data)) return;
                var d = new Dictionary<string, object>();
                d["mensaje"] = "[stderr] " + e.Data;
                var m = new EngineMessage { Tipo = "log", Data = d };
                Post(() => { if (MessageReceived != null) MessageReceived(m); });
            };
            _process.Exited += (s, e) =>
            {
                // Esperamos a que se vacíe la salida antes de avisar del final.
                _process.WaitForExit();
                int code = _process.ExitCode;
                Post(() => { if (Exited != null) Exited(code); });
            };
            _process.Start();
            _process.StandardInput.Close();
            _process.BeginOutputReadLine();
            _process.BeginErrorReadLine();
        }

        /// <summary>
        /// Cancelar = terminar el motor y todo lo que haya lanzado (PowerShell,
        /// diskpart...). Se usa "taskkill /T" porque Process.Kill de .NET
        /// Framework solo termina el proceso principal.
        /// </summary>
        public void Cancel()
        {
            if (!Running) return;
            _cancelled = true;
            try
            {
                var kill = new ProcessStartInfo(
                    Path.Combine(Environment.SystemDirectory, "taskkill.exe"),
                    "/PID " + _process.Id + " /T /F")
                { UseShellExecute = false, CreateNoWindow = true };
                using (var k = Process.Start(kill)) k.WaitForExit(10000);
            }
            catch (Exception) { }
            try { if (!_process.HasExited) _process.Kill(); } catch (Exception) { }
        }

        void Post(Action a)
        {
            try { _ui.BeginInvoke(a, null); } catch (Exception) { /* la ventana ya se cerró */ }
        }

        public void Dispose()
        {
            if (_process != null) _process.Dispose();
        }
    }
}
