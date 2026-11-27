using System.Windows.Media;
using System.Windows.Media.Imaging;

namespace KipuBim.Ui;

/// <summary>Íconos de las cintas (16 y 32 px), embebidos en este ensamblado.</summary>
public static class Icons
{
    public static ImageSource Get(string name, int size)
    {
        var uri = new Uri($"pack://application:,,,/KipuBim.Ui;component/Icons/{name}{size}.png", UriKind.Absolute);
        var img = new BitmapImage();
        img.BeginInit();
        img.UriSource = uri;
        img.CacheOption = BitmapCacheOption.OnLoad;
        img.EndInit();
        img.Freeze();
        return img;
    }
}
