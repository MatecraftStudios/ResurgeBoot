// ProgressForm.cs - Ventana de progreso.
//
//   - Barra de progreso nativa de Windows (verde), porcentaje y paso actual.
//   - El mismo progreso aparece en el botón de ResurgeBoot en la barra de tareas
//     (verde en curso, rojo si falla, amarillo si se cancela).
//   - "Detalles": registro completo de lo que hace el motor.
//   - CORRER EN SEGUNDO PLANO: minimiza ResurgeBoot. Al terminar o fallar sale una
//     notificación de Windows y el botón de la barra de tareas parpadea.
//   - CANCELAR: termina el proceso del motor. La pregunta cambia según la fase:
//     antes de tocar el pendrive es inofensivo; mientras se borra o escribe,
//     se avisa de que quedará inservible.

using System;
using System.Collections.Generic;
using System.Drawing;
using System.Runtime.InteropServices;
using System.Windows.Forms;

namespace ResurgeBoot
{
    public sealed class ProgressForm : Form
    {
        const int BaseWidth = 500, BaseHeight = 170, DetailsWidth = 660, DetailsHeight = 450;

        readonly Form _owner;
        readonly bool _simulate;
        readonly Notifier _notifier = new Notifier();
        EngineJob _job;
        bool _finished;
        bool _ok;
        string _errorCode;
        string _errorMessage;
        string _phase = "";       // fase actual que manda el motor (comprobar, efi, copiar...)
        int _percent;
        bool _asking;             // hay una pregunta de cancelar abierta

        readonly Label _lblStep = new Label();
        readonly ProgressBar _bar = new ProgressBar();
        readonly Label _lblPercent = new Label();
        readonly Label _lblResult = new Label();
        readonly CheckBox _chkDetails = new CheckBox();
        readonly TextBox _txtLog = new TextBox();
        readonly Button _btnBackground = new Button();
        readonly Button _btnCancel = new Button();

        /// <summary>Modo de prueba: sin cuadros de diálogo y cerrar al terminar.</summary>
        public bool Unattended;

        /// <summary>Sin cuadros de diálogo ni notificaciones (capturas de pantalla).</summary>
        public bool Silent;

        /// <summary>Se lanza al terminar (ok, registro completo, último estado mostrado).</summary>
        public event Action<bool, string, string> Finished;

        public ProgressForm(Form owner, bool simulate)
        {
            _owner = owner;
            _simulate = simulate;
            Font = SystemFonts.MessageBoxFont;
            AutoScaleMode = AutoScaleMode.Font;
            FormBorderStyle = FormBorderStyle.FixedDialog;
            MaximizeBox = false;
            MinimizeBox = false;
            ShowInTaskbar = false;   // el botón de la barra de tareas es el de la ventana principal
            StartPosition = FormStartPosition.CenterParent;
            ClientSize = new Size(BaseWidth, BaseHeight);

            BuildLayout();
            Text = L.T(simulate ? "Prog_TitleSim" : "Prog_Title");
            _lblStep.Text = L.T("Prog_Starting");
            _chkDetails.Text = L.T("Prog_Details");
            _btnBackground.Text = L.T("Prog_Background");
            _btnCancel.Text = L.T("Prog_Cancel");

            _chkDetails.CheckedChanged += (s, e) => FitSize();
            _btnBackground.Click += (s, e) => _owner.WindowState = FormWindowState.Minimized;
            _btnCancel.Click += (s, e) => { if (_finished) Close(); else AskCancel(); };
            _notifier.Clicked += BringToFront;
        }

        TableLayoutPanel _root;
        FlowLayoutPanel _buttons;

        void BuildLayout()
        {
            var root = _root = new TableLayoutPanel { Dock = DockStyle.Fill, ColumnCount = 2, Padding = new Padding(12) };
            root.ColumnStyles.Add(new ColumnStyle(SizeType.Percent, 100));
            root.ColumnStyles.Add(new ColumnStyle(SizeType.AutoSize));
            for (int i = 0; i < 4; i++) root.RowStyles.Add(new RowStyle(SizeType.AutoSize));
            root.RowStyles.Add(new RowStyle(SizeType.Percent, 100));
            Controls.Add(root);

            _lblStep.AutoEllipsis = true;
            _lblStep.Dock = DockStyle.Fill;
            _lblStep.Height = 22;
            root.Controls.Add(_lblStep, 0, 0);
            root.SetColumnSpan(_lblStep, 2);

            _bar.Dock = DockStyle.Fill;
            _bar.Height = 24;
            _bar.Style = ProgressBarStyle.Continuous;
            _bar.Minimum = 0;
            _bar.Maximum = 100;
            root.Controls.Add(_bar, 0, 1);
            _lblPercent.AutoSize = true;
            _lblPercent.Anchor = AnchorStyles.Left;
            _lblPercent.Font = new Font(Font, FontStyle.Bold);
            _lblPercent.Text = "0 %";
            _lblPercent.MinimumSize = new Size(48, 0);
            _lblPercent.TextAlign = ContentAlignment.MiddleRight;
            root.Controls.Add(_lblPercent, 1, 1);

            // Resultado final (qué pasó y qué hacer). Oculto hasta terminar.
            _lblResult.AutoSize = true;
            _lblResult.MaximumSize = new Size(BaseWidth - 30, 0);
            _lblResult.Margin = new Padding(3, 10, 3, 0);
            _lblResult.Visible = false;
            root.Controls.Add(_lblResult, 0, 2);
            root.SetColumnSpan(_lblResult, 2);

            _chkDetails.AutoSize = true;
            _chkDetails.Margin = new Padding(3, 8, 3, 3);
            root.Controls.Add(_chkDetails, 0, 3);

            _txtLog.Multiline = true;
            _txtLog.ReadOnly = true;
            _txtLog.ScrollBars = ScrollBars.Vertical;
            _txtLog.Dock = DockStyle.Fill;
            _txtLog.Font = new Font(FontFamily.GenericMonospace, Font.Size - 0.5f);
            _txtLog.Visible = false;
            root.Controls.Add(_txtLog, 0, 4);
            root.SetColumnSpan(_txtLog, 2);

            var buttons = _buttons = new FlowLayoutPanel
            {
                FlowDirection = FlowDirection.RightToLeft, Dock = DockStyle.Bottom, AutoSize = true,
                Padding = new Padding(8, 0, 8, 10),
            };
            _btnCancel.Size = new Size(110, 30);
            _btnBackground.AutoSize = true;
            _btnBackground.MinimumSize = new Size(190, 30);
            buttons.Controls.Add(_btnCancel);
            buttons.Controls.Add(_btnBackground);
            Controls.Add(buttons);
        }

        /// <summary>Tamaño de la ventana según lo que se muestra (detalles y resultado).</summary>
        void FitSize()
        {
            bool details = _chkDetails.Checked;
            _txtLog.Visible = details;
            int width = details ? DetailsWidth : BaseWidth;
            _lblResult.MaximumSize = new Size(width - 30, 0);
            // Alto real del texto partido en líneas (PreferredSize no siempre tiene en
            // cuenta el ancho máximo y daba una sola línea: el texto quedaba cortado).
            int extra = 0;
            if (_lblResult.Visible)
            {
                var size = TextRenderer.MeasureText(_lblResult.Text + " ", _lblResult.Font,
                    new Size(width - 30 - _lblResult.Padding.Horizontal, int.MaxValue),
                    TextFormatFlags.WordBreak | TextFormatFlags.TextBoxControl);
                extra = size.Height + _lblResult.Margin.Vertical + 6;
            }
            int height = (details ? DetailsHeight : BaseHeight) + extra;
            if (!details && _root != null)
            {
                // Segunda comprobación: lo que de verdad ocupa el contenido (texto,
                // casilla "Detalles") más los botones. Nunca menos: así no se corta nada.
                _root.PerformLayout();
                int needed = _root.GetPreferredSize(new Size(width, 0)).Height + _buttons.GetPreferredSize(new Size(width, 0)).Height;
                height = Math.Max(height, needed);
            }
            ClientSize = new Size(width, height);
        }

        /// <summary>Lanza el motor con la orden indicada.</summary>
        public void Start(List<string> args)
        {
            _job = new EngineJob(this);
            _job.MessageReceived += OnMessage;
            _job.Exited += OnExited;
            Taskbar.SetState(_owner, TaskbarState.Normal);
            Taskbar.SetValue(_owner, 0);
            try
            {
                _job.Start(args);
                AppendLog("> resurgeboot_engine " + string.Join(" ", args));
            }
            catch (Exception ex)
            {
                _errorCode = "MOTOR_NO_ENCONTRADO";
                _errorMessage = ex.Message;
                Finish(false);
            }
        }

        /// <summary>Muestra el progreso con datos de ejemplo (solo para capturas de pantalla).</summary>
        public void ShowSample(int percent, string step)
        {
            SetProgress(percent, step);
        }

        /// <summary>Muestra un resultado de ejemplo (solo para capturas de pantalla).</summary>
        public void ShowSampleResult(int percent, string phase, string code, string message)
        {
            _phase = phase;
            SetProgress(percent, null);
            _errorCode = code;
            _errorMessage = message;
            Silent = true;
            Finish(false);
        }

        void OnMessage(EngineMessage m)
        {
            switch (m.Tipo)
            {
                case "progreso":
                    string fase = m.Str("fase");
                    if (!string.IsNullOrEmpty(fase)) _phase = fase;
                    UpdateShutdownBlock();
                    SetProgress(m.Int("porcentaje"), m.Str("paso"));
                    break;
                case "aviso":
                case "aviso_ethernet":
                    AppendLog("\u26A0 " + m.Str("mensaje"));
                    break;
                case "error":
                    _errorCode = m.Str("codigo");
                    _errorMessage = m.Str("mensaje");
                    AppendLog("ERROR [" + _errorCode + "] " + _errorMessage);
                    break;
                case "fin":
                    _ok = m.Bool("ok");
                    break;
                case "resultado":
                    break;
                default:
                    AppendLog(m.Str("mensaje"));
                    break;
            }
        }

        void OnExited(int code)
        {
            AppendLog("< exit " + code);
            bool ok = _ok && code == 0 && !_job.Cancelled;
            if (!ok && !_job.Cancelled && _errorMessage == null)
            {
                // El motor se cerró sin explicar por qué (no debería pasar).
                _errorCode = "INTERNO";
                _errorMessage = L.T("Err_EngineNoResult");
            }
            Finish(ok);
        }

        void SetProgress(int percent, string step)
        {
            _percent = Math.Max(0, Math.Min(100, percent));
            _bar.Value = _percent;
            _lblPercent.Text = _percent + " %";
            if (!string.IsNullOrEmpty(step)) _lblStep.Text = step;
            if (!_finished) Taskbar.SetValue(_owner, _percent);
        }

        void AppendLog(string line)
        {
            if (string.IsNullOrEmpty(line)) return;
            _txtLog.AppendText(line.Replace("\n", "\r\n") + "\r\n");
        }

        void Finish(bool ok)
        {
            if (_finished) return;
            _finished = true;
            UpdateShutdownBlock();
            bool cancelled = _job != null && _job.Cancelled;
            _btnBackground.Enabled = false;
            _btnCancel.Text = L.T("Prog_Close");

            string title, text;
            if (ok)
            {
                SetProgress(100, null);
                title = L.T("Prog_Done");
                text = L.T(_simulate ? "Prog_DoneSim" : "Prog_DoneReal");
                Taskbar.SetState(_owner, TaskbarState.None);
            }
            else if (cancelled)
            {
                title = L.T("Prog_Cancelled");
                text = _simulate ? L.T("Prog_Cancelled")
                     : L.T(ErrorText.TouchesDrive(_phase) ? "Drive_Incomplete" : "Drive_Untouched");
                Taskbar.SetState(_owner, TaskbarState.Paused);   // amarillo hasta cerrar
                SetBarColor(PBST_PAUSED);
            }
            else
            {
                title = L.T("Prog_Failed");
                text = ErrorText.Describe(_errorCode, _errorMessage, _phase, _simulate);
                Taskbar.SetState(_owner, TaskbarState.Error);    // rojo hasta cerrar
                Taskbar.SetValue(_owner, Math.Max(_percent, 1));
                SetBarColor(PBST_ERROR);
            }
            Text = title;
            _lblStep.Text = title;
            _lblResult.Text = text;
            _lblResult.ForeColor = ok ? Color.DarkGreen : (cancelled ? SystemColors.ControlText : Color.DarkRed);
            _lblResult.Visible = true;
            FitSize();

            if (Finished != null) Finished(ok, _txtLog.Text, title + " | " + _lblPercent.Text + " | " + text.Replace("\n\n", " / "));
            if (Unattended) { BeginInvoke(new Action(Close)); return; }
            if (Silent || cancelled) return;   // lo acaba de pedir el usuario: no hace falta avisar

            bool background = _owner.WindowState == FormWindowState.Minimized || Form.ActiveForm == null;
            if (background)
            {
                // En segundo plano: notificación de Windows y botón parpadeando.
                // El resultado queda escrito en esta ventana para cuando el usuario vuelva.
                _notifier.Show(L.T(ok ? "Notify_DoneTitle" : "Notify_FailTitle"),
                               FirstParagraph(text) + "\n" + L.T("Notify_Click"), !ok);
                Taskbar.Flash(_owner);
            }
            else
            {
                MessageBox.Show(this, text, title, MessageBoxButtons.OK,
                                ok ? MessageBoxIcon.Information : MessageBoxIcon.Error);
            }
        }

        // Color de la barra nativa: verde (normal), rojo (error) o amarillo (pausa).
        const int PBM_SETSTATE = 0x0410, PBST_ERROR = 2, PBST_PAUSED = 3;

        [DllImport("user32.dll")]
        static extern IntPtr SendMessage(IntPtr hWnd, int msg, IntPtr wParam, IntPtr lParam);

        void SetBarColor(int state)
        {
            try { SendMessage(_bar.Handle, PBM_SETSTATE, (IntPtr)state, IntPtr.Zero); } catch (Exception) { }
        }

        static string FirstParagraph(string text)
        {
            int i = text.IndexOf("\n\n", StringComparison.Ordinal);
            string first = i < 0 ? text : text.Substring(0, i);
            return first.Length > 200 ? first.Substring(0, 197) + "..." : first;
        }

        /// <summary>Restaura ResurgeBoot y pone delante esta ventana (clic en la notificación).</summary>
        new void BringToFront()
        {
            if (_owner.WindowState == FormWindowState.Minimized) _owner.WindowState = FormWindowState.Normal;
            _owner.Activate();
            if (!IsDisposed) Activate();
        }

        // ------------------------------------------------------------------
        // Apagado de Windows mientras se escribe el pendrive
        // ------------------------------------------------------------------

        [DllImport("user32.dll", CharSet = CharSet.Unicode)]
        static extern bool ShutdownBlockReasonCreate(IntPtr hWnd, string reason);

        [DllImport("user32.dll")]
        static extern bool ShutdownBlockReasonDestroy(IntPtr hWnd);

        bool _blocking;

        /// <summary>True mientras se está borrando o escribiendo el pendrive de verdad.</summary>
        public bool WritingDrive { get { return IsRunning && !_simulate && ErrorText.TouchesDrive(_phase); } }

        /// <summary>
        /// Mientras se escribe el pendrive, Windows muestra "ResurgeBoot está escribiendo
        /// el pendrive" si alguien intenta apagar, en vez de cerrarlo sin más.
        /// </summary>
        void UpdateShutdownBlock()
        {
            bool want = WritingDrive;
            if (want == _blocking) return;
            try
            {
                if (want) ShutdownBlockReasonCreate(_owner.Handle, L.T("Shutdown_Reason"));
                else ShutdownBlockReasonDestroy(_owner.Handle);
                _blocking = want;
            }
            catch (Exception) { }
        }

        /// <summary>True mientras el motor sigue trabajando.</summary>
        public bool IsRunning { get { return _job != null && !_finished; } }

        /// <summary>Cancelar sin preguntar (solo pruebas automáticas).</summary>
        public void CancelNow() { if (_job != null) _job.Cancel(); }

        /// <summary>
        /// Pregunta si cancelar. El texto depende de la fase: si el pendrive aún no
        /// se ha tocado, cancelar es inofensivo; si se está borrando o escribiendo,
        /// avisa de que quedará inservible. Si la fase cambia mientras la pregunta
        /// está abierta (de "descargando" a "formateando"), se vuelve a preguntar.
        /// </summary>
        public void AskCancel()
        {
            if (_asking || _finished || _job == null) return;
            _asking = true;
            try
            {
                while (!_finished)
                {
                    bool danger = !_simulate && ErrorText.TouchesDrive(_phase);
                    string key = _simulate ? "Prog_CancelSim" : danger ? "Prog_CancelDanger" : "Prog_CancelSafe";
                    var answer = MessageBox.Show(this, L.T(key), L.T("Prog_Cancel"), MessageBoxButtons.YesNo,
                                                 danger ? MessageBoxIcon.Warning : MessageBoxIcon.Question,
                                                 MessageBoxDefaultButton.Button2);
                    if (answer != DialogResult.Yes) return;
                    bool dangerNow = !_simulate && ErrorText.TouchesDrive(_phase);
                    if (dangerNow && !danger) continue;   // la situación cambió: volver a preguntar
                    _job.Cancel();
                    return;
                }
            }
            finally { _asking = false; }
        }

        protected override void OnFormClosing(FormClosingEventArgs e)
        {
            // Windows se apaga mientras se escribe el pendrive: pedimos que espere.
            if (e.CloseReason == CloseReason.WindowsShutDown && WritingDrive)
            {
                e.Cancel = true;
                return;
            }
            // No se puede cerrar la ventana mientras el motor trabaja: hay que cancelar.
            if (!_finished && e.CloseReason == CloseReason.UserClosing)
            {
                e.Cancel = true;
                AskCancel();
                return;
            }
            base.OnFormClosing(e);
        }

        protected override void OnFormClosed(FormClosedEventArgs e)
        {
            // Pase lo que pase (incluso si Windows se apaga), no dejar el motor huérfano.
            if (_job != null && !_finished) _job.Cancel();
            if (_job != null) _job.Dispose();
            _notifier.Dispose();
            Taskbar.SetState(_owner, TaskbarState.None);
            base.OnFormClosed(e);
        }
    }
}
