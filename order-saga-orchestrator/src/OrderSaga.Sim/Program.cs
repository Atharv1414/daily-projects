using System.Globalization;
using OrderSaga.Sim;

// sagasim [--orders N] [--workers W] [--seed S] [--unavailable R] [--lost R] [--crash R] [--cancel R]
var settings = new ChaosSettings();
for (var i = 0; i + 1 < args.Length; i += 2)
{
    var value = args[i + 1];
    settings = args[i] switch
    {
        "--orders" => settings with { Orders = int.Parse(value, CultureInfo.InvariantCulture) },
        "--workers" => settings with { Workers = int.Parse(value, CultureInfo.InvariantCulture) },
        "--seed" => settings with { Seed = int.Parse(value, CultureInfo.InvariantCulture) },
        "--unavailable" => settings with { UnavailableRate = double.Parse(value, CultureInfo.InvariantCulture) },
        "--lost" => settings with { LostReplyRate = double.Parse(value, CultureInfo.InvariantCulture) },
        "--crash" => settings with { CrashRate = double.Parse(value, CultureInfo.InvariantCulture) },
        "--cancel" => settings with { CancelRate = double.Parse(value, CultureInfo.InvariantCulture) },
        _ => throw new ArgumentException($"Unknown option {args[i]}"),
    };
}

var result = await ChaosRunner.RunAsync(settings, Console.Out);
Console.Write(Report.Render(result));
return result.Invariants.Holds ? 0 : 1;
