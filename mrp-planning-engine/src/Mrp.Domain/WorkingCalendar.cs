using System.Collections.Concurrent;

namespace Mrp.Domain;

/// <summary>
/// Factory working days: Monday to Friday, minus England and Wales bank holidays (worked out from the
/// rules, so any year works) and any extra shutdown days such as the Christmas close-down.
/// Lead times are counted in working days, so a 5-day lead time released on a Friday before a bank
/// holiday Monday arrives on the Monday after next, not the Friday.
/// </summary>
public sealed class WorkingCalendar
{
    private readonly HashSet<DateOnly> _closed;
    private readonly ConcurrentDictionary<int, HashSet<DateOnly>> _holidayCache = new();

    public WorkingCalendar(IEnumerable<DateOnly>? shutdownDays = null)
    {
        _closed = shutdownDays is null ? [] : [.. shutdownDays];
    }

    public static WorkingCalendar Default { get; } = new();

    public bool IsWorkingDay(DateOnly date) =>
        date.DayOfWeek is not (DayOfWeek.Saturday or DayOfWeek.Sunday) && !_closed.Contains(date) && !Holidays(date.Year).Contains(date);

    /// <summary>The date <paramref name="days"/> working days before <paramref name="date"/>; 0 rolls back to a working day.</summary>
    public DateOnly SubtractWorkingDays(DateOnly date, int days)
    {
        ArgumentOutOfRangeException.ThrowIfNegative(days);
        var current = date;
        while (!IsWorkingDay(current))
        {
            current = current.AddDays(-1);
        }

        for (var i = 0; i < days; i++)
        {
            do
            {
                current = current.AddDays(-1);
            }
            while (!IsWorkingDay(current));
        }

        return current;
    }

    /// <summary>The date <paramref name="days"/> working days after <paramref name="date"/>; 0 rolls forward to a working day.</summary>
    public DateOnly AddWorkingDays(DateOnly date, int days)
    {
        ArgumentOutOfRangeException.ThrowIfNegative(days);
        var current = date;
        while (!IsWorkingDay(current))
        {
            current = current.AddDays(1);
        }

        for (var i = 0; i < days; i++)
        {
            do
            {
                current = current.AddDays(1);
            }
            while (!IsWorkingDay(current));
        }

        return current;
    }

    /// <summary>First working day on or after a date: when a weekly bucket's receipts are due.</summary>
    public DateOnly FirstWorkingDayFrom(DateOnly date) => AddWorkingDays(date, 0);

    public int WorkingDaysBetween(DateOnly fromInclusive, DateOnly toExclusive)
    {
        var count = 0;
        for (var d = fromInclusive; d < toExclusive; d = d.AddDays(1))
        {
            if (IsWorkingDay(d))
            {
                count++;
            }
        }

        return count;
    }

    /// <summary>England and Wales bank holidays, with weekend substitutes.</summary>
    public IReadOnlySet<DateOnly> Holidays(int year)
    {
        if (_holidayCache.TryGetValue(year, out var cached))
        {
            return cached;
        }

        var easter = EasterSunday(year);
        var days = new HashSet<DateOnly>
        {
            SubstituteForward(new DateOnly(year, 1, 1)),
            easter.AddDays(-2),
            easter.AddDays(1),
            FirstMonday(year, 5),
            LastMonday(year, 5),
            LastMonday(year, 8),
        };

        // Christmas and Boxing Day: a weekend day moves to the next weekday not already a holiday.
        var christmas = new DateOnly(year, 12, 25);
        var boxing = new DateOnly(year, 12, 26);
        var christmasObserved = SubstituteForward(christmas);
        days.Add(christmasObserved);
        var boxingObserved = SubstituteForward(boxing);
        while (boxingObserved <= christmasObserved)
        {
            boxingObserved = SubstituteForward(boxingObserved.AddDays(1));
        }

        days.Add(boxingObserved);
        return _holidayCache.GetOrAdd(year, days);
    }

    /// <summary>Anonymous Gregorian algorithm (Meeus/Jones/Butcher).</summary>
    public static DateOnly EasterSunday(int year)
    {
        var a = year % 19;
        var b = year / 100;
        var c = year % 100;
        var d = b / 4;
        var e = b % 4;
        var f = (b + 8) / 25;
        var g = (b - f + 1) / 3;
        var h = ((19 * a) + b - d - g + 15) % 30;
        var i = c / 4;
        var k = c % 4;
        var l = (32 + (2 * e) + (2 * i) - h - k) % 7;
        var m = (a + (11 * h) + (22 * l)) / 451;
        var month = (h + l - (7 * m) + 114) / 31;
        var day = ((h + l - (7 * m) + 114) % 31) + 1;
        return new DateOnly(year, month, day);
    }

    private static DateOnly SubstituteForward(DateOnly date) => date.DayOfWeek switch
    {
        DayOfWeek.Saturday => date.AddDays(2),
        DayOfWeek.Sunday => date.AddDays(1),
        _ => date,
    };

    private static DateOnly FirstMonday(int year, int month)
    {
        var d = new DateOnly(year, month, 1);
        while (d.DayOfWeek != DayOfWeek.Monday)
        {
            d = d.AddDays(1);
        }

        return d;
    }

    private static DateOnly LastMonday(int year, int month)
    {
        var d = new DateOnly(year, month, DateTime.DaysInMonth(year, month));
        while (d.DayOfWeek != DayOfWeek.Monday)
        {
            d = d.AddDays(-1);
        }

        return d;
    }
}
