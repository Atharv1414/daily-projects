using WardWatch.Domain;

namespace WardWatch.Tests;

public class News2Tests
{
    [Theory]
    [InlineData(8, 3)]
    [InlineData(9, 1)]
    [InlineData(11, 1)]
    [InlineData(12, 0)]
    [InlineData(20, 0)]
    [InlineData(21, 2)]
    [InlineData(24, 2)]
    [InlineData(25, 3)]
    public void RespirationRate_BandsMatchTheRcpChart(int rate, int points) => Assert.Equal(points, News2.RespirationRate(rate));

    [Theory]
    [InlineData(91, 3)]
    [InlineData(92, 2)]
    [InlineData(93, 2)]
    [InlineData(94, 1)]
    [InlineData(95, 1)]
    [InlineData(96, 0)]
    [InlineData(100, 0)]
    public void Spo2Scale1_Bands(int saturation, int points) => Assert.Equal(points, News2.Spo2(saturation, onOxygen: false, Spo2Scale.Scale1));

    [Theory]
    [InlineData(83, false, 3)]
    [InlineData(84, false, 2)]
    [InlineData(86, true, 1)]
    [InlineData(88, true, 0)]
    [InlineData(92, true, 0)]
    [InlineData(93, false, 0)]
    [InlineData(99, false, 0)]
    [InlineData(93, true, 1)]
    [InlineData(95, true, 2)]
    [InlineData(97, true, 3)]
    public void Spo2Scale2_HighReadingsOnlyScoreOnOxygen(int saturation, bool onOxygen, int points) =>
        Assert.Equal(points, News2.Spo2(saturation, onOxygen, Spo2Scale.Scale2));

    [Theory]
    [InlineData(90, 3)]
    [InlineData(91, 2)]
    [InlineData(100, 2)]
    [InlineData(101, 1)]
    [InlineData(110, 1)]
    [InlineData(111, 0)]
    [InlineData(219, 0)]
    [InlineData(220, 3)]
    public void SystolicBp_Bands(int systolic, int points) => Assert.Equal(points, News2.SystolicBp(systolic));

    [Theory]
    [InlineData(40, 3)]
    [InlineData(41, 1)]
    [InlineData(50, 1)]
    [InlineData(51, 0)]
    [InlineData(90, 0)]
    [InlineData(91, 1)]
    [InlineData(111, 2)]
    [InlineData(130, 2)]
    [InlineData(131, 3)]
    public void Pulse_Bands(int rate, int points) => Assert.Equal(points, News2.Pulse(rate));

    [Theory]
    [InlineData("35.0", 3)]
    [InlineData("35.1", 1)]
    [InlineData("36.0", 1)]
    [InlineData("36.1", 0)]
    [InlineData("38.0", 0)]
    [InlineData("38.1", 1)]
    [InlineData("39.0", 1)]
    [InlineData("39.1", 2)]
    public void Temperature_Bands(string celsius, int points) =>
        Assert.Equal(points, News2.Temperature(decimal.Parse(celsius, System.Globalization.CultureInfo.InvariantCulture)));

    [Fact]
    public void NormalSet_ScoresZero_LowRisk_TwelveHourly()
    {
        var score = News2.Score(Vitals.Normal, Spo2Scale.Scale1);
        Assert.Equal(0, score.Total);
        Assert.True(score.Complete);
        Assert.Equal(ClinicalRisk.Low, score.Risk);
        Assert.Equal(TimeSpan.FromHours(12), MonitoringPolicy.Rcp.IntervalFor(score));
    }

    [Fact]
    public void NewConfusion_IsASingleRed_LowMediumRisk_Hourly()
    {
        var score = News2.Score(Vitals.Normal with { Consciousness = Consciousness.NewConfusion }, Spo2Scale.Scale1);
        Assert.Equal(3, score.Total);
        Assert.True(score.SingleRed);
        Assert.Equal(ClinicalRisk.LowMedium, score.Risk);
        Assert.Equal(TimeSpan.FromHours(1), MonitoringPolicy.Rcp.IntervalFor(score));
    }

    [Fact]
    public void SupplementalOxygen_AddsTwo()
    {
        var air = News2.Score(Vitals.Normal, Spo2Scale.Scale1).Total;
        var oxygen = News2.Score(Vitals.Normal with { OnOxygen = true }, Spo2Scale.Scale1).Total;
        Assert.Equal(air + 2, oxygen);
    }

    [Theory]
    [InlineData(4, false, ClinicalRisk.Low)]
    [InlineData(4, true, ClinicalRisk.LowMedium)]
    [InlineData(5, false, ClinicalRisk.Medium)]
    [InlineData(6, true, ClinicalRisk.Medium)]
    [InlineData(7, false, ClinicalRisk.High)]
    public void RiskBands(int total, bool singleRed, ClinicalRisk expected) => Assert.Equal(expected, News2.RiskFor(total, singleRed));

    [Fact]
    public void SepticPicture_ScoresHigh()
    {
        var score = News2.Score(new Vitals(26, 92, false, 95, 125, Consciousness.Alert, 39.2m), Spo2Scale.Scale1);
        Assert.Equal(3 + 2 + 0 + 2 + 2 + 0 + 2, score.Total);
        Assert.Equal(ClinicalRisk.High, score.Risk);
    }

    [Fact]
    public void CopdPatientOnTarget_Scale2AvoidsAPermanentMediumAlert()
    {
        var copd = new Vitals(19, 90, true, 130, 80, Consciousness.Alert, 36.8m);
        Assert.Equal(ClinicalRisk.Medium, News2.Score(copd, Spo2Scale.Scale1).Risk);
        Assert.Equal(ClinicalRisk.Low, News2.Score(copd, Spo2Scale.Scale2).Risk);
    }

    [Fact]
    public void PartialSet_IsALowerBound_AndListsWhatIsMissing()
    {
        var score = News2.Score(new Vitals(26, null, null, 88, null, null, null), Spo2Scale.Scale1);
        Assert.False(score.Complete);
        Assert.Equal(6, score.Total);
        Assert.Equal(ClinicalRisk.Medium, score.Risk);
        Assert.Contains(Parameter.Pulse, score.Missing);
        Assert.Equal(6 + 3 + 2 + 3 + 3 + 3, score.UpperBound);
    }

    [Theory]
    [InlineData(0, 97, 120, 70, "36.8")]
    [InlineData(16, 101, 120, 70, "36.8")]
    [InlineData(16, 97, 120, 300, "36.8")]
    [InlineData(16, 97, 120, 70, "46.0")]
    [InlineData(16, 97, 120, 70, "36.85")]
    public void Validator_RejectsImplausibleValues(int rr, int spo2, int sbp, int pulse, string temp)
    {
        var v = new Vitals(rr, spo2, false, sbp, pulse, Consciousness.Alert, decimal.Parse(temp, System.Globalization.CultureInfo.InvariantCulture));
        Assert.NotEmpty(VitalsValidator.Validate(v));
    }

    [Fact]
    public void Validator_NeedsOxygenStatusWithSaturation()
    {
        var errors = VitalsValidator.Validate(Vitals.Normal with { OnOxygen = null });
        Assert.Contains(errors, e => e.Contains("onOxygen", StringComparison.Ordinal));
    }

    [Fact]
    public void Property_ScoreIsTheSumOfItsPartsAndNeverExceeds20()
    {
        var rng = new Random(42);
        for (var i = 0; i < 20_000; i++)
        {
            var v = new Vitals(rng.Next(1, 81), rng.Next(50, 101), rng.Next(2) == 0, rng.Next(40, 301), rng.Next(20, 251), (Consciousness)rng.Next(0, 5), 25m + (rng.Next(0, 201) / 10m));
            var scale = rng.Next(2) == 0 ? Spo2Scale.Scale1 : Spo2Scale.Scale2;
            var s = News2.Score(v, scale);
            Assert.Equal(s.Parts.Sum(p => p.Points), s.Total);
            Assert.InRange(s.Total, 0, 20);
            Assert.Equal(News2.RiskFor(s.Total, s.SingleRed), s.Risk);
        }
    }
}
