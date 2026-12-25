// Taskbar.cs - Progreso en el botón de la barra de tareas de Windows.
//
// Es la misma barrita verde que muestra el Explorador al copiar archivos:
// verde = en curso, rojo = error, amarillo = en pausa/cancelado.
// Usa la interfaz COM de Windows "ITaskbarList3" (Windows 7 y posteriores).
// Si algo falla (Windows sin barra de tareas, Explorer reiniciándose...),
// simplemente no se muestra: nunca debe romper ResurgeBoot.

using System;
using System.Runtime.InteropServices;
using System.Windows.Forms;

namespace ResurgeBoot
{
    public enum TaskbarState
    {
        None = 0,           // sin progreso
        Indeterminate = 0x1,
        Normal = 0x2,       // verde
        Error = 0x4,        // rojo
        Paused = 0x8,       // amarillo
    }

    public static class Taskbar
    {
        [ComImport]
        [Guid("ea1afb91-9e28-4b86-90e9-9e9f8a5eefaf")]
        [InterfaceType(ComInterfaceType.InterfaceIsIUnknown)]
        interface ITaskbarList3
        {
            // ITaskbarList
            void HrInit();
            void AddTab(IntPtr hwnd);
            void DeleteTab(IntPtr hwnd);
            void ActivateTab(IntPtr hwnd);
            void SetActiveAlt(IntPtr hwnd);
            // ITaskbarList2
            void MarkFullscreenWindow(IntPtr hwnd, [MarshalAs(UnmanagedType.Bool)] bool fullscreen);
            // ITaskbarList3 (solo usamos estas dos)
            void SetProgressValue(IntPtr hwnd, ulong completed, ulong total);
            void SetProgressState(IntPtr hwnd, TaskbarState state);
        }

        [ComImport]
        [Guid("56fdf344-fd6d-11d0-958a-006097c9a090")]
        [ClassInterface(ClassInterfaceType.None)]
        class TaskbarInstance { }

        static ITaskbarList3 _instance;
        static bool _failed;

        static ITaskbarList3 Instance
        {
            get
            {
                if (_instance == null && !_failed)
                {
                    try
                    {
                        _instance = (ITaskbarList3)new TaskbarInstance();
                        _instance.HrInit();
                    }
                    catch (Exception) { _failed = true; _instance = null; }
                }
                return _instance;
            }
        }

        /// <summary>True si Windows ofrece la interfaz de progreso en la barra de tareas.</summary>
        public static bool Available { get { return Instance != null; } }

        public static void SetState(Form form, TaskbarState state)
        {
            try { if (Instance != null && form.IsHandleCreated) Instance.SetProgressState(form.Handle, state); }
            catch (Exception) { }
        }

        public static void SetValue(Form form, int percent)
        {
            try
            {
                if (Instance != null && form.IsHandleCreated)
                    Instance.SetProgressValue(form.Handle, (ulong)Math.Max(0, Math.Min(100, percent)), 100);
            }
            catch (Exception) { }
        }

        // ------------------------------------------------------------------
        // Parpadeo del botón (llama la atención cuando termina en segundo plano)
        // ------------------------------------------------------------------

        [StructLayout(LayoutKind.Sequential)]
        struct FLASHWINFO
        {
            public uint cbSize;
            public IntPtr hwnd;
            public uint dwFlags;
            public uint uCount;
            public uint dwTimeout;
        }

        [DllImport("user32.dll")]
        static extern bool FlashWindowEx(ref FLASHWINFO info);

        const uint FLASHW_ALL = 3, FLASHW_TIMERNOFG = 12;

        /// <summary>Hace parpadear el botón hasta que el usuario abra la ventana.</summary>
        public static void Flash(Form form)
        {
            try
            {
                var info = new FLASHWINFO
                {
                    hwnd = form.Handle, dwFlags = FLASHW_ALL | FLASHW_TIMERNOFG, uCount = uint.MaxValue,
                };
                info.cbSize = (uint)Marshal.SizeOf(info);
                FlashWindowEx(ref info);
            }
            catch (Exception) { }
        }
    }
}
