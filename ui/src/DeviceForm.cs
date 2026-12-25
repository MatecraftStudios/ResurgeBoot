// DeviceForm.cs - Ventana "Elegir dispositivo".
//
//   - Barra de búsqueda: coincide con identificador (iMac14,4), nombre
//     comercial, año o tamaño. Cada resultado muestra
//     "iMac (21,5 pulgadas, mediados de 2014) · iMac14,4".
//   - 4 desplegables por categoría: "MacBook / Pro / Air", "iMac",
//     "Mac mini / Studio" y "Otros".
// Resultados y desplegables salen de la misma base de datos (ModelDatabase).

using System;
using System.Collections.Generic;
using System.Drawing;
using System.Linq;
using System.Runtime.InteropServices;
using System.Windows.Forms;

namespace ResurgeBoot
{
    public sealed class DeviceForm : Form
    {
        readonly ModelDatabase _db;
        MacModel _selected;
        bool _updating;   // evita que un cambio provoque otro en cadena

        readonly Label _lblSearch = new Label();
        readonly TextBox _txtSearch = new TextBox();
        readonly Label _lblResults = new Label();
        readonly ListBox _lstResults = new ListBox();
        readonly Dictionary<string, Label> _catLabels = new Dictionary<string, Label>();
        readonly Dictionary<string, ComboBox> _catCombos = new Dictionary<string, ComboBox>();
        readonly Label _lblSelectedTitle = new Label();
        readonly Label _lblSelected = new Label();
        readonly Label _lblDetails = new Label();
        readonly Label _lblHint = new Label();
        readonly Button _btnOk = new Button();
        readonly Button _btnCancel = new Button();
        readonly Timer _searchTimer = new Timer { Interval = 150 };

        public MacModel SelectedModel { get { return _selected; } }

        public DeviceForm(ModelDatabase db, MacModel current)
        {
            _db = db;
            Font = SystemFonts.MessageBoxFont;
            AutoScaleMode = AutoScaleMode.Font;
            FormBorderStyle = FormBorderStyle.FixedDialog;
            MaximizeBox = false;
            MinimizeBox = false;
            ShowInTaskbar = false;
            StartPosition = FormStartPosition.CenterParent;
            ClientSize = new Size(520, 560);

            BuildLayout();
            ApplyTexts();
            FillCategories();

            _txtSearch.TextChanged += (s, e) => { _searchTimer.Stop(); _searchTimer.Start(); };
            _searchTimer.Tick += (s, e) => { _searchTimer.Stop(); RunSearch(); };
            _txtSearch.KeyDown += SearchKeyDown;
            _lstResults.SelectedIndexChanged += (s, e) =>
            {
                var m = _lstResults.SelectedItem as MacModel;
                if (m != null && !_updating) Select(m, fromCategory: null);
            };
            _lstResults.DoubleClick += (s, e) => { if (_selected != null) Accept(); };
            _btnOk.Click += (s, e) => Accept();

            if (current != null) Select(current, fromCategory: null);
            UpdateButtons();
        }

        public void SetSearchText(string text) { _txtSearch.Text = text; RunSearch(); }

        void BuildLayout()
        {
            var root = new TableLayoutPanel { Dock = DockStyle.Fill, ColumnCount = 2, Padding = new Padding(12) };
            root.ColumnStyles.Add(new ColumnStyle(SizeType.AutoSize));
            root.ColumnStyles.Add(new ColumnStyle(SizeType.Percent, 100));
            Controls.Add(root);
            int row = 0;

            // Búsqueda
            _lblSearch.AutoSize = true;
            _lblSearch.Font = new Font(Font, FontStyle.Bold);
            root.Controls.Add(_lblSearch, 0, row);
            root.SetColumnSpan(_lblSearch, 2);
            row++;
            _txtSearch.Dock = DockStyle.Top;
            root.Controls.Add(_txtSearch, 0, row);
            root.SetColumnSpan(_txtSearch, 2);
            row++;

            // Resultados
            _lblResults.AutoSize = true;
            _lblResults.Margin = new Padding(3, 8, 3, 2);
            root.Controls.Add(_lblResults, 0, row);
            root.SetColumnSpan(_lblResults, 2);
            row++;
            _lstResults.Dock = DockStyle.Fill;
            _lstResults.IntegralHeight = false;
            _lstResults.Height = 160;
            root.RowStyles.Add(new RowStyle(SizeType.AutoSize));
            root.Controls.Add(_lstResults, 0, row);
            root.SetColumnSpan(_lstResults, 2);
            row++;

            // 4 desplegables por categoría
            bool first = true;
            foreach (string cat in ModelDatabase.Categories)
            {
                var lbl = new Label { AutoSize = true, Anchor = AnchorStyles.Left, Margin = new Padding(3, first ? 12 : 6, 8, 3) };
                var cmb = new ComboBox
                {
                    DropDownStyle = ComboBoxStyle.DropDownList, Dock = DockStyle.Fill,
                    Margin = new Padding(3, first ? 12 : 6, 3, 3), Tag = cat,
                };
                string catCopy = cat;
                cmb.SelectedIndexChanged += (s, e) =>
                {
                    var m = cmb.SelectedItem as MacModel;
                    if (m != null && !_updating) Select(m, fromCategory: catCopy);
                };
                _catLabels[cat] = lbl;
                _catCombos[cat] = cmb;
                root.Controls.Add(lbl, 0, row);
                root.Controls.Add(cmb, 1, row);
                row++;
                first = false;
            }

            // Modelo seleccionado y detalles
            _lblSelectedTitle.AutoSize = true;
            _lblSelectedTitle.Margin = new Padding(3, 14, 3, 2);
            _lblSelectedTitle.ForeColor = SystemColors.GrayText;
            root.Controls.Add(_lblSelectedTitle, 0, row);
            root.SetColumnSpan(_lblSelectedTitle, 2);
            row++;
            _lblSelected.AutoSize = true;
            _lblSelected.MaximumSize = new Size(490, 0);
            _lblSelected.Font = new Font(Font.FontFamily, Font.Size + 1f, FontStyle.Bold);
            root.Controls.Add(_lblSelected, 0, row);
            root.SetColumnSpan(_lblSelected, 2);
            row++;
            _lblDetails.AutoSize = true;
            _lblDetails.MaximumSize = new Size(490, 0);
            root.Controls.Add(_lblDetails, 0, row);
            root.SetColumnSpan(_lblDetails, 2);
            row++;
            _lblHint.AutoSize = true;
            _lblHint.MaximumSize = new Size(490, 0);
            _lblHint.Margin = new Padding(3, 10, 3, 3);
            _lblHint.ForeColor = SystemColors.GrayText;
            root.Controls.Add(_lblHint, 0, row);
            root.SetColumnSpan(_lblHint, 2);
            row++;

            // Botones
            var buttons = new FlowLayoutPanel
            {
                FlowDirection = FlowDirection.RightToLeft, Dock = DockStyle.Bottom, AutoSize = true,
                Padding = new Padding(8, 4, 8, 10),
            };
            _btnCancel.Size = new Size(100, 28);
            _btnCancel.DialogResult = DialogResult.Cancel;
            _btnOk.Size = new Size(100, 28);
            buttons.Controls.Add(_btnCancel);
            buttons.Controls.Add(_btnOk);
            Controls.Add(buttons);
            CancelButton = _btnCancel;
        }

        void ApplyTexts()
        {
            Text = L.T("Dev_Title");
            _lblSearch.Text = L.T("Dev_Search");
            SetCueBanner(_txtSearch, L.T("Dev_SearchCue"));
            foreach (string cat in ModelDatabase.Categories) _catLabels[cat].Text = L.T("Dev_Cat_" + cat);
            _lblSelectedTitle.Text = L.T("Dev_Selected");
            _lblHint.Text = L.T("Dev_Hint");
            _btnOk.Text = L.T("Dev_Ok");
            _btnCancel.Text = L.T("Dev_Cancel");
            UpdateResultsLabel();
        }

        void FillCategories()
        {
            foreach (string cat in ModelDatabase.Categories)
            {
                var cmb = _catCombos[cat];
                cmb.Items.Add(L.T("Dev_Pick"));
                foreach (var m in _db.ByCategory(cat)) cmb.Items.Add(m);
                cmb.SelectedIndex = 0;
            }
        }

        void RunSearch()
        {
            _updating = true;
            _lstResults.BeginUpdate();
            _lstResults.Items.Clear();
            var results = _db.Search(_txtSearch.Text);
            foreach (var m in results) _lstResults.Items.Add(m);
            if (_selected != null && results.Contains(_selected)) _lstResults.SelectedItem = _selected;
            _lstResults.EndUpdate();
            _updating = false;
            UpdateResultsLabel();
        }

        void UpdateResultsLabel()
        {
            if (_txtSearch.Text.Trim().Length == 0) _lblResults.Text = L.T("Dev_Results");
            else if (_lstResults.Items.Count == 0) _lblResults.Text = L.T("Dev_NoResults");
            else _lblResults.Text = L.F("Dev_ResultsCount", _lstResults.Items.Count);
        }

        /// <summary>Flechas en la búsqueda: moverse por los resultados. Intro: aceptar.</summary>
        void SearchKeyDown(object sender, KeyEventArgs e)
        {
            if (e.KeyCode == Keys.Down && _lstResults.Items.Count > 0)
            {
                _lstResults.SelectedIndex = Math.Min(_lstResults.SelectedIndex + 1, _lstResults.Items.Count - 1);
                e.Handled = true;
            }
            else if (e.KeyCode == Keys.Up && _lstResults.SelectedIndex > 0)
            {
                _lstResults.SelectedIndex--;
                e.Handled = true;
            }
            else if (e.KeyCode == Keys.Enter)
            {
                if (_selected == null && _lstResults.Items.Count > 0) _lstResults.SelectedIndex = 0;
                if (_selected != null) Accept();
                e.Handled = e.SuppressKeyPress = true;
            }
        }

        /// <summary>Marca un modelo como elegido y sincroniza lista y desplegables.</summary>
        void Select(MacModel m, string fromCategory)
        {
            _selected = m;
            _updating = true;
            foreach (string cat in ModelDatabase.Categories)
            {
                var cmb = _catCombos[cat];
                if (cat == m.Category) { if (cmb.SelectedItem != m) cmb.SelectedItem = m; }
                else if (cmb.SelectedIndex != 0) cmb.SelectedIndex = 0;
            }
            if (fromCategory != null && _lstResults.SelectedItem != m) _lstResults.ClearSelected();
            _updating = false;

            _lblSelected.Text = m.Display;
            var lines = new List<string>();
            lines.Add(m.NativeUpTo != null ? L.F("Dev_NativeUpTo", m.NativeUpTo) : L.T("Dev_NativeUnknown"));
            var latest = _db.MacOS(m.Latest);
            var rec = _db.MacOS(m.Recommended);
            if (latest != null) lines.Add(L.F("Dev_LatestOclp", latest.Name));
            if (rec != null) lines.Add(L.F("Dev_RecommendedIs", rec.Name));
            _lblDetails.Text = string.Join("\n", lines);
            UpdateButtons();
        }

        void UpdateButtons() { _btnOk.Enabled = _selected != null; }

        void Accept()
        {
            if (_selected == null) return;
            DialogResult = DialogResult.OK;
            Close();
        }

        // Texto gris de ayuda dentro de la caja de búsqueda (función nativa de Windows).
        const int EM_SETCUEBANNER = 0x1501;

        [DllImport("user32.dll", CharSet = CharSet.Unicode)]
        static extern IntPtr SendMessage(IntPtr hWnd, int msg, IntPtr wParam, string lParam);

        static void SetCueBanner(TextBox box, string text)
        {
            if (box.IsHandleCreated) SendMessage(box.Handle, EM_SETCUEBANNER, (IntPtr)1, text);
            else box.HandleCreated += (s, e) => SendMessage(box.Handle, EM_SETCUEBANNER, (IntPtr)1, text);
        }
    }
}
