using System.Windows;
using System.Windows.Controls;
using System.Windows.Media;

namespace OnTrackAro
{
    public partial class RimControl : UserControl
    {
        public RimControl()
        {
            InitializeComponent();
        }

        private void TestLeds_Click(object sender, RoutedEventArgs e) => (DataContext as RimModel)?.TestLeds();

        private void Swatch_Click(object sender, RoutedEventArgs e)
        {
            if (DataContext is RimModel model && sender is Button button && button.Background is SolidColorBrush brush)
                model.IdleColor = brush.Color;
        }
    }
}
