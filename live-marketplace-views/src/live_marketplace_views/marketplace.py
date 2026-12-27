"""Quayside, a fictional marketplace for makers: its tables and the figures it wants live."""

from __future__ import annotations

from live_marketplace_views.expressions import col, eq, if_null, ne
from live_marketplace_views.plan import Plan, count, highest, lowest, total
from live_marketplace_views.tables import Field, TableSchema

CATEGORIES = ("ceramics", "jewellery", "knitwear", "lighting", "prints", "toys", "woodwork")
REGIONS = ("London", "Midlands", "North", "Scotland", "South", "Wales")

TABLES = {
    table.name: table
    for table in (
        TableSchema(
            "sellers",
            (
                Field("seller_id", int),
                Field("seller_name", str),
                Field("region", str, choices=REGIONS),
                Field("commission_bp", int, minimum=0),
            ),
        ),
        TableSchema(
            "listings",
            (
                Field("listing_id", int),
                Field("seller_id", int),
                Field("title", str),
                Field("category", str, nullable=True, choices=CATEGORIES),
            ),
        ),
        TableSchema(
            "order_lines",
            (
                Field("line_id", int),
                Field("listing_id", int),
                Field("buyer_id", int),
                Field("ordered_on", str),
                Field("quantity", int, minimum=1),
                Field("unit_pence", int, minimum=0),
                Field("status", str, choices=("placed", "shipped", "cancelled")),
            ),
        ),
        TableSchema(
            "refunds",
            (
                Field("refund_id", int),
                Field("line_id", int),
                Field("refund_pence", int, minimum=1),
            ),
        ),
    )
}


def marketplace_views() -> dict[str, Plan]:
    sellers, listings, order_lines, refunds = (table.source() for table in TABLES.values())

    refunded_per_line = refunds.group_by("line_id", refunded=total("refund_pence"))
    # Every sale with its seller, its category and what is left of it after refunds. A refund that
    # arrives before its order waits in the join; one that arrives a year later finds the order.
    sales = (
        order_lines.where(ne(col("status"), "cancelled"))
        .join(listings, "listing_id")
        .join(sellers, "seller_id")
        .left_join(refunded_per_line, "line_id")
        .select(
            "line_id",
            "listing_id",
            "title",
            "category",
            "seller_id",
            "seller_name",
            "region",
            "buyer_id",
            "ordered_on",
            "commission_bp",
            gross=col("quantity") * col("unit_pence"),
            refunded=if_null(col("refunded"), 0),
            net=col("quantity") * col("unit_pence") - if_null(col("refunded"), 0),
        )
    )

    per_seller = sales.select(
        "seller_id",
        "seller_name",
        "gross",
        "refunded",
        "net",
        commission=col("net") * col("commission_bp") // 10_000,
    ).group_by(
        "seller_id",
        "seller_name",
        sales=count(),
        gross=total("gross"),
        refunded=total("refunded"),
        net=total("net"),
        commission=total("commission"),
    )
    scorecard = per_seller.select(
        "seller_id",
        "seller_name",
        "sales",
        "gross",
        "refunded",
        "net",
        "commission",
        refund_bp=col("refunded") * 10_000 // col("gross"),
    )

    return {
        "daily_sales": sales.group_by(
            "ordered_on",
            "region",
            sales=count(),
            gross=total("gross"),
            refunded=total("refunded"),
            net=total("net"),
        ),
        "seller_scorecard": scorecard,
        "refund_watchlist": scorecard.where((col("sales") >= 20) & (col("refund_bp") >= 800)),
        "category_leaders": sales.group_by(
            "category", "listing_id", "title", net=total("net"), sales=count()
        ).top(3, per=["category"], by={"net": "desc"}),
        "daily_buyers": sales.select("ordered_on", "buyer_id")
        .distinct()
        .group_by("ordered_on", buyers=count()),
        "category_prices": order_lines.join(listings, "listing_id").group_by(
            "category", cheapest=lowest("unit_pence"), dearest=highest("unit_pence")
        ),
        "sellers_without_sales": sellers.select("seller_id", "seller_name", "region")
        .left_join(per_seller.select("seller_id", "sales"), "seller_id")
        .where(eq(if_null(col("sales"), 0), 0))
        .select("seller_id", "seller_name", "region"),
    }
