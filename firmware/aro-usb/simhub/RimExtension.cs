using System;
using System.Collections.Generic;
using System.Linq;
using System.Windows;
using System.Windows.Controls;
using GameReaderCommon;
using Newtonsoft.Json.Linq;
using SimHub.Plugins;
using SimHub.Plugins.Devices;
using SimHub.Plugins.Devices.DeviceExtensions;
using SimHub.Plugins.OutputPlugins.GraphicalDash.LedModules;

namespace OnTrackAro
{
    /// <summary>Diz ao SimHub em qual dispositivo a aba aparece.</summary>
    public class RimExtensionFilter : IDeviceExtensionFilter
    {
        /// <summary>DescriptorUniqueId do dispositivo/device.json. O SimHub pode acrescentar um sufixo.</summary>
        public const string DeviceId = "6b1f0a52-3c7e-4d0b-9a64-0f55a5200001";

        public IEnumerable<Type> GetExtensionsTypes(DeviceInstance device)
        {
            string id = device?.DeviceDescriptor?.DeviceTypeID;
            if (id != null && id.StartsWith(DeviceId, StringComparison.OrdinalIgnoreCase))
                yield return typeof(RimExtension);
        }
    }

    /// <summary>A aba "Aro" na página do dispositivo.</summary>
    public class RimExtension : DeviceExtension
    {
        private readonly RimModel model = new RimModel(Application.Current.Dispatcher);
        private int seenBright = -1;

        public override string ExtentionTabTitle => "Aro";

        public override void Init(PluginManager pluginManager) => model.Start();

        public override void End(PluginManager pluginManager) => model.Stop();

        public override void DataUpdate(PluginManager pluginManager, ref GameData data)
        {
            model.SetGame(data.GameRunning);
            int bright = SimHubBright(LinkedDevice);
            if (bright < 0 || bright == seenBright) return;
            seenBright = bright;
            Application.Current?.Dispatcher.BeginInvoke((Action)(() => model.SetSimHubBright(bright)));
        }

        /// <summary>
        /// O brilho que o SimHub aplica nos LEDs, em %, ou -1 se não houver. Junta os dois controles da página do dispositivo: o
        /// geral e o dos LEDs.
        /// </summary>
        public static int SimHubBright(DeviceInstance device)
        {
            var leds = device?.GetInstances().OfType<LedModuleDevice>().FirstOrDefault()?.ledModuleSettings;
            return leds == null ? -1 : Math.Max(0, Math.Min(100, (int)Math.Round(leds.GetEffectiveLedsBrightness() * 100)));
        }

        public override Control CreateSettingControl() => new RimControl { DataContext = model };

        // Os ajustes ficam gravados no aro. Aqui só fica o brilho do SimHub que a espera já acompanhou
        public override void LoadDefaultSettings() { }
        public override JToken GetSettings() => new JObject { ["simHubBright"] = model.FollowedBright };
        public override void SetSettings(JToken settings, bool isDefault) =>
            model.FollowedBright = (int?)(settings as JObject)?["simHubBright"];

        public override IEnumerable<DynamicButtonAction> GetDynamicButtonActions() => Enumerable.Empty<DynamicButtonAction>();
    }
}
