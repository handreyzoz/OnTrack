using System;
using System.Collections.Generic;
using System.Collections.ObjectModel;
using System.ComponentModel;
using System.Linq;
using System.Runtime.CompilerServices;
using System.Threading.Tasks;
using System.Windows.Media;
using System.Windows.Threading;
using Newtonsoft.Json.Linq;

namespace OnTrackAro
{
    /// <summary>Um botão do aro na tela.</summary>
    public sealed class ButtonLamp : INotifyPropertyChanged
    {
        private bool on;
        public event PropertyChangedEventHandler PropertyChanged;
        public int Number { get; set; }
        public string Name { get; set; }

        /// <summary>O lugar no desenho do aro, e o que vai escrito embaixo.</summary>
        public double X { get; set; }
        public double Y { get; set; }
        public string Mark { get; set; }

        public bool On
        {
            get => on;
            set
            {
                if (on == value) return;
                on = value;
                PropertyChanged?.Invoke(this, new PropertyChangedEventArgs(nameof(On)));
            }
        }
    }

    /// <summary>
    /// O que a tela mostra. Os ajustes moram no aro: mudar um aqui manda para ele, e a resposta dele atualiza a tela.
    /// Tudo aqui roda na thread da tela.
    /// </summary>
    public sealed class RimModel : INotifyPropertyChanged
    {
        private const string WantedFirmware = "2.8.0"; // a primeira com todos os ajustes e animações daqui
        private static readonly TimeSpan EditHold = TimeSpan.FromMilliseconds(600);

        private readonly Dispatcher dispatcher;
        private readonly Dictionary<string, int> values = new Dictionary<string, int>();
        private readonly Dictionary<string, DateTime> edited = new Dictionary<string, DateTime>();
        private RimLink link;
        private bool connected;
        private int? simHubBright;
        private string name = "OnTrack Aro", firmware = "";
        private readonly RimFirmware bundled = RimFirmware.Bundled();
        private bool canUpdate, updateMode, updating, gameRunning;
        private int updatePercent;
        private string updateResult = "";

        public event PropertyChangedEventHandler PropertyChanged;

        public RimModel(Dispatcher dispatcher)
        {
            this.dispatcher = dispatcher;
        }

        public ObservableCollection<ButtonLamp> Buttons { get; } = new ObservableCollection<ButtonLamp>();

        /// <summary>Conectado e com os ajustes já lidos.</summary>
        public bool Ready => connected && values.Count > 0;

        public string Status =>
            updating || updateMode ? "Aro no modo de atualização" :
            !connected ? "Aro desconectado. Confira o cabo USB." :
            !Ready ? "Conectando..." : $"{name} conectado, firmware {firmware}";

        public bool HasIdle => Ready && values.ContainsKey("idler");
        public bool HasIdleBright => Ready && values.ContainsKey("idlebr");
        public bool HasAllIdles => Ready && Version.TryParse(firmware, out var now) && now >= Version.Parse(WantedFirmware);
        public bool Outdated => Ready && !HasAllIdles;
        public string OutdatedText => $"Para ter todas as animações e ajustes da espera, grave no aro o firmware {WantedFirmware} ou mais novo.";

        public int Bright { get => Get("bright"); set => Set("bright", value); }
        public bool LedRev { get => Get("ledrev") != 0; set => Set("ledrev", value ? 1 : 0); }
        public int EncMs { get => Get("encms"); set => Set("encms", value); }
        public int Debounce { get => Get("debounce"); set => Set("debounce", value); }
        public int Idle { get => Get("idle"); set => Set("idle", value); }
        public int IdleBright { get => Get("idlebr"); set => Set("idlebr", value); }
        public bool IdleUsesColor => HasIdle && Idle >= 2 && Idle <= 7;

        public Color IdleColor
        {
            get => Color.FromRgb((byte)Get("idler"), (byte)Get("idleg"), (byte)Get("idleb"));
            set
            {
                Set("idler", value.R);
                Set("idleg", value.G);
                Set("idleb", value.B);
            }
        }

        // Lugar de cada botão no desenho do RimControl.xaml, na ordem dos números. Vale para a montagem do src/config.h:
        // 2 borboletas, 4 botões e 2 encoders. Com outra, a tela mostra só a lista.
        private const int DrawnEncoders = 2;
        private static readonly (double X, double Y, string Mark)[] Spots =
        {
            (795, 472, "Marcha +"), (228, 472, "Marcha −"),
            (290, 324, ""), (326, 289, ""), (697, 289, ""), (733, 324, ""),
            (318, 675, ""), (706, 675, ""),
            (233, 675, "↺"), (403, 675, "↻"),
            (621, 675, "↺"), (791, 675, "↻"),
        };

        public bool HasPicture { get; private set; }
        public bool HasList => !HasPicture;

        // ---------------------------------------------------------------- atualização do firmware

        /// <summary>O aro está ligado, funcionando ou esperando um firmware.</summary>
        public bool ShowFirmware => Ready || updateMode || updating;
        public bool Updating => updating;
        public int UpdatePercent => updatePercent;
        public string UpdateResult => updateResult;
        public bool HasUpdateResult => updateResult != "";

        private bool Newer => bundled != null && Version.TryParse(firmware, out var now) && bundled.Version > now;

        public string FirmwareText =>
            updating ? $"Atualizando: {updatePercent}%. Não tire o cabo." :
            updateMode ? "O aro está esperando um firmware. Clique em Atualizar para gravar." :
            !canUpdate ? $"O aro está com o firmware {firmware}, que só atualiza com o ST-Link." :
            Newer ? $"O aro está com o firmware {firmware}. Há uma versão mais nova." :
            $"O aro está com o firmware {firmware}, o mais novo que esta aba tem.";

        public bool OfferUpdate => !updating && bundled != null && (updateMode || canUpdate && Newer);
        public string OfferText => $"Atualizar para {bundled?.Version}";
        public bool OfferFile => !updating && (updateMode || canUpdate);
        /// <summary>O aro some do jogo enquanto atualiza.</summary>
        public bool UpdateAllowed => !gameRunning;
        public bool UpdateBlocked => gameRunning && ShowFirmware;

        public void UpdateBundled() => Update(bundled);

        public void UpdateFrom(byte[] file)
        {
            var chosen = RimFirmware.Parse(file);
            if (chosen == null) SetResult("Este arquivo não é um firmware inteiro deste aro. Nada mudou.");
            else Update(chosen);
        }

        private async void Update(RimFirmware chosen)
        {
            if (updating || chosen == null || gameRunning) return;
            updating = true;
            updatePercent = 0;
            updateResult = "";
            RaiseAll();
            if (!updateMode) link?.RequestUpdate();
            string result;
            try
            {
                await Task.Run(() => RimUpdater.Write(chosen, percent => dispatcher.BeginInvoke((Action)(() => SetPercent(percent)))));
                result = $"Pronto: firmware {chosen.Version} gravado.";
                updateMode = false; // o aro já saiu dele; o RimLink percebe em até 1 s
            }
            catch (RimUpdateException e)
            {
                result = $"Não deu: {e.Message}. Tire e ponha o cabo e tente de novo.";
            }
            updating = false;
            SetResult(result);
        }

        private void SetPercent(int percent)
        {
            if (percent == updatePercent) return;
            updatePercent = percent;
            Raise(nameof(UpdatePercent));
            Raise(nameof(FirmwareText));
        }

        private void SetResult(string text)
        {
            updateResult = text;
            RaiseAll();
        }

        public void OnUpdateMode(bool value)
        {
            updateMode = value;
            RaiseAll();
        }

        // ---------------------------------------------------------------- conversa com o aro

        public void Start()
        {
            if (link != null) return;
            link = new RimLink();
            link.ConnectionChanged += value => dispatcher.BeginInvoke((Action)(() => OnConnection(value)));
            link.Message += message => dispatcher.BeginInvoke((Action)(() => OnMessage(message)));
            link.UpdateModeChanged += value => dispatcher.BeginInvoke((Action)(() => OnUpdateMode(value)));
            link.Start();
        }

        public void Stop()
        {
            link?.Dispose();
            link = null;
            OnConnection(false);
        }

        /// <summary>Pode ser chamado a cada quadro, de qualquer thread.</summary>
        public void SetGame(bool running)
        {
            link?.SetGame(running);
            if (gameRunning == running) return;
            gameRunning = running;
            dispatcher.BeginInvoke((Action)(() =>
            {
                Raise(nameof(UpdateAllowed));
                Raise(nameof(UpdateBlocked));
            }));
        }

        public void TestLeds() => link?.TestLeds();

        /// <summary>
        /// Último brilho do SimHub que a espera já acompanhou. Fica salvo no SimHub: sem isso, abrir o programa desfaria um
        /// brilho de espera escolhido na aba. Vazio na primeira vez.
        /// </summary>
        public int? FollowedBright { get; set; }

        /// <summary>O brilho do dispositivo mudou no SimHub. Quem desenha a espera é o aro, então ela precisa ser avisada.</summary>
        public void SetSimHubBright(int value)
        {
            simHubBright = value;
            FollowSimHub();
        }

        private void FollowSimHub()
        {
            if (!(simHubBright is int value) || value == FollowedBright || !HasIdleBright) return;
            // Na primeira vez ninguém mexeu no controle ainda: a espera só pode ficar mais fraca, nunca mais forte
            if (FollowedBright != null || value < IdleBright) IdleBright = value;
            FollowedBright = value;
        }

        public void OnConnection(bool value)
        {
            connected = value;
            values.Clear();
            edited.Clear();
            foreach (var lamp in Buttons) lamp.On = false;
            RaiseAll();
        }

        public void OnMessage(JObject message)
        {
            if (message["info"] is JObject info)
            {
                name = (string)info["name"] ?? name;
                firmware = (string)info["fw"] ?? "";
                canUpdate = info["boot"] != null;
                BuildButtons((int?)info["buttons"] ?? 0, (int?)info["encoders"] ?? 0);
                RaiseAll();
            }
            if (message["config"] is JObject config)
            {
                foreach (var item in config)
                {
                    // Enquanto o controle está sendo arrastado, vale o que está na tela
                    bool held = edited.TryGetValue(item.Key, out var at) && DateTime.UtcNow - at < EditHold;
                    if (!held && item.Value.Type == JTokenType.Integer) values[item.Key] = (int)item.Value;
                }
                RaiseAll();
                FollowSimHub();
            }
            if (message["state"] is JObject state && state["btn"] != null)
            {
                uint pressed = (uint)state["btn"];
                foreach (var lamp in Buttons) lamp.On = (pressed >> (lamp.Number - 1) & 1) != 0;
            }
        }

        private int Get(string key) => values.TryGetValue(key, out int value) ? value : 0;

        private void Set(string key, int value, [CallerMemberName] string property = null)
        {
            if (value < 0 || !values.TryGetValue(key, out int old) || old == value) return;
            values[key] = value;
            edited[key] = DateTime.UtcNow;
            link?.Set(key, value);
            Raise(property);
            if (key == "idle") Raise(nameof(IdleUsesColor));
        }

        // Numeração do PROTOCOLO.md: borboletas, botões, cliques dos encoders e o giro deles
        private void BuildButtons(int total, int encoders)
        {
            if (Buttons.Count == total) return;
            Buttons.Clear();
            int turns = total - 2 * encoders, clicks = turns - encoders;
            HasPicture = total == Spots.Length && encoders == DrawnEncoders;
            for (int i = 0; i < total; i++)
            {
                string label =
                    i == 0 ? "Marcha +" :
                    i == 1 ? "Marcha −" :
                    i < clicks ? "Botão" :
                    i < turns ? $"Enc. {i - clicks + 1} clique" :
                    $"Enc. {(i - turns) / 2 + 1} {((i - turns) % 2 == 0 ? "↺" : "↻")}";
                var spot = HasPicture ? Spots[i] : default;
                Buttons.Add(new ButtonLamp { Number = i + 1, Name = label, X = spot.X, Y = spot.Y, Mark = spot.Mark });
            }
        }

        private void Raise(string property) => PropertyChanged?.Invoke(this, new PropertyChangedEventArgs(property));

        private void RaiseAll() => Raise(string.Empty);
    }
}
