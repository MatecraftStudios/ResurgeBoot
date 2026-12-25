// Localizer.cs - Textos de la interfaz en español e inglés.
//
// Los textos están en ui\resources\Strings.es.resx y Strings.en.resx (formato
// estándar de .NET, editable con Visual Studio o cualquier editor de texto).
// Al compilar, build.ps1 los convierte en recursos incrustados DENTRO de
// ResurgeBoot.exe, para que el programa siga siendo un solo archivo.
//
// Idioma: la primera vez se usa el de Windows (español si Windows está en
// español, inglés en cualquier otro caso). Si el usuario lo cambia con el
// selector, se recuerda en %LOCALAPPDATA%\ResurgeBoot\idioma.txt.

using System;
using System.Collections.Generic;
using System.Globalization;
using System.IO;
using System.Reflection;
using System.Resources;

namespace ResurgeBoot
{
    public static class L
    {
        static readonly Dictionary<string, ResourceSet> Sets = new Dictionary<string, ResourceSet>();
        static string _lang = "en";

        /// <summary>Se dispara al cambiar de idioma: las ventanas abiertas repintan sus textos.</summary>
        public static event Action LanguageChanged;

        public static string Language { get { return _lang; } }
        public static bool IsSpanish { get { return _lang == "es"; } }

        static string SettingsFile
        {
            get
            {
                return Path.Combine(Environment.GetFolderPath(Environment.SpecialFolder.LocalApplicationData),
                                    "ResurgeBoot", "idioma.txt");
            }
        }

        /// <summary>Elige el idioma inicial: el guardado, o si no, el de Windows.</summary>
        public static void Init()
        {
            string saved = null;
            try { if (File.Exists(SettingsFile)) saved = File.ReadAllText(SettingsFile).Trim(); }
            catch (Exception) { }
            if (saved == "es" || saved == "en")
                _lang = saved;
            else
                _lang = CultureInfo.CurrentUICulture.TwoLetterISOLanguageName == "es" ? "es" : "en";
        }

        /// <summary>Cambia el idioma (desde el selector) y lo recuerda.</summary>
        public static void SetLanguage(string lang)
        {
            if (lang != "es" && lang != "en" || lang == _lang) return;
            _lang = lang;
            try
            {
                Directory.CreateDirectory(Path.GetDirectoryName(SettingsFile));
                File.WriteAllText(SettingsFile, lang);
            }
            catch (Exception) { }
            if (LanguageChanged != null) LanguageChanged();
        }

        /// <summary>Cambia el idioma sin guardarlo (opción --idioma y pruebas).</summary>
        public static void SetLanguageForTest(string lang)
        {
            _lang = lang == "es" ? "es" : "en";
        }

        static ResourceSet SetFor(string lang)
        {
            ResourceSet set;
            if (Sets.TryGetValue(lang, out set)) return set;
            Stream s = Assembly.GetExecutingAssembly().GetManifestResourceStream("ResurgeBoot.Strings." + lang + ".resources");
            set = s == null ? null : new ResourceSet(s);
            Sets[lang] = set;
            return set;
        }

        /// <summary>Texto traducido. Si falta en un idioma se usa el inglés, y si no, la propia clave.</summary>
        public static string T(string key)
        {
            foreach (string lang in new[] { _lang, "en" })
            {
                ResourceSet set = SetFor(lang);
                string v = set == null ? null : set.GetString(key);
                if (v != null) return v;
            }
            return key;
        }

        /// <summary>Texto traducido con huecos {0}, {1}...</summary>
        public static string F(string key, params object[] args)
        {
            return string.Format(T(key), args);
        }
    }
}
