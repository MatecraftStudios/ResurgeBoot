// ModelDatabase.cs - Modelos de Mac y búsqueda.
//
// Los datos NO están escritos aquí: vienen del motor (orden "modelos"), que
// lee engine/data/models.json. Así los desplegables, la búsqueda y las
// comprobaciones del motor usan exactamente la misma base de datos.
//
// La búsqueda copia las reglas de engine/resurgeboot/models.py y se comprueba con
// los mismos casos (engine/tests/search_cases.json, ver Program.RunSelfTest).

using System;
using System.Collections;
using System.Collections.Generic;
using System.Globalization;
using System.Linq;
using System.Text;
using System.Text.RegularExpressions;

namespace ResurgeBoot
{
    /// <summary>Una versión de macOS para un modelo concreto.</summary>
    public sealed class ModelVersion
    {
        public string Key;            // "sequoia"
        public string Oclp;           // "2.5.1"
        public bool Beta;
        public bool Native;           // Apple ya la soporta en ese Mac
        public string Ethernet;       // "si" | "no" | "verificar"
        public string EthernetReason; // explicación (en español, viene de la base de datos)
        // Cuánto se ha probado en Macs reales (engine/data/verificado.json):
        // "probada" | "parcial" | "fallida" | "sin_probar". Nunca se oculta ninguna versión.
        public string Verification = "sin_probar";
        public List<VerificationTest> Tests = new List<VerificationTest>();
    }

    /// <summary>Una prueba en un Mac real.</summary>
    public sealed class VerificationTest
    {
        public string Level, Date, ResultEs, ResultEn;
        public string Result { get { return L.IsSpanish ? ResultEs : ResultEn; } }
    }

    /// <summary>Datos generales de una versión de macOS (de la orden "versiones").</summary>
    public sealed class MacOSInfo
    {
        public string Key;     // "sequoia"
        public string Name;    // "macOS Sequoia"
        public string Number;  // "15"
    }

    public sealed class MacModel
    {
        public string Id;
        public string NameEs, NameEn;
        public List<string> NamesEs = new List<string>(), NamesEn = new List<string>();
        public List<int> Years = new List<int>();
        public List<string> Inches = new List<string>();
        public string Category;        // macbook | imac | mini | otros
        public string NativeUpTo;      // "Big Sur" o null
        public string Latest;          // clave de la última macOS posible
        public string Recommended;     // clave de la recomendada
        public string NeedsEthernet;   // para la recomendada
        public bool HasEthernetPort;
        public string WifiChip;
        public List<ModelVersion> Versions = new List<ModelVersion>();
        public List<string> Notes = new List<string>();

        /// <summary>Nombre en el idioma actual.</summary>
        public string Name { get { return L.IsSpanish ? NameEs : NameEn; } }

        /// <summary>"iMac (21,5 pulgadas, mediados de 2014) · iMac14,4"</summary>
        public string Display { get { return Name + " \u00B7 " + Id; } }

        public ModelVersion Version(string key)
        {
            return Versions.FirstOrDefault(v => v.Key == key);
        }

        public override string ToString() { return Display; }
    }

    public sealed class ModelDatabase
    {
        public readonly List<MacModel> Models = new List<MacModel>();
        public readonly List<MacOSInfo> MacOSVersions = new List<MacOSInfo>();

        public static readonly string[] Categories = { "macbook", "imac", "mini", "otros" };

        // ------------------------------------------------------------------
        // Carga desde los mensajes del motor
        // ------------------------------------------------------------------

        public static ModelDatabase FromEngine(EngineMessage modelos, EngineMessage versiones)
        {
            var db = new ModelDatabase();
            foreach (Dictionary<string, object> v in (ArrayList)versiones.Get("versiones"))
                db.MacOSVersions.Add(new MacOSInfo { Key = S(v, "clave"), Name = S(v, "nombre"), Number = S(v, "numero") });

            foreach (Dictionary<string, object> m in (ArrayList)modelos.Get("modelos"))
                db.Models.Add(ParseModel(m));
            return db;
        }

        static MacModel ParseModel(Dictionary<string, object> m)
        {
            var nombre = (Dictionary<string, object>)m["nombre"];
            var nombres = (Dictionary<string, object>)m["nombres"];
            var model = new MacModel
            {
                Id = S(m, "id"),
                NameEs = S(nombre, "es"),
                NameEn = S(nombre, "en"),
                Category = S(m, "categoria"),
                NativeUpTo = m["nativo_hasta"] == null ? null : S(m, "nativo_hasta"),
                Latest = S(m, "ultima_macos"),
                Recommended = S(m, "recomendada"),
                NeedsEthernet = S(m, "necesita_ethernet"),
                HasEthernetPort = (bool)m["puerto_ethernet"],
                WifiChip = m["wifi_chip"] == null ? null : S(m, "wifi_chip"),
            };
            foreach (object o in (ArrayList)nombres["es"]) model.NamesEs.Add((string)o);
            foreach (object o in (ArrayList)nombres["en"]) model.NamesEn.Add((string)o);
            foreach (object o in (ArrayList)m["anios"]) model.Years.Add(Convert.ToInt32(o));
            foreach (object o in (ArrayList)m["pulgadas"]) model.Inches.Add((string)o);
            foreach (object o in (ArrayList)m["notas"]) model.Notes.Add((string)o);
            foreach (Dictionary<string, object> v in (ArrayList)m["versiones"])
            {
                var version = new ModelVersion
                {
                    Key = S(v, "clave"),
                    Oclp = S(v, "oclp"),
                    Beta = (bool)v["beta"],
                    Native = (bool)v["nativo"],
                    Ethernet = S(v, "necesita_ethernet"),
                    EthernetReason = S(v, "motivo_ethernet"),
                };
                if (S(v, "verificacion").Length > 0) version.Verification = S(v, "verificacion");
                object tests;
                if (v.TryGetValue("pruebas", out tests) && tests is ArrayList)
                {
                    foreach (Dictionary<string, object> p in (ArrayList)tests)
                    {
                        var res = (Dictionary<string, object>)p["resultado"];
                        version.Tests.Add(new VerificationTest
                        {
                            Level = S(p, "nivel"), Date = S(p, "fecha"), ResultEs = S(res, "es"), ResultEn = S(res, "en"),
                        });
                    }
                }
                model.Versions.Add(version);
            }
            return model;
        }

        static string S(Dictionary<string, object> d, string k)
        {
            object v;
            return d.TryGetValue(k, out v) && v != null ? Convert.ToString(v, CultureInfo.InvariantCulture) : "";
        }

        public MacModel Get(string id)
        {
            return Models.FirstOrDefault(m => string.Equals(m.Id, id, StringComparison.OrdinalIgnoreCase));
        }

        public MacOSInfo MacOS(string key)
        {
            return MacOSVersions.FirstOrDefault(v => v.Key == key);
        }

        /// <summary>Modelos de una categoría, del más nuevo al más viejo (para los desplegables).</summary>
        public List<MacModel> ByCategory(string category)
        {
            return StableSort(Models.Where(m => m.Category == category));
        }

        // ------------------------------------------------------------------
        // Búsqueda (mismas reglas que engine/resurgeboot/models.py)
        // ------------------------------------------------------------------

        static readonly HashSet<string> StopWords = new HashSet<string>
        {
            "pulgadas", "pulgada", "inch", "inches", "de", "del", "con", "y", "and", "the", "el", "la"
        };

        /// <summary>Minúsculas, sin tildes, coma decimal -> punto, signos -> espacios.</summary>
        public static string Normalize(string text)
        {
            string t = (text ?? "").Normalize(NormalizationForm.FormKD);
            var sb = new StringBuilder();
            foreach (char c in t)
                if (CharUnicodeInfo.GetUnicodeCategory(c) != UnicodeCategory.NonSpacingMark) sb.Append(c);
            t = sb.ToString().ToLowerInvariant();
            t = Regex.Replace(t, @"(\d),(\d)", "$1.$2");
            t = Regex.Replace(t, @"[^a-z0-9.]+", " ");
            t = Regex.Replace(t, @"(?<!\d)\.|\.(?!\d)", " ");
            return t.Trim();
        }

        public static List<string> Tokens(string text)
        {
            return Normalize(text).Split(new[] { ' ' }, StringSplitOptions.RemoveEmptyEntries)
                                  .Where(w => !StopWords.Contains(w)).ToList();
        }

        /// <summary>
        /// Cada "variante" = palabras de UN nombre comercial + las del identificador.
        /// Todas las palabras buscadas deben coincidir dentro de una misma variante.
        /// </summary>
        static List<HashSet<string>> Variants(MacModel m)
        {
            var baseSet = new HashSet<string>(Tokens(m.Id));
            var result = new List<HashSet<string>>();
            foreach (string n in m.NamesEs.Concat(m.NamesEn))
            {
                var v = new HashSet<string>(baseSet);
                v.UnionWith(Tokens(n));
                result.Add(v);
            }
            if (result.Count == 0) result.Add(baseSet);
            return result;
        }

        static bool TokenMatches(string tok, string ident, HashSet<string> words)
        {
            if (ident.Contains(tok)) return true;
            return words.Any(w => w.StartsWith(tok, StringComparison.Ordinal));
        }

        public List<MacModel> Search(string query)
        {
            var toks = Tokens(query);
            var result = new List<MacModel>();
            if (toks.Count == 0) return result;
            string qIdent = Normalize(query).Replace(" ", "");
            var exact = new List<MacModel>();
            var prefix = new List<MacModel>();
            var rest = new List<MacModel>();
            foreach (var m in Models)
            {
                string ident = Normalize(m.Id);
                bool ok = Variants(m).Any(v => toks.All(t => TokenMatches(t, ident, v)));
                if (!ok) continue;
                if (ident == qIdent) exact.Add(m);
                else if (ident.StartsWith(qIdent, StringComparison.Ordinal)) prefix.Add(m);
                else rest.Add(m);
            }
            result.AddRange(exact);
            result.AddRange(StableSort(prefix));
            result.AddRange(StableSort(rest));
            return result;
        }

        /// <summary>Ordena sin cambiar el orden de los empates (igual que sorted() de Python).</summary>
        static List<MacModel> StableSort(IEnumerable<MacModel> items)
        {
            return items.OrderBy(m => m, Comparer<MacModel>.Create(CompareNewestFirst)).ToList();
        }

        /// <summary>Año más reciente primero; a igualdad, números del identificador de mayor a menor.</summary>
        static int CompareNewestFirst(MacModel a, MacModel b)
        {
            int ya = a.Years.Count > 0 ? a.Years.Max() : 0;
            int yb = b.Years.Count > 0 ? b.Years.Max() : 0;
            if (ya != yb) return yb.CompareTo(ya);
            var na = Regex.Matches(a.Id, @"\d+").Cast<Match>().Select(x => int.Parse(x.Value)).ToList();
            var nb = Regex.Matches(b.Id, @"\d+").Cast<Match>().Select(x => int.Parse(x.Value)).ToList();
            for (int i = 0; i < Math.Min(na.Count, nb.Count); i++)
                if (na[i] != nb[i]) return nb[i].CompareTo(na[i]);
            return na.Count.CompareTo(nb.Count);   // como Python: la lista más corta va antes
        }
    }
}
