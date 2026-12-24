using System;
using System.IO;
using System.Linq;
using System.Threading;
using HidSharp;

namespace OnTrackAro
{
    /// <summary>Um arquivo de firmware do aro, já conferido. O cabeçalho está no src/image.h.</summary>
    public sealed class RimFirmware
    {
        private const int SizeAt = 0x1C, CrcAt = 0x20, MagicAt = 0x24, VersionAt = 0x28;
        private const uint Magic = 0x3141544F; // "OTA1"

        public byte[] Image { get; }
        public Version Version { get; }

        private RimFirmware(byte[] image, uint version)
        {
            Image = image;
            Version = ToVersion(version);
        }

        public static Version ToVersion(uint packed) =>
            new Version((int)(packed >> 16), (int)(packed >> 8 & 255), (int)(packed & 255));

        /// <summary>Devolve null se não for um firmware inteiro deste aro.</summary>
        public static RimFirmware Parse(byte[] image)
        {
            if (image == null || image.Length <= VersionAt + 4 || image.Length % 4 != 0) return null;
            if (BitConverter.ToUInt32(image, MagicAt) != Magic) return null;
            if (BitConverter.ToUInt32(image, SizeAt) != image.Length) return null;
            if (BitConverter.ToUInt32(image, CrcAt) != Crc(image)) return null;
            return new RimFirmware(image, BitConverter.ToUInt32(image, VersionAt));
        }

        /// <summary>O firmware que veio dentro desta aba, ou null se ela foi compilada sem ele.</summary>
        public static RimFirmware Bundled()
        {
            using (var from = typeof(RimFirmware).Assembly.GetManifestResourceStream("aro.bin"))
            {
                if (from == null) return null;
                var copy = new MemoryStream();
                from.CopyTo(copy);
                return Parse(copy.ToArray());
            }
        }

        // CRC-32 (o do zip) de tudo, menos do campo dele
        private static uint Crc(byte[] image)
        {
            uint crc = 0xFFFFFFFF;
            for (int i = 0; i < image.Length; i++)
            {
                if (i >= CrcAt && i < CrcAt + 4) continue;
                crc ^= image[i];
                for (int bit = 0; bit < 8; bit++) crc = (crc & 1) != 0 ? crc >> 1 ^ 0xEDB88320 : crc >> 1;
            }
            return ~crc;
        }
    }

    public sealed class RimUpdateException : Exception
    {
        public RimUpdateException(string message) : base(message) { }
    }

    /// <summary>Grava um firmware no aro que está no modo de atualização (PROTOCOLO.md, "Atualização").</summary>
    public static class RimUpdater
    {
        private const int Vid = 0xF055, Pid = 0xA521;
        private const byte ReportId = 1;
        private const byte CmdStart = 2, CmdData = 3, CmdFinish = 4, CmdRun = 5;
        private const byte Ok = 0, OutOfOrder = 2;
        private const int ReportSize = 64, DataSize = 56, WaitMs = 8000, AnswerMs = 2000;

        private static HidDevice Find() => DeviceList.Local.GetHidDevices(Vid, Pid).FirstOrDefault();

        /// <summary>Há um aro esperando um firmware?</summary>
        public static bool Waiting => Find() != null;

        /// <summary>Espera o aro aparecer no modo de atualização e grava. Demora alguns segundos: chame de outra thread.</summary>
        public static void Write(RimFirmware firmware, Action<int> progress)
        {
            try
            {
                using (var to = Open())
                {
                    var image = firmware.Image;
                    Check(Ask(to, CmdStart, BitConverter.GetBytes(image.Length)));
                    int at = 0;
                    while (at < image.Length)
                    {
                        int count = Math.Min(DataSize, image.Length - at);
                        var body = new byte[5 + count];
                        BitConverter.GetBytes(at).CopyTo(body, 0);
                        body[4] = (byte)count;
                        Array.Copy(image, at, body, 5, count);
                        var answer = Ask(to, CmdData, body);
                        if (answer.Status != OutOfOrder) Check(answer); // fora de ordem: continua de onde o aro disser
                        at = answer.Next;
                        progress(at * 100 / image.Length);
                    }
                    Check(Ask(to, CmdFinish));
                    Check(Ask(to, CmdRun));
                }
            }
            catch (Exception e) when (!(e is RimUpdateException))
            {
                // qualquer outro erro é da USB, e não pode derrubar o SimHub
                throw new RimUpdateException("a conexão com o aro caiu no meio");
            }
        }

        private static HidStream Open()
        {
            int start = Environment.TickCount;
            while (true)
            {
                var device = Find();
                if (device != null && device.TryOpen(out HidStream stream))
                {
                    stream.ReadTimeout = stream.WriteTimeout = AnswerMs;
                    return stream;
                }
                if (Environment.TickCount - start > WaitMs)
                    throw new RimUpdateException("o aro não apareceu no modo de atualização");
                Thread.Sleep(100);
            }
        }

        private struct Answer
        {
            public byte Status;
            public int Next;
        }

        private static Answer Ask(HidStream to, byte command, byte[] body = null)
        {
            var report = new byte[ReportSize];
            report[0] = ReportId;
            report[1] = command;
            body?.CopyTo(report, 2);
            to.Write(report);
            while (true)
            {
                var answer = to.Read();
                if (answer.Length >= 21 && answer[1] == command)
                    return new Answer { Status = answer[2], Next = BitConverter.ToInt32(answer, 5) };
            }
        }

        private static void Check(Answer answer)
        {
            if (answer.Status == Ok) return;
            throw new RimUpdateException(
                answer.Status == 3 ? "o aro não reconheceu o firmware" :
                answer.Status == 4 ? "a memória do aro não gravou" :
                $"o aro recusou (código {answer.Status})");
        }
    }
}
