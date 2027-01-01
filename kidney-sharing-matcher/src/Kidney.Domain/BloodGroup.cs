namespace Kidney.Domain;

public enum BloodGroup
{
    O,
    A,
    B,
    AB,
}

public static class BloodGroups
{
    /// <summary>A donor may give to a recipient who already carries every ABO antigen the donor has.</summary>
    public static bool CanGiveTo(this BloodGroup donor, BloodGroup recipient) =>
        (Antigens(donor) & ~Antigens(recipient)) == 0;

    private static int Antigens(BloodGroup group) => group switch
    {
        BloodGroup.O => 0b00,
        BloodGroup.A => 0b01,
        BloodGroup.B => 0b10,
        BloodGroup.AB => 0b11,
        _ => throw new ArgumentOutOfRangeException(nameof(group)),
    };
}
