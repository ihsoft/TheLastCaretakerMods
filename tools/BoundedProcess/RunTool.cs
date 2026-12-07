using System;
using System.IO;
using System.Linq;
using Voyage.Tools;

internal static class RunTool {
    public static int Main(string[] args) {
        try {
            var result = WindowsJobRunner.Run(args[4], args.Skip(5).ToArray(),
                Environment.CurrentDirectory, args[0], args[1],
                UInt64.Parse(args[2]) * 1024 * 1024, UInt32.Parse(args[3]));
            Console.WriteLine("{0} {1} {2}", result.ExitCode, result.ElapsedMilliseconds, result.PeakJobMemoryBytes);
            return result.TimedOut ? 124 : result.ExitCode == 0 ? 0 : 1;
        } catch (Exception error) {
            Console.Error.WriteLine(error);
            return 2;
        }
    }
}
