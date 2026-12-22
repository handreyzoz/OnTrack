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

        public override string ExtentionTabTitle => "Aro";

        public override void Init(PluginManager pluginManager) => model.Start();

        public override void End(PluginManager pluginManager) => model.Stop();

        public override void DataUpdate(PluginManager pluginManager, ref GameData data) => model.SetGame(data.GameRunning);

        public override Control CreateSettingControl() => new RimControl { DataContext = model };

        // Os ajustes ficam gravados no aro, então não há nada para guardar no perfil do SimHub
        public override void LoadDefaultSettings() { }
        public override JToken GetSettings() => new JObject();
        public override void SetSettings(JToken settings, bool isDefault) { }

        public override IEnumerable<DynamicButtonAction> GetDynamicButtonActions() => Enumerable.Empty<DynamicButtonAction>();
    }
}
