// ErrorText.cs - Convierte un error del motor en un texto claro para el usuario.
//
// El motor manda {"tipo":"error","codigo":"SIN_RED","mensaje":"..."}.
//   - "mensaje" ya viene en el idioma de la interfaz y explica QUÉ pasó.
//   - Con "codigo" añadimos QUÉ HACER (textos Fix_* de los .resx).
//   - Con la fase en la que falló decimos si el pendrive quedó intacto o a medias.

using System.Collections.Generic;

namespace ResurgeBoot
{
    public static class ErrorText
    {
        // Código del motor -> clave del texto "qué hacer".
        static readonly Dictionary<string, string> Fixes = new Dictionary<string, string>
        {
            { "SIN_RED", "Fix_Network" },
            { "DESCARGA_FALLIDA", "Fix_Network" },
            { "DESCARGA_INCOMPLETA", "Fix_Network" },
            { "IMAGEN_CORRUPTA", "Fix_Corrupt" },
            { "PKG_CORRUPTO", "Fix_Corrupt" },
            { "PKG_NO_ENCONTRADO", "Fix_Release" },
            { "DISCO_CAMBIADO", "Fix_DriveChanged" },
            { "DISCO_NO_ENCONTRADO", "Fix_DriveChanged" },
            { "FALTA_DISCO", "Fix_DriveChanged" },
            { "DISCO_NO_PERMITIDO", "Fix_DriveNotAllowed" },
            { "PENDRIVE_PEQUENO", "Fix_DriveSmall" },
            { "SIN_ADMIN", "Fix_Admin" },
            { "DISKPART", "Fix_Diskpart" },
            { "SIN_VOLUMEN", "Fix_Diskpart" },
            { "FORMATO", "Fix_Diskpart" },
            { "PARTICION", "Fix_Diskpart" },
            { "SIN_LETRAS", "Fix_Letters" },
            { "POWERSHELL", "Fix_PowerShell" },
            { "MODELO_DESCONOCIDO", "Fix_Model" },
            { "MODELO_NO_SOPORTADO", "Fix_Model" },
            { "VERSION_DESCONOCIDA", "Fix_Model" },
            { "VERSION_NO_SOPORTADA", "Fix_Model" },
            { "FALTA_MACRECOVERY", "Fix_Install" },
            { "FALTA_OCLP", "Fix_Install" },
            { "FALTA_OCVALIDATE", "Fix_Install" },
            { "MOTOR_NO_ENCONTRADO", "Fix_Install" },
            { "EFI_INVALIDO", "Fix_Bug" },
            { "EFI_INCOMPLETO", "Fix_Bug" },
            { "OCLP_MACOS_ONLY", "Fix_Bug" },
            { "OCLP_DOBLE", "Fix_Bug" },
            { "INTERNO", "Fix_Bug" },
            { "COMANDO", "Fix_Bug" },
        };

        /// <summary>Fases en las que el pendrive ya se ha empezado a borrar o escribir.</summary>
        public static bool TouchesDrive(string phase)
        {
            return phase == "formatear" || phase == "copiar" || phase == "finalizar";
        }

        /// <summary>
        /// Texto completo para el usuario: qué pasó, qué hacer y en qué estado
        /// quedó el pendrive (solo en ejecuciones reales).
        /// </summary>
        public static string Describe(string code, string message, string phase, bool simulate)
        {
            var parts = new List<string>();
            parts.Add(string.IsNullOrEmpty(message) ? L.T("Prog_Failed") : message);
            string fix;
            if (code != null && Fixes.TryGetValue(code, out fix))
                parts.Add(L.F("Err_WhatToDo", L.T(fix)));
            if (!simulate)
                parts.Add(L.T(TouchesDrive(phase) ? "Drive_Incomplete" : "Drive_Untouched"));
            return string.Join("\n\n", parts);
        }
    }
}
