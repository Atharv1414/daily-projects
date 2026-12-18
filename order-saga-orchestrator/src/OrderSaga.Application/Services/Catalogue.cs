using OrderSaga.Application.Persistence;

namespace OrderSaga.Application.Services;

public sealed record Product(string Sku, string Name, long PricePence, int Stock);

/// <summary>The demo shop: Larkspur Home, a fictional UK homeware retailer. A few lines are deliberately scarce.</summary>
public static class Catalogue
{
    public static IReadOnlyList<Product> Products { get; } =
    [
        new("LH-MUG-STONE", "Stoneware mug, oat glaze", 1_200, 7_200),
        new("LH-MUG-SET4", "Set of four mugs, mixed glazes", 4_200, 2_160),
        new("LH-BOWL-PASTA", "Wide pasta bowl", 1_650, 4_680),
        new("LH-PLATE-DIN", "Dinner plate, speckled", 1_400, 5_400),
        new("LH-TEAPOT", "Six-cup teapot", 3_800, 1_080),
        new("LH-LINEN-TT", "Linen tea towel pair", 1_800, 6_300),
        new("LH-LINEN-CLOTH", "Linen tablecloth, 6-seater", 6_500, 810),
        new("LH-THROW-WOOL", "Lambswool throw, heather", 8_900, 720),
        new("LH-CUSHION-CORD", "Corduroy cushion, rust", 3_200, 2_700),
        new("LH-CANDLE-FIG", "Fig leaf candle, 220g", 2_400, 9_000),
        new("LH-LAMP-OAK", "Oak table lamp", 12_500, 450),
        new("LH-RUG-JUTE", "Jute rug, 160 x 230", 18_900, 72),
        new("LH-MIRROR-ARCH", "Arched wall mirror", 14_500, 48),
        new("LH-VASE-TALL", "Tall ribbed vase", 2_900, 3_240),
        new("LH-BASKET-LOG", "Seagrass log basket", 4_500, 1_260),
        new("LH-CHAIR-WINDSOR", "Windsor dining chair", 22_000, 36),
        new("LH-SHELF-WALL", "Floating oak shelf, 90cm", 7_500, 540),
        new("LH-TOWEL-BATH", "Waffle bath towel", 2_600, 3_960),
        new("LH-DUVET-LINEN", "Linen duvet cover, double", 11_000, 630),
        new("LH-CLOCK-WALL", "Station wall clock", 5_500, 18),
    ];

    /// <summary>Inserts products and opening stock if the tables are empty. Safe to call on every start-up.</summary>
    public static async Task SeedAsync(Database database, CancellationToken ct = default)
    {
        ArgumentNullException.ThrowIfNull(database);
        await using var connection = await database.OpenAsync(ct);
        await using var tx = connection.BeginTransaction();
        foreach (var p in Products)
        {
            await using var cmd = connection.CreateCommand();
            cmd.Transaction = tx;
            cmd.CommandText = """
                INSERT INTO products (sku, name, price_pence) VALUES ($s, $n, $p) ON CONFLICT (sku) DO NOTHING;
                INSERT INTO stock (sku, opening, on_hand, reserved) VALUES ($s, $q, $q, 0) ON CONFLICT (sku) DO NOTHING;
                """;
            cmd.Parameters.AddWithValue("$s", p.Sku);
            cmd.Parameters.AddWithValue("$n", p.Name);
            cmd.Parameters.AddWithValue("$p", p.PricePence);
            cmd.Parameters.AddWithValue("$q", p.Stock);
            await cmd.ExecuteNonQueryAsync(ct);
        }

        await tx.CommitAsync(ct);
    }
}
