// Notifier.cs - Notificación de Windows al terminar o fallar.
//
// Usa NotifyIcon.ShowBalloonTip de WinForms: en Windows 10 y 11 aparece como
// una notificación normal (esquina inferior derecha y centro de actividades).
// El icono junto al reloj solo existe mientras dura el aviso; el icono
// permanente en la bandeja queda como mejora posterior, según el plan.

using System;
using System.Drawing;
using System.Windows.Forms;

namespace ResurgeBoot
{
    public sealed class Notifier : IDisposable
    {
        NotifyIcon _icon;

        /// <summary>Se lanza si el usuario hace clic en la notificación.</summary>
        public event Action Clicked;

        public void Show(string title, string text, bool error)
        {
            Dispose();
            _icon = new NotifyIcon
            {
                Icon = AppIcon(),
                Text = "ResurgeBoot",
                Visible = true,
            };
            _icon.BalloonTipClicked += (s, e) => { if (Clicked != null) Clicked(); Dispose(); };
            _icon.Click += (s, e) => { if (Clicked != null) Clicked(); Dispose(); };
            // Al cerrarse el aviso, quitamos el icono (no hay icono de bandeja permanente).
            _icon.BalloonTipClosed += (s, e) => Dispose();
            _icon.ShowBalloonTip(15000, title, text, error ? ToolTipIcon.Error : ToolTipIcon.Info);
        }

        static Icon AppIcon()
        {
            try { return Icon.ExtractAssociatedIcon(Application.ExecutablePath); }
            catch (Exception) { return SystemIcons.Application; }
        }

        public void Dispose()
        {
            if (_icon == null) return;
            _icon.Visible = false;
            _icon.Dispose();
            _icon = null;
        }
    }
}
