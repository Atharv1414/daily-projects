namespace Kidney.Domain;

public sealed record Donor(BloodGroup Blood, AntigenSet Tissue, int Age);

/// <param name="Antibodies">Antigens this person would reject at once.</param>
/// <param name="Sensitisation">Percentage of a reference donor population ruled out by those antibodies.</param>
public sealed record Recipient(BloodGroup Blood, AntigenSet Tissue, AntigenSet Antibodies, int Sensitisation);

/// <summary>
/// One entry in a matching run. A pair has a donor and the recipient they came forward for. An altruistic
/// donor has no recipient: their own "place" in a cycle is someone on the national waiting list.
/// </summary>
public sealed record Participant(string Id, string Centre, Donor Donor, Recipient? Recipient, int PreviousRuns = 0)
{
    public bool IsAltruist => Recipient is null;
}
