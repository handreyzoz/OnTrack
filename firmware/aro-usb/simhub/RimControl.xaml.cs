using System;
using System.IO;
using System.Windows;
using System.Windows.Controls;
using System.Windows.Media;
using Microsoft.Win32;

namespace OnTrackAro
{
    public partial class RimControl : UserControl
    {
        public RimControl()
        {
            InitializeComponent();
        }

        private void TestLeds_Click(object sender, RoutedEventArgs e) => (DataContext as RimModel)?.TestLeds();

        private void Update_Click(object sender, RoutedEventArgs e) => (DataContext as RimModel)?.UpdateBundled();

        private void UpdateFile_Click(object sender, RoutedEventArgs e)
        {
            var dialog = new OpenFileDialog { Title = "Firmware do aro", Filter = "Firmware (*.bin)|*.bin" };
            if (dialog.ShowDialog() != true) return;
            byte[] file = null;
            try
            {
                if (new FileInfo(dialog.FileName).Length <= 64 * 1024) file = File.ReadAllBytes(dialog.FileName);
            }
            catch (Exception error) when (error is IOException || error is UnauthorizedAccessException)
            {
                // sem o arquivo, o modelo avisa que ele não serve
            }
            (DataContext as RimModel)?.UpdateFrom(file);
        }

        private void Swatch_Click(object sender, RoutedEventArgs e)
        {
            if (DataContext is RimModel model && sender is Button button && button.Background is SolidColorBrush brush)
                model.IdleColor = brush.Color;
        }
    }
}
