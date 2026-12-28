using Quayside.Gate;

namespace Quayside.Tests;

public class GateBookTests
{
    private static readonly DateTimeOffset Now = new(2027, 1, 4, 6, 0, 0, TimeSpan.Zero);
    private static readonly DateTimeOffset Nine = Now.AddHours(3);
    private static readonly DateTimeOffset Tomorrow = Now.AddHours(27);

    private readonly GateBook _book = new();
    private int _keys;

    public GateBookTests()
    {
        _book.Apply(new SetCapacity(Now, Nine, 5));
        _book.Apply(new SetCapacity(Now, Tomorrow, 2));
    }

    private static string Box(int serial) => ContainerNumber.Create("TSTU", serial);

    private GateResult Book(int box, DateTimeOffset? slot = null, string haulier = "Marram", string? key = null, DateTimeOffset? at = null) =>
        _book.Apply(new Book(at ?? Now, haulier, key ?? $"k{++_keys}", Box(box), "AB12 CDE", slot ?? Tomorrow));

    [Theory]
    [InlineData("CSQU3054383", true)] // the example in the standard
    [InlineData("CSQU3054384", false)]
    [InlineData("CSQU3045383", false)] // two digits swapped
    [InlineData("CSQA3054383", false)]
    [InlineData("csqu3054383", false)]
    [InlineData("CSQU305438", false)]
    [InlineData(null, false)]
    public void ContainerNumber_ChecksTheLastDigit(string? number, bool valid) => Assert.Equal(valid, ContainerNumber.IsValid(number));

    [Fact]
    public void Book_RoomLeft_IsAccepted()
    {
        GateResult result = Book(1);
        Assert.True(result.Ok);
        Assert.Equal(1, _book.Slot(Tomorrow)!.Booked);
    }

    [Fact]
    public void Book_SlotIsFull_IsRefused()
    {
        Book(1);
        Book(2, haulier: "Dunlin");
        Assert.Equal(Outcome.SlotFull, Book(3, haulier: "Teal").Outcome);
    }

    [Fact]
    public void Book_OneHaulierTakesTooMuch_IsRefusedButOthersAreNot()
    {
        Assert.True(Book(1, Nine).Ok);
        Assert.True(Book(2, Nine).Ok);
        Assert.Equal(Outcome.ShareReached, Book(3, Nine).Outcome);
        Assert.True(Book(3, Nine, "Dunlin").Ok);
    }

    [Fact]
    public void Book_SameContainerTwice_TellsOnlyTheOwnerWhich()
    {
        Book(1);
        GateResult own = Book(1, Nine);
        GateResult other = Book(1, Nine, "Dunlin");
        Assert.Equal((Outcome.ContainerAlreadyBooked, 1L), (own.Outcome, own.Booking!.Id));
        Assert.Equal((Outcome.ContainerAlreadyBooked, null), (other.Outcome, other.Booking));
    }

    [Theory]
    [InlineData(-1, Outcome.SlotStarted)]
    [InlineData(500, Outcome.NoSuchSlot)]
    public void Book_WrongHour_IsRefused(int hours, Outcome expected)
    {
        _book.Apply(new SetCapacity(Now, Now.AddHours(-1), 5));
        Assert.Equal(expected, Book(1, Now.AddHours(hours)).Outcome);
    }

    [Fact]
    public void RepeatedRequest_GetsTheFirstAnswerAndChangesNothing()
    {
        GateResult first = Book(1, key: "same");
        GateResult again = Book(1, key: "same", at: Now.AddMinutes(2));
        Assert.Equal(first, again);
        Assert.Equal(1, _book.Slot(Tomorrow)!.Booked);
    }

    [Fact]
    public void RepeatedRefusal_StaysARefusalEvenIfRoomAppears()
    {
        Book(1);
        Book(2, haulier: "Dunlin");
        Assert.Equal(Outcome.SlotFull, Book(3, haulier: "Teal", key: "t").Outcome);
        _book.Apply(new SetCapacity(Now, Tomorrow, 9));
        Assert.Equal(Outcome.SlotFull, Book(3, haulier: "Teal", key: "t").Outcome);
        Assert.True(Book(3, haulier: "Teal", key: "t2").Ok);
    }

    [Fact]
    public void KeyUsedForSomethingElse_IsRefusedAndKeysAreSeparatePerHaulier()
    {
        Book(1, key: "k");
        Assert.Equal(Outcome.KeyReused, Book(2, key: "k").Outcome);
        Assert.True(Book(2, haulier: "Dunlin", key: "k").Ok);
    }

    [Fact]
    public void Move_NewSlotIsFull_KeepsTheOldPlace()
    {
        Book(1);
        Book(2, haulier: "Dunlin");
        long id = Book(3, Nine, "Teal").Booking!.Id;
        Assert.Equal(Outcome.SlotFull, _book.Apply(new Move(Now, "Teal", "m", id, Tomorrow)).Outcome);
        Assert.Equal(Nine, _book.Find(id)!.Slot);
        Assert.Equal(1, _book.Slot(Nine)!.Booked);
    }

    [Fact]
    public void Move_RoomInTheNewSlot_FreesTheOldOne()
    {
        long id = Book(1).Booking!.Id;
        Assert.True(_book.Apply(new Move(Now, "Marram", "m", id, Nine)).Ok);
        Assert.Equal((0, 1), (_book.Slot(Tomorrow)!.Booked, _book.Slot(Nine)!.Booked));
    }

    [Fact]
    public void SomebodyElsesBooking_LooksLikeItDoesNotExist()
    {
        long id = Book(1).Booking!.Id;
        Assert.Equal(new GateResult(Outcome.NoSuchBooking), _book.Apply(new Cancel(Now, "Dunlin", "c", id)));
    }

    [Theory]
    [InlineData(1, 1_500)]
    [InlineData(5, 0)]
    public void Cancel_ChargesOnlyWhenItIsLate(int hoursBefore, int pence)
    {
        long id = Book(1).Booking!.Id;
        GateResult result = _book.Apply(new Cancel(Tomorrow.AddHours(-hoursBefore), "Marram", "c", id));
        Assert.Equal((BookingStatus.Cancelled, pence), (result.Booking!.Status, result.Booking.FeePence));
        Assert.Equal(0, _book.Slot(Tomorrow)!.Booked);
    }

    [Theory]
    [InlineData(-31, Outcome.TooEarly)]
    [InlineData(-30, Outcome.Ok)]
    [InlineData(90, Outcome.Ok)]
    [InlineData(91, Outcome.TooLate)]
    public void Arrive_IsAllowedWithinTheGracePeriod(int minutes, Outcome expected)
    {
        long id = Book(1, Nine).Booking!.Id;
        Assert.Equal(expected, _book.Apply(new Arrive(Nine.AddMinutes(minutes), id)).Outcome);
    }

    [Fact]
    public void Arrive_PlateReadTwice_IsFine()
    {
        long id = Book(1, Nine).Booking!.Id;
        _book.Apply(new Arrive(Nine, id));
        Assert.True(_book.Apply(new Arrive(Nine.AddMinutes(1), id)).Ok);
        Assert.Equal(1, _book.Slot(Nine)!.Booked);
    }

    [Fact]
    public void CloseDay_ChargesMissedLorriesOnceAndForgetsOldBookings()
    {
        long id = Book(1, Nine).Booking!.Id;
        _book.Apply(new CloseDay(Nine.AddHours(2)));
        _book.Apply(new CloseDay(Nine.AddHours(3)));
        Assert.Equal((BookingStatus.Missed, 4_000), (_book.Find(id)!.Status, _book.Find(id)!.FeePence));
        _book.Apply(new CloseDay(Nine.AddDays(20)));
        Assert.Null(_book.Find(id));
        Assert.Null(_book.Slot(Nine));
    }

    [Fact]
    public void Clock_NewLeaderIsBehind_TimeDoesNotGoBack()
    {
        _book.Apply(new CloseDay(Nine.AddMinutes(1)));
        Assert.Equal(Outcome.SlotStarted, Book(1, Nine, at: Now).Outcome);
    }

    [Fact]
    public void Capacity_ReducedBelowTheBookings_ThrowsNobodyOut()
    {
        Book(1);
        Book(2, haulier: "Dunlin");
        _book.Apply(new SetCapacity(Now, Tomorrow, 1));
        SlotView slot = _book.Slot(Tomorrow)!;
        Assert.Equal((2, 0), (slot.Booked, slot.Free));
        Assert.Equal(Outcome.SlotFull, Book(3, haulier: "Teal").Outcome);
    }

    [Fact]
    public void Capacity_NotOnTheHour_IsRefused() =>
        Assert.Equal(Outcome.BadRequest, _book.Apply(new SetCapacity(Now, Nine.AddMinutes(5), 5)).Outcome);

    [Fact]
    public void Rules_ThatMakeNoSense_AreRefused() =>
        Assert.Equal(Outcome.BadRequest, _book.Apply(new SetRules(Now, new GateRules { LargestSharePercent = 0 })).Outcome);

    /// <summary>Random commands, with a snapshot taken and loaded at a random point on one of the two copies.</summary>
    [Theory]
    [InlineData(1)]
    [InlineData(2)]
    [InlineData(3)]
    [InlineData(4)]
    public void Snapshot_LoadedPartWay_BehavesLikeTheOriginal(int seed)
    {
        var random = new Random(seed);
        var original = new GateBook();
        var copy = new GateBook();
        int restart = random.Next(50, 350);
        for (int i = 0; i < 400; i++)
        {
            DateTimeOffset at = Now.AddMinutes(i * 10);
            DateTimeOffset slot = new DateTimeOffset(at.UtcDateTime.Date.AddHours(at.Hour + random.Next(5)), TimeSpan.Zero);
            string haulier = $"h{random.Next(3)}";
            string key = $"k{random.Next(400)}";
            long id = random.Next(1, 60);
            GateCommand command = random.Next(8) switch
            {
                0 => new SetCapacity(at, slot, random.Next(1, 6)),
                1 => new Cancel(at, haulier, key, id),
                2 => new Move(at, haulier, key, id, slot),
                3 => new Arrive(at, id),
                4 => new CloseDay(at),
                _ => new Book(at, haulier, key, Box(random.Next(80)), "AB12", slot),
            };
            byte[] bytes = GateJson.Encode(command);
            Assert.Equal(original.Apply(bytes), copy.Apply(bytes));
            if (i == restart)
            {
                byte[] saved = copy.Save();
                copy = new GateBook();
                copy.Load(saved);
            }

            Assert.All(original.Bookings.GroupBy(b => b.Container), g => Assert.True(g.Count(b => b.Status == BookingStatus.Booked) <= 1));
        }

        Assert.Equal(original.Digest(), copy.Digest());
        Assert.True(original.Bookings.Count() > 10);
    }
}
