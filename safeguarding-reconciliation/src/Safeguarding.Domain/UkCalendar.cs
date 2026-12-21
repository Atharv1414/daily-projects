namespace Safeguarding.Domain;

/// <summary>
/// Working days in England and Wales. Reconciliations run on these days, and the age of a break is counted in them:
/// a payment missing since Maundy Thursday is one day old on Easter Tuesday, not five.
/// One-off holidays (a coronation, a state funeral) are passed in because no rule can predict them.
/// </summary>
public sealed class UkCalendar(IEnumerable<DateOnly>? extraHolidays = null)
{
    private readonly HashSet<DateOnly> _extra = [.. extraHolidays ?? []];
    private readonly Dictionary<int, HashSet<DateOnly>> _years = [];
    private readonly Lock _gate = new();

    public bool IsWorkingDay(DateOnly day) =>
        day.DayOfWeek is not (DayOfWeek.Saturday or DayOfWeek.Sunday)
        && !_extra.Contains(day)
        && !HolidaysIn(day.Year).Contains(day);

    public DateOnly Next(DateOnly day)
    {
        do
        {
            day = day.AddDays(1);
        }
        while (!IsWorkingDay(day));
        return day;
    }

    /// <summary>Working days after <paramref name="from"/> up to and including <paramref name="to"/>.</summary>
    public int WorkingDaysBetween(DateOnly from, DateOnly to)
    {
        var count = 0;
        for (var day = from.AddDays(1); day <= to; day = day.AddDays(1))
        {
            if (IsWorkingDay(day))
            {
                count++;
            }
        }
        return count;
    }

    public IReadOnlyCollection<DateOnly> HolidaysIn(int year)
    {
        lock (_gate)
        {
            if (!_years.TryGetValue(year, out var days))
            {
                _years[year] = days = Compute(year);
            }
            return days;
        }
    }

    private static HashSet<DateOnly> Compute(int year)
    {
        var easter = EasterSunday(year);
        var christmas = new DateOnly(year, 12, 25);
        var (firstSubstitute, secondSubstitute) = christmas.DayOfWeek switch
        {
            DayOfWeek.Friday => (christmas, new DateOnly(year, 12, 28)),
            DayOfWeek.Saturday => (new DateOnly(year, 12, 27), new DateOnly(year, 12, 28)),
            DayOfWeek.Sunday => (new DateOnly(year, 12, 27), new DateOnly(year, 12, 26)),
            _ => (christmas, christmas.AddDays(1)),
        };
        var newYear = new DateOnly(year, 1, 1);
        return
        [
            newYear.DayOfWeek switch
            {
                DayOfWeek.Saturday => newYear.AddDays(2),
                DayOfWeek.Sunday => newYear.AddDays(1),
                _ => newYear,
            },
            easter.AddDays(-2),
            easter.AddDays(1),
            FirstMonday(year, 5),
            LastMonday(year, 5),
            LastMonday(year, 8),
            firstSubstitute,
            secondSubstitute,
        ];
    }

    /// <summary>The anonymous Gregorian algorithm.</summary>
    public static DateOnly EasterSunday(int year)
    {
        var a = year % 19;
        var (b, c) = Math.DivRem(year, 100);
        var (d, e) = Math.DivRem(b, 4);
        var g = ((8 * b) + 13) / 25;
        var h = ((19 * a) + b - d - g + 15) % 30;
        var (i, k) = Math.DivRem(c, 4);
        var l = (32 + (2 * e) + (2 * i) - h - k) % 7;
        var m = (a + (11 * h) + (22 * l)) / 451;
        var (month, day) = Math.DivRem(h + l - (7 * m) + 114, 31);
        return new DateOnly(year, month, day + 1);
    }

    private static DateOnly FirstMonday(int year, int month)
    {
        var day = new DateOnly(year, month, 1);
        return day.AddDays((8 - (int)day.DayOfWeek) % 7);
    }

    private static DateOnly LastMonday(int year, int month)
    {
        var day = new DateOnly(year, month, 1).AddMonths(1).AddDays(-1);
        return day.AddDays(-(((int)day.DayOfWeek + 6) % 7));
    }
}
