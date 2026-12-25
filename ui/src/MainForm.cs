// MainForm.cs - Ventana principal (estilo Rufus).
//
// Contenido, de arriba abajo:
//   - "Mac de destino": nombre comercial e identificador del modelo elegido,
//     y el botón "Elegir dispositivo..." que abre DeviceForm.
//   - "Versión de macOS": las versiones que OCLP soporta en ese modelo; la
//     recomendada aparece marcada y seleccionada.
//   - "Unidad USB": solo pendrives (el motor decide cuáles son seguros).
//   - Aviso de Ethernet (si hace falta para ese modelo y versión).
//   - Modo simulación, idioma, EMPEZAR y CERRAR.
//
// Toda la información (modelos, versiones, unidades) se pide al motor.

using System;
using System.Collections;
using System.Collections.Generic;
using System.Drawing;
using System.Globalization;
using System.Linq;
using System.Threading.Tasks;
using System.Windows.Forms;

namespace ResurgeBoot
{
    /// <summary>Un pendrive en el desplegable.</summary>
    public sealed class DriveItem
    {
        public int Number;
        public string Name;
        public long Size;
        public string Id;
        public List<string> Letters = new List<string>();
        public bool Virtual;

        public string SizeText { get { return FormatSize(Size); } }

        public override string ToString()
        {
            string letters = Letters.Count > 0 ? string.Join(" ", Letters.Select(l => l + ":")) + "  " : "";
            return letters + Name + " (" + SizeText + ")" + (Virtual ? " [VHD]" : "");
        }

        public static string FormatSize(long bytes)
        {
            // Mismo criterio que los fabricantes de pendrives: 1 GB = 1.000.000.000 bytes.
            // Separador decimal según el idioma de ResurgeBoot: "16,0 GB" / "16.0 GB".
            var culture = CultureInfo.GetCultureInfo(L.IsSpanish ? "es-ES" : "en-US");
            return (bytes / 1e9).ToString("0.0", culture) + " GB";
        }
    }

    /// <summary>Una versión de macOS en el desplegable.</summary>
    public sealed class VersionItem
    {
        public ModelVersion Version;
        public MacOSInfo Info;
        public bool Recommended;

        public override string ToString()
        {
            var tags = new List<string>();
            if (Recommended) tags.Add(L.T("Ver_Recommended"));
            tags.Add(L.T("Ver_" + Version.Verification));   // probada / parcial / sin probar (siempre se dice)
            if (Version.Beta) tags.Add(L.T("Ver_Beta"));
            if (Version.Native) tags.Add(L.T("Ver_Native"));
            string text = Info.Name + " " + Info.Number;
            return tags.Count > 0 ? text + "  (" + string.Join(", ", tags) + ")" : text;
        }
    }

    public sealed class MainForm : Form
    {
        ModelDatabase _db;
        MacModel _model;
        bool _isAdmin;
        bool _loadingDrives;
        ProgressForm _progress;   // ventana de progreso abierta (null si no hay trabajo)

        // Controles
        readonly TableLayoutPanel _root = new TableLayoutPanel();
        readonly GroupBox _grpDevice = new GroupBox();
        readonly Label _lblModelName = new Label();
        readonly Label _lblModelId = new Label();
        readonly Button _btnChoose = new Button();
        readonly Label _lblVersion = new Label();
        readonly ComboBox _cmbVersion = new ComboBox();
        readonly Label _lblVerification = new Label();   // qué se ha probado de esa versión en ese modelo
        readonly Label _lblUsb = new Label();
        readonly ComboBox _cmbUsb = new ComboBox();
        readonly Button _btnRefresh = new Button();
        readonly Panel _pnlEthernet = new Panel();
        readonly PictureBox _picEthernet = new PictureBox();
        readonly Label _lblEthernet = new Label();
        readonly CheckBox _chkSimulate = new CheckBox();
        readonly Label _lblLanguage = new Label();
        readonly ComboBox _cmbLanguage = new ComboBox();
        readonly LinkLabel _lnkAbout = new LinkLabel();
        readonly Button _btnStart = new Button();
        readonly Button _btnClose = new Button();
        readonly StatusStrip _status = new StatusStrip();
        readonly ToolStripStatusLabel _statusText = new ToolStripStatusLabel();
        readonly ToolTip _tips = new ToolTip();
        readonly Timer _deviceTimer = new Timer { Interval = 1500 };

        public MainForm()
        {
            Font = SystemFonts.MessageBoxFont;
            AutoScaleMode = AutoScaleMode.Font;
            FormBorderStyle = FormBorderStyle.FixedSingle;
            MaximizeBox = false;
            StartPosition = FormStartPosition.CenterScreen;
            ClientSize = new Size(480, 400);
            try { Icon = Icon.ExtractAssociatedIcon(Application.ExecutablePath); } catch (Exception) { }

            BuildLayout();
            ApplyTexts();
            L.LanguageChanged += OnLanguageChanged;

            _btnChoose.Click += (s, e) => ChooseDevice();
            _btnRefresh.Click += async (s, e) => await LoadDrivesAsync();
            _cmbVersion.SelectedIndexChanged += (s, e) => UpdateEthernetWarning();
            // Sin modelo elegido, la lista de versiones no puede rellenarse (cada Mac
            // admite versiones distintas): al abrirla, abrimos "Elegir dispositivo".
            _cmbVersion.DropDown += (s, e) =>
            {
                if (_model != null) return;
                BeginInvoke(new Action(() => { _cmbVersion.DroppedDown = false; ChooseDevice(); }));
            };
            _btnStart.Click += (s, e) => StartClicked();
            _btnClose.Click += (s, e) => Close();
            _lnkAbout.LinkClicked += (s, e) =>
                MessageBox.Show(this, L.T("About_Text"), L.T("App_Title") + " " + Application.ProductVersion,
                                MessageBoxButtons.OK, MessageBoxIcon.Information);
            _cmbLanguage.SelectedIndexChanged += (s, e) =>
                L.SetLanguage(_cmbLanguage.SelectedIndex == 0 ? "es" : "en");
            _deviceTimer.Tick += async (s, e) => { _deviceTimer.Stop(); await LoadDrivesAsync(); };
        }

        // ------------------------------------------------------------------
        // Diseño de la ventana
        // ------------------------------------------------------------------

        void BuildLayout()
        {
            var root = _root;
            root.Dock = DockStyle.Top;
            root.ColumnCount = 1;
            root.Padding = new Padding(12, 10, 12, 6);
            root.AutoSize = true;
            root.AutoSizeMode = AutoSizeMode.GrowAndShrink;
            root.ColumnStyles.Add(new ColumnStyle(SizeType.Percent, 100));   // ocupar todo el ancho
            Controls.Add(root);

            // --- Mac de destino
            _grpDevice.Dock = DockStyle.Top;
            _grpDevice.AutoSize = true;
            _grpDevice.Padding = new Padding(10, 6, 10, 8);
            var dev = new TableLayoutPanel { Dock = DockStyle.Fill, ColumnCount = 2, AutoSize = true };
            dev.ColumnStyles.Add(new ColumnStyle(SizeType.Percent, 100));
            dev.ColumnStyles.Add(new ColumnStyle(SizeType.AutoSize));
            _lblModelName.AutoSize = true;
            _lblModelName.Font = new Font(Font.FontFamily, Font.Size + 1.5f, FontStyle.Bold);
            _lblModelName.MaximumSize = new Size(300, 0);
            _lblModelId.AutoSize = true;
            _lblModelId.ForeColor = SystemColors.GrayText;
            _btnChoose.AutoSize = true;
            _btnChoose.Padding = new Padding(6, 2, 6, 2);
            _btnChoose.Anchor = AnchorStyles.Right;
            dev.Controls.Add(_lblModelName, 0, 0);
            dev.Controls.Add(_lblModelId, 0, 1);
            dev.Controls.Add(_btnChoose, 1, 0);
            dev.SetRowSpan(_btnChoose, 2);
            _grpDevice.Controls.Add(dev);
            root.Controls.Add(_grpDevice);

            // --- Versión de macOS
            _lblVersion.AutoSize = true;
            _lblVersion.Margin = new Padding(3, 10, 3, 2);
            _lblVersion.Font = new Font(Font, FontStyle.Bold);
            root.Controls.Add(_lblVersion);
            _cmbVersion.DropDownStyle = ComboBoxStyle.DropDownList;
            _cmbVersion.Dock = DockStyle.Top;
            root.Controls.Add(_cmbVersion);
            _lblVerification.AutoSize = true;
            _lblVerification.MaximumSize = new Size(450, 0);
            _lblVerification.Margin = new Padding(3, 3, 3, 0);
            _lblVerification.ForeColor = SystemColors.GrayText;
            _lblVerification.Visible = false;
            root.Controls.Add(_lblVerification);

            // --- Unidad USB + botón actualizar
            _lblUsb.AutoSize = true;
            _lblUsb.Margin = new Padding(3, 10, 3, 2);
            _lblUsb.Font = new Font(Font, FontStyle.Bold);
            root.Controls.Add(_lblUsb);
            var usbRow = new TableLayoutPanel { Dock = DockStyle.Top, ColumnCount = 2, AutoSize = true, Margin = Padding.Empty };
            usbRow.ColumnStyles.Add(new ColumnStyle(SizeType.Percent, 100));
            usbRow.ColumnStyles.Add(new ColumnStyle(SizeType.AutoSize));
            _cmbUsb.DropDownStyle = ComboBoxStyle.DropDownList;
            _cmbUsb.Dock = DockStyle.Fill;
            _btnRefresh.Text = "\u21BB";   // flecha circular
            _btnRefresh.Width = 32;
            _btnRefresh.Height = _cmbUsb.Height + 2;
            usbRow.Controls.Add(_cmbUsb, 0, 0);
            usbRow.Controls.Add(_btnRefresh, 1, 0);
            root.Controls.Add(usbRow);

            // --- Aviso de Ethernet (oculto si no hace falta)
            _pnlEthernet.Dock = DockStyle.Top;
            _pnlEthernet.Margin = new Padding(3, 10, 3, 0);
            _pnlEthernet.BackColor = Color.FromArgb(255, 248, 220);
            _pnlEthernet.BorderStyle = BorderStyle.FixedSingle;
            _pnlEthernet.Padding = new Padding(6);
            _pnlEthernet.Height = 78;
            _picEthernet.Image = SystemIcons.Warning.ToBitmap();
            _picEthernet.SizeMode = PictureBoxSizeMode.Zoom;
            _picEthernet.Size = new Size(24, 24);
            _picEthernet.Dock = DockStyle.Left;
            _lblEthernet.Dock = DockStyle.Fill;
            _lblEthernet.Padding = new Padding(6, 0, 0, 0);
            _pnlEthernet.Controls.Add(_lblEthernet);
            _pnlEthernet.Controls.Add(_picEthernet);
            _pnlEthernet.Visible = false;
            root.Controls.Add(_pnlEthernet);

            // --- Simulación
            _chkSimulate.AutoSize = true;
            _chkSimulate.Margin = new Padding(3, 10, 3, 3);
            _chkSimulate.Checked = true;   // mientras el proyecto está en pruebas, simular por defecto
            root.Controls.Add(_chkSimulate);

            // --- Fila inferior: idioma, acerca de, EMPEZAR, CERRAR
            var bottom = new TableLayoutPanel { Dock = DockStyle.Top, ColumnCount = 5, AutoSize = true, Margin = new Padding(0, 10, 0, 0) };
            bottom.ColumnStyles.Add(new ColumnStyle(SizeType.AutoSize));
            bottom.ColumnStyles.Add(new ColumnStyle(SizeType.AutoSize));
            bottom.ColumnStyles.Add(new ColumnStyle(SizeType.Percent, 100));
            bottom.ColumnStyles.Add(new ColumnStyle(SizeType.AutoSize));
            bottom.ColumnStyles.Add(new ColumnStyle(SizeType.AutoSize));
            _lblLanguage.AutoSize = true;
            _lblLanguage.Anchor = AnchorStyles.Left;
            _cmbLanguage.DropDownStyle = ComboBoxStyle.DropDownList;
            _cmbLanguage.Items.AddRange(new object[] { "Español", "English" });
            _cmbLanguage.SelectedIndex = L.IsSpanish ? 0 : 1;
            _cmbLanguage.Width = 90;
            _lnkAbout.AutoSize = true;
            _lnkAbout.Anchor = AnchorStyles.Left;
            _btnStart.Size = new Size(100, 30);
            _btnStart.Font = new Font(Font, FontStyle.Bold);
            _btnClose.Size = new Size(100, 30);
            bottom.Controls.Add(_lblLanguage, 0, 0);
            bottom.Controls.Add(_cmbLanguage, 1, 0);
            bottom.Controls.Add(_lnkAbout, 2, 0);
            bottom.Controls.Add(_btnStart, 3, 0);
            bottom.Controls.Add(_btnClose, 4, 0);
            root.Controls.Add(bottom);

            _status.Items.Add(_statusText);
            _status.SizingGrip = false;
            Controls.Add(_status);

            AcceptButton = _btnStart;
        }

        /// <summary>Pone todos los textos en el idioma actual.</summary>
        void ApplyTexts()
        {
            Text = L.T("App_Title");
            _grpDevice.Text = L.T("Main_GroupDevice");
            _btnChoose.Text = L.T("Main_ChooseDevice");
            _lblVersion.Text = L.T("Main_Version");
            _lblUsb.Text = L.T("Main_Usb");
            _chkSimulate.Text = L.T("Main_Simulate");
            _lblLanguage.Text = L.T("Main_Language");
            _lnkAbout.Text = L.T("Main_About");
            _btnStart.Text = L.T("Main_Start");
            _btnClose.Text = L.T("Main_Close");
            _tips.SetToolTip(_btnRefresh, L.T("Main_RefreshTip"));
            ShowModel();
        }

        void OnLanguageChanged()
        {
            ApplyTexts();
            // Los desplegables construyen su texto con ToString(): se refrescan.
            RefreshComboTexts(_cmbVersion);
            if (_cmbUsb.Items.Count == 1 && !(_cmbUsb.Items[0] is DriveItem))
            {
                _cmbUsb.Items[0] = L.T("Main_NoUsb");
            }
        }

        static void RefreshComboTexts(ComboBox combo)
        {
            int sel = combo.SelectedIndex;
            var items = combo.Items.Cast<object>().ToArray();
            combo.BeginUpdate();
            combo.Items.Clear();
            combo.Items.AddRange(items);
            combo.SelectedIndex = sel;
            combo.EndUpdate();
        }

        // ------------------------------------------------------------------
        // Carga inicial: datos del motor y pendrives
        // ------------------------------------------------------------------

        protected override async void OnShown(EventArgs e)
        {
            base.OnShown(e);
            if (_db == null) await LoadDatabaseAsync();
            await LoadDrivesAsync();
        }

        /// <summary>Para las capturas de pantalla y pruebas: usar datos ya cargados.</summary>
        public void UseDatabase(ModelDatabase db) { _db = db; }

        async Task LoadDatabaseAsync()
        {
            SetStatus(L.T("Main_Loading"));
            SetBusy(true);
            try
            {
                var modelos = EngineClient.QueryAsync("modelos");
                var versiones = EngineClient.QueryAsync("versiones");
                await Task.WhenAll(modelos, versiones);
                _db = ModelDatabase.FromEngine(EngineClient.ResultOf(modelos.Result),
                                               EngineClient.ResultOf(versiones.Result));
                SetStatus(L.T("Main_Ready"));
            }
            catch (Exception ex)
            {
                string msg = ex is AggregateException ? ex.InnerException.Message : ex.Message;
                MessageBox.Show(this, L.F("Err_EngineLoad", msg), L.T("Err_Title"), MessageBoxButtons.OK, MessageBoxIcon.Error);
                SetStatus(msg);
            }
            finally { SetBusy(false); }
        }

        async Task LoadDrivesAsync()
        {
            if (_loadingDrives) return;
            _loadingDrives = true;
            SetStatus(L.T("Main_SearchingUsb"));
            try
            {
                var args = new List<string> { "unidades" };
                if (Program.AllowVirtual) args.Add("--permitir-virtual");
                var res = EngineClient.ResultOf(await EngineClient.QueryAsync(args.ToArray()));
                _isAdmin = res.Bool("admin");
                var drives = new List<DriveItem>();
                foreach (Dictionary<string, object> d in (ArrayList)res.Get("unidades"))
                {
                    var item = new DriveItem
                    {
                        Number = Convert.ToInt32(d["numero"]),
                        Name = Convert.ToString(d["nombre"]),
                        Size = Convert.ToInt64(d["tamano"]),
                        Id = Convert.ToString(d["id"]),
                        Virtual = (bool)d["virtual"],
                    };
                    foreach (object l in (ArrayList)d["letras"]) item.Letters.Add(Convert.ToString(l));
                    drives.Add(item);
                }
                SetDrives(drives);
                string status = L.F("Main_UsbCount", drives.Count);
                if (!_isAdmin) status += "  \u2014  " + L.T("Main_NotAdmin");
                SetStatus(status);
            }
            catch (Exception ex)
            {
                SetStatus(ex.Message);
            }
            finally { _loadingDrives = false; }
        }

        /// <summary>Rellena el desplegable de unidades conservando la selección si sigue conectada.</summary>
        public void SetDrives(List<DriveItem> drives)
        {
            var previous = _cmbUsb.SelectedItem as DriveItem;
            _cmbUsb.BeginUpdate();
            _cmbUsb.Items.Clear();
            if (drives.Count == 0)
            {
                _cmbUsb.Items.Add(L.T("Main_NoUsb"));
                _cmbUsb.SelectedIndex = 0;
                _cmbUsb.Enabled = false;
            }
            else
            {
                _cmbUsb.Enabled = true;
                foreach (var d in drives) _cmbUsb.Items.Add(d);
                var same = previous == null ? null : drives.FirstOrDefault(d => d.Id == previous.Id);
                _cmbUsb.SelectedItem = (object)same ?? drives[0];
            }
            _cmbUsb.EndUpdate();
        }

        // Windows avisa con WM_DEVICECHANGE al conectar o quitar un pendrive.
        // Esperamos 1,5 s (a que Windows termine de montarlo) y volvemos a listar.
        const int WM_DEVICECHANGE = 0x0219;
        const int DBT_DEVICEARRIVAL = 0x8000;
        const int DBT_DEVICEREMOVECOMPLETE = 0x8004;

        protected override void WndProc(ref Message m)
        {
            base.WndProc(ref m);
            if (m.Msg == WM_DEVICECHANGE)
            {
                int ev = m.WParam.ToInt32();
                if (ev == DBT_DEVICEARRIVAL || ev == DBT_DEVICEREMOVECOMPLETE)
                {
                    _deviceTimer.Stop();
                    _deviceTimer.Start();
                }
            }
        }

        // ------------------------------------------------------------------
        // Modelo y versión
        // ------------------------------------------------------------------

        void ChooseDevice()
        {
            if (_db == null) return;
            using (var f = new DeviceForm(_db, _model))
            {
                if (f.ShowDialog(this) == DialogResult.OK && f.SelectedModel != null)
                    SelectModel(f.SelectedModel);
            }
        }

        public void SelectModel(MacModel model)
        {
            _model = model;
            ShowModel();
            _cmbVersion.BeginUpdate();
            _cmbVersion.Items.Clear();
            VersionItem recommended = null;
            // De la más nueva a la más antigua, como suele mostrarse en los instaladores.
            foreach (var v in Enumerable.Reverse(model.Versions))
            {
                var item = new VersionItem { Version = v, Info = _db.MacOS(v.Key), Recommended = v.Key == model.Recommended };
                if (item.Info == null) continue;
                _cmbVersion.Items.Add(item);
                if (item.Recommended) recommended = item;
            }
            _cmbVersion.SelectedItem = (object)recommended ?? (_cmbVersion.Items.Count > 0 ? _cmbVersion.Items[0] : null);
            _cmbVersion.EndUpdate();
            UpdateEthernetWarning();
        }

        void ShowModel()
        {
            if (_model == null)
            {
                _lblModelName.Text = L.T("Main_NoDevice");
                _lblModelId.Text = L.T("Main_ChooseFirst");
                // Texto de ayuda dentro del desplegable de versiones, en vez de dejarlo vacío.
                _cmbVersion.BeginUpdate();
                _cmbVersion.Items.Clear();
                _cmbVersion.Items.Add(L.T("Main_ChooseFirst"));
                _cmbVersion.SelectedIndex = 0;
                _cmbVersion.EndUpdate();
            }
            else
            {
                _lblModelName.Text = _model.Name;
                _lblModelId.Text = _model.Id;
            }
        }

        VersionItem SelectedVersion { get { return _cmbVersion.SelectedItem as VersionItem; } }

        /// <summary>Texto del aviso de Ethernet para el modelo y versión elegidos ("" si no hace falta).</summary>
        string EthernetText()
        {
            var v = SelectedVersion;
            if (_model == null || v == null || v.Version.Ethernet == "no") return "";
            string text = L.T(v.Version.Ethernet == "si" ? "Eth_Yes" : "Eth_Check");
            if (!_model.HasEthernetPort) text += " " + L.T("Eth_Adapter");
            return text;
        }

        /// <summary>Una línea con lo que se ha probado de la versión elegida en este modelo.</summary>
        string VerificationText()
        {
            var v = SelectedVersion;
            if (_model == null || v == null) return "";
            var best = v.Version.Tests.FirstOrDefault(t => t.Level == v.Version.Verification);
            if (best == null) return L.T("Verif_Untested");
            return L.F("Verif_" + v.Version.Verification, _model.Id, best.Result, best.Date);
        }

        void UpdateEthernetWarning()
        {
            string verif = VerificationText();
            _lblVerification.Visible = verif.Length > 0;
            _lblVerification.Text = verif;
            string text = EthernetText();
            _pnlEthernet.Visible = text.Length > 0;
            _lblEthernet.Text = text;
            FitHeight();
        }

        /// <summary>Ajusta el alto de la ventana a su contenido (cambia al mostrar u ocultar el aviso).</summary>
        void FitHeight()
        {
            _root.PerformLayout();
            ClientSize = new Size(ClientSize.Width, _root.PreferredSize.Height + _status.Height);
        }

        protected override void OnLoad(EventArgs e)
        {
            base.OnLoad(e);
            FitHeight();
        }

        // ------------------------------------------------------------------
        // EMPEZAR
        // ------------------------------------------------------------------

        void StartClicked()
        {
            if (_model == null) { Warn(L.T("Err_NoModel")); return; }
            var v = SelectedVersion;
            if (v == null) { Warn(L.T("Err_NoVersion")); return; }
            var drive = _cmbUsb.SelectedItem as DriveItem;
            bool simulate = _chkSimulate.Checked;

            if (!simulate)
            {
                if (drive == null) { Warn(L.T("Err_NoUsb")); return; }
                if (!_isAdmin) { Warn(L.T("Err_NeedAdmin")); return; }
            }

            // Avisos previos: beta, versión nativa y Ethernet (segunda vez que se muestra).
            if (v.Version.Beta &&
                MessageBox.Show(this, L.F("Beta_Warning", v.Info.Name, v.Version.Oclp), L.T("App_Title"),
                                MessageBoxButtons.OKCancel, MessageBoxIcon.Warning) != DialogResult.OK)
                return;
            if (v.Version.Verification == "fallida" &&
                MessageBox.Show(this, VerificationText(), L.T("App_Title"),
                                MessageBoxButtons.OKCancel, MessageBoxIcon.Warning) != DialogResult.OK)
                return;
            if (v.Version.Native &&
                MessageBox.Show(this, L.F("Native_Warning", v.Info.Name), L.T("App_Title"),
                                MessageBoxButtons.OKCancel, MessageBoxIcon.Information) != DialogResult.OK)
                return;
            string eth = EthernetText();
            if (eth.Length > 0 &&
                MessageBox.Show(this, eth + "\n\n" + L.T("Eth_AskContinue"), L.T("Eth_Title"),
                                MessageBoxButtons.YesNo, MessageBoxIcon.Warning, MessageBoxDefaultButton.Button2) != DialogResult.Yes)
                return;

            // Confirmación explícita con nombre y tamaño del pendrive. Por defecto: "No".
            if (simulate)
            {
                string d = drive == null ? L.T("Confirm_NoDrive") : drive.ToString();
                if (MessageBox.Show(this, L.F("Confirm_Simulate", d), L.T("Prog_TitleSim"),
                                    MessageBoxButtons.OKCancel, MessageBoxIcon.Information) != DialogResult.OK)
                    return;
            }
            else if (MessageBox.Show(this, L.F("Confirm_Text", drive.Name, drive.SizeText + "  (" + string.Join(" ", drive.Letters.Select(l => l + ":")) + ")"),
                                     L.T("Confirm_Title"), MessageBoxButtons.YesNo, MessageBoxIcon.Warning,
                                     MessageBoxDefaultButton.Button2) != DialogResult.Yes)
                return;

            var args = new List<string> { "crear", "--modelo", _model.Id, "--macos", v.Version.Key };
            if (drive != null)
            {
                args.Add("--disco"); args.Add(drive.Number.ToString(CultureInfo.InvariantCulture));
                args.Add("--confirmar-id"); args.Add(drive.Id);
            }
            if (!simulate) args.Add("--real");
            if (Program.AllowVirtual) args.Add("--permitir-virtual");

            RunJob(args, simulate);
        }

        void RunJob(List<string> args, bool simulate)
        {
            var progress = new ProgressForm(this, simulate);
            _progress = progress;
            SetBusy(true);
            progress.FormClosed += async (s, e) =>
            {
                _progress = null;
                SetBusy(false);
                await LoadDrivesAsync();
            };
            progress.Show(this);
            progress.Start(args);
        }

        void SetBusy(bool busy)
        {
            foreach (Control c in new Control[] { _btnChoose, _cmbVersion, _cmbUsb, _btnRefresh, _chkSimulate, _btnStart })
                c.Enabled = !busy;
            if (!busy && _cmbUsb.Items.Count > 0 && !(_cmbUsb.Items[0] is DriveItem)) _cmbUsb.Enabled = false;
        }

        void SetStatus(string text) { _statusText.Text = text; }

        void Warn(string text)
        {
            MessageBox.Show(this, text, L.T("Err_Title"), MessageBoxButtons.OK, MessageBoxIcon.Warning);
        }

        protected override void OnFormClosing(FormClosingEventArgs e)
        {
            // Windows se apaga mientras se escribe el pendrive: pedimos que espere.
            if (_progress != null && _progress.WritingDrive && e.CloseReason == CloseReason.WindowsShutDown)
            {
                e.Cancel = true;
                return;
            }
            // Cerrar ResurgeBoot mientras el motor trabaja = cancelar (con la misma pregunta).
            if (_progress != null && _progress.IsRunning && e.CloseReason == CloseReason.UserClosing)
            {
                e.Cancel = true;
                _progress.AskCancel();
                return;
            }
            base.OnFormClosing(e);
        }

        protected override void OnFormClosed(FormClosedEventArgs e)
        {
            L.LanguageChanged -= OnLanguageChanged;
            base.OnFormClosed(e);
        }
    }
}
