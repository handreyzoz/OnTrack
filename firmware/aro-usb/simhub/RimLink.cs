using System;
using System.Collections.Generic;
using System.IO;
using System.Linq;
using System.Text;
using System.Threading;
using HidSharp;
using HidSharp.Reports;
using Newtonsoft.Json;
using Newtonsoft.Json.Linq;

namespace OnTrackAro
{
    /// <summary>
    /// Conversa com o aro pelo canal do OnTrack (PROTOCOLO.md). Procura, lê e reconecta numa thread própria,
    /// e os eventos saem dela. Nenhum método espera pelo USB.
    /// </summary>
    public sealed class RimLink : IDisposable
    {
        private const int Vid = 0xF055, Pid = 0xA520;
        private const uint AppUsage = 0xFF010001; // página 0xFF01, uso 0x01
        private const byte ReportId = 1;
        private const int ReportSize = 64, ChunkSize = 62, MaxLine = 1024;
        private const int SilenceMs = 7000;    // o aro manda o estado a cada 5 s; passou disso, ele travou
        private const int RetryMs = 1000;
        private const int SendPeriodMs = 100;  // arrastar um controle vira no máximo 10 mensagens por segundo
        private const int GamePeriodMs = 5000; // o aro esquece o aviso de jogo depois de 12 s

        private readonly object gate = new object();
        private readonly object sendGate = new object();
        private readonly Dictionary<string, int> pendingSets = new Dictionary<string, int>();
        private readonly List<string> pendingLines = new List<string>();
        private readonly ManualResetEvent stop = new ManualResetEvent(false);
        private readonly Thread reader;
        private readonly Timer sender;
        private HidStream stream;
        private bool? game, sentGame;
        private int gameSentAt;

        /// <summary>Uma mensagem inteira do aro.</summary>
        public event Action<JObject> Message;
        public event Action<bool> ConnectionChanged;
        /// <summary>Há um aro esperando um firmware novo, em vez de um aro funcionando.</summary>
        public event Action<bool> UpdateModeChanged;

        public RimLink()
        {
            reader = new Thread(Run) { IsBackground = true, Name = "OnTrack Aro" };
            sender = new Timer(_ => SendPending(), null, Timeout.Infinite, Timeout.Infinite);
        }

        /// <summary>Começa a procurar o aro. Assine os eventos antes.</summary>
        public void Start()
        {
            reader.Start();
            sender.Change(SendPeriodMs, SendPeriodMs);
        }

        /// <summary>Muda um ajuste. Mudanças seguidas do mesmo ajuste viram uma só.</summary>
        public void Set(string key, int value)
        {
            lock (gate)
                if (stream != null) pendingSets[key] = value;
        }

        public void TestLeds()
        {
            lock (gate)
                if (stream != null) pendingLines.Add("{\"test\":\"leds\"}");
        }

        /// <summary>Pede para o aro reiniciar no modo de atualização.</summary>
        public void RequestUpdate()
        {
            lock (gate)
                if (stream != null) pendingLines.Add("{\"update\":1}");
        }

        /// <summary>Avisa se há jogo rodando. Pode ser chamado a cada quadro.</summary>
        public void SetGame(bool running)
        {
            lock (gate) game = running;
        }

        public void Dispose()
        {
            stop.Set();
            sender.Dispose();
            lock (gate) stream?.Close(); // solta a leitura que estiver esperando
            if (reader.IsAlive && reader != Thread.CurrentThread) reader.Join(2000);
        }

        private static bool IsUsbError(Exception e) =>
            e is IOException || e is TimeoutException || e is ObjectDisposedException || e is UnauthorizedAccessException;

        private static HidStream Open()
        {
            foreach (var device in DeviceList.Local.GetHidDevices(Vid, Pid))
            {
                try
                {
                    var items = device.GetReportDescriptor().DeviceItems;
                    if (!items.Any(item => item.Usages.GetAllValues().Contains(AppUsage))) continue;
                    if (!device.TryOpen(out HidStream opened)) continue;
                    opened.ReadTimeout = SilenceMs;
                    opened.WriteTimeout = 500;
                    return opened;
                }
                catch (Exception e) when (IsUsbError(e) || e is NotSupportedException)
                {
                    // saiu do USB enquanto era lido: tenta de novo na próxima volta
                }
            }
            return null;
        }

        private void Run()
        {
            bool updateMode = false;
            while (!stop.WaitOne(0))
            {
                var opened = Open();
                bool waiting = opened == null && RimUpdater.Waiting;
                if (waiting != updateMode) UpdateModeChanged?.Invoke(updateMode = waiting);
                if (opened == null)
                {
                    stop.WaitOne(RetryMs);
                    continue;
                }
                lock (gate)
                {
                    pendingSets.Clear();
                    pendingLines.Clear();
                    pendingLines.AddRange(new[] { "{\"get\":\"info\"}", "{\"get\":\"config\"}", "{\"get\":\"state\"}" });
                    sentGame = null;
                    stream = opened;
                }
                ConnectionChanged?.Invoke(true);
                try
                {
                    ReadLines(opened);
                }
                catch (Exception e) when (IsUsbError(e))
                {
                    // o aro saiu do USB, ou Dispose fechou o canal
                }
                lock (gate) stream = null;
                opened.Dispose();
                ConnectionChanged?.Invoke(false);
            }
        }

        private void ReadLines(HidStream from)
        {
            var line = new List<byte>();
            while (!stop.WaitOne(0))
            {
                var report = from.Read();
                if (report.Length < 2 || report[0] != ReportId) continue;
                foreach (var b in report.Skip(2).Take(report[1]))
                {
                    if (b != '\n')
                    {
                        if (line.Count < MaxLine) line.Add(b);
                        continue;
                    }
                    var text = Encoding.UTF8.GetString(line.ToArray());
                    line.Clear();
                    JObject message;
                    try
                    {
                        message = JObject.Parse(text);
                    }
                    catch (JsonException)
                    {
                        continue; // linha cortada: o aro já estava mandando quando o canal abriu
                    }
                    Message?.Invoke(message);
                }
            }
        }

        private void SendPending()
        {
            if (!Monitor.TryEnter(sendGate)) return; // o envio anterior ainda não acabou
            try
            {
                HidStream to;
                string text;
                lock (gate)
                {
                    to = stream;
                    if (to == null) return;
                    if (game is bool running && (sentGame != running || Environment.TickCount - gameSentAt >= GamePeriodMs))
                    {
                        pendingLines.Add(running ? "{\"game\":1}" : "{\"game\":0}");
                        sentGame = running;
                        gameSentAt = Environment.TickCount;
                    }
                    if (pendingSets.Count > 0)
                    {
                        var set = new JObject(new JProperty("set", JObject.FromObject(pendingSets)));
                        pendingLines.Add(set.ToString(Formatting.None));
                        pendingSets.Clear();
                    }
                    if (pendingLines.Count == 0) return;
                    text = string.Join("\n", pendingLines) + "\n";
                    pendingLines.Clear();
                }
                var data = Encoding.UTF8.GetBytes(text);
                try
                {
                    for (int at = 0; at < data.Length; at += ChunkSize)
                    {
                        var report = new byte[ReportSize];
                        int count = Math.Min(ChunkSize, data.Length - at);
                        report[0] = ReportId;
                        report[1] = (byte)count;
                        Array.Copy(data, at, report, 2, count);
                        to.Write(report);
                    }
                }
                catch (Exception e) when (IsUsbError(e))
                {
                    to.Close(); // a thread de leitura percebe e reconecta
                }
            }
            finally
            {
                Monitor.Exit(sendGate);
            }
        }
    }
}
