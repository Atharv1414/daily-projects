"""What volunteers wrote in the ledger, by part. Invented, like everything else here.

For each part: notes for a fix, for advice, and for something beyond us.
"""

NOTES: dict[tuple[str, str], tuple[tuple[str, ...], str, str]] = {
    ("toaster", "case"): (
        ("Two new screws and a rubber washer. No more rattle", "Side panel bent back and riveted"),
        "Rattle was a trapped crust. Shown how to open the tray",
        "Case has rusted through at the bottom. Not safe to use",
    ),
    ("toaster", "element"): (
        (
            "Wire had snapped at the terminal. Crimped it back on",
            "Cleaned a burnt joint, both sides glow now",
        ),
        "One side is meant to be cooler on this model. Showed the bagel button",
        "Element broken in the middle, no safe way to join it",
    ),
    ("toaster", "lever"): (
        (
            "Crumbs packed under the electromagnet. Brushed out and tested ten times",
            "Straightened the latch plate, holds first time now",
        ),
        "Only latches when plugged in, which is how it's meant to work",
        "Electromagnet burnt out, and nobody sells the part",
    ),
    ("toaster", "dial"): (
        (
            "Cleaned the timer track, browning is even again",
            "New capacitor in the timer. Medium means medium",
        ),
        "Dial counts minutes, not shades. Written on a sticky label",
        "Timer chip has failed and the board is potted in resin",
    ),
    ("toaster", "tray"): (
        (
            "Emptied about a loaf's worth of crumbs. Wiring checked, all fine",
            "Tray hammered flat, slides in again",
        ),
        "Needs emptying monthly. Shown where the tray is",
        "Crumbs had caught fire at some point. Insulation is gone",
    ),
    ("toaster", "lead"): (
        (
            "Fuse had gone. Found the frayed bit that blew it and cut it out",
            "New plug on a shorter lead",
        ),
        "The socket at home was off at the wall. We have all done it",
        "Lead is moulded in, and split where it enters the case",
    ),
    ("kettle", "lid"): (
        ("Glued the hinge pin, left it to cure on the windowsill", "Lid spring reset, clicks shut"),
        "Limescale on the rim. Sent home with citric acid",
        "Hinge has snapped off at the body",
    ),
    ("kettle", "switch"): (
        (
            "Descaled the steam pipe and it clicks off again",
            "Rocker had slipped off its pivot. Back on",
        ),
        "Overfilled, so the steam never reached the switch. Shown the line",
        "Steam switch is welded inside the handle",
    ),
    ("kettle", "window"): (
        ("Seal had only slipped. Reseated it, dry after three boils",),
        "Drips came from the spout when overfilled",
        "Leaks at the gauge, and there's no glue we would trust with boiling water",
    ),
    ("kettle", "element"): (
        ("A loose terminal underneath, not the element after all",),
        "Very scaled up. Try descaling before giving up on it",
        "Sealed element has gone. Nothing to undo and nothing to solder",
    ),
    ("kettle", "base"): (
        (
            "Contacts were bent flat. Lifted them and cleaned with spirit",
            "Re-tensioned the ring contact",
        ),
        "Base was wet. Dried it out and told them to wipe underneath",
        "Base contacts have melted",
    ),
    ("lamp", "shade"): (
        ("New shade ring from the spares drawer", "Crack patched from the inside with glass cloth"),
        "Bulb was too hot for this shade. Suggested a 4 watt LED",
        "Shade in eleven pieces, two of them missing",
    ),
    ("lamp", "holder"): (
        ("New bulb holder and a new cord grip", "Holder was arcing. Swapped for a brass one"),
        "Bulb was the wrong fitting. Written down the right one",
        "Metal case with no earth, and nowhere to fit one",
    ),
    ("lamp", "springs"): (
        (
            "Spring had jumped off its peg. Hooked it back and tightened the joints",
            "Matched a spring from the jar. Stands up straight",
        ),
        "Joint just needed tightening. Lent an Allen key to do it again",
        "Arm has sheared at the elbow",
    ),
    ("lamp", "switch"): (
        ("Replaced the inline switch, earth tested fine", "New push switch in the base"),
        "Switch is fine. It's on a timer plug at home",
        "Touch dimmer has failed and the makers have gone",
    ),
    ("lamp", "weight"): (
        ("New felt on the base so it stops scratching the desk", "Weight glued back in with epoxy"),
        "Stands fine with the arm the other way round",
        "Cast base has cracked in half",
    ),
    ("radio", "aerial"): (
        (
            "New aerial from the spares drawer, soldered on",
            "Broken wire at the foot of the aerial. One joint",
        ),
        "Poor signal indoors. Suggested moving it to the window",
        "Aerial socket has torn off the board",
    ),
    ("radio", "dial"): (
        ("Restrung the dial cord. Third time lucky",),
        "Needs a cord we don't stock. Written down the length",
        "Tuning gears stripped",
    ),
    ("radio", "volume"): (
        (
            "Cleaned the volume track with contact spray, crackle gone",
            "Turned it fifty times with cleaner in. Silent",
        ),
        "Crackle is the station, not the radio. Tried it on another",
        "Control has worn through and is an odd size",
    ),
    ("radio", "speaker"): (
        (
            "Cone reglued with a strip of tea bag paper",
            "Speaker from a scrapped radio, a perfect fit",
        ),
        "Something was plugged into the headphone socket",
        "Speaker coil burnt out and an odd size",
    ),
    ("radio", "contacts"): (
        (
            "Vinegar on the battery leak, then fresh tin on the springs",
            "New spring made from a biro",
        ),
        "Batteries were in backwards",
        "Corrosion had reached the circuit board",
    ),
    ("chair", "rail"): (
        (
            "Top rail glued and cramped, collected the next day",
            "Split closed up with a dowel across it",
        ),
        "Lent two cramps and showed how to use them",
        "Rail has split along the grain in three places",
    ),
    ("chair", "spindles"): (
        (
            "Turned a new spindle from a broom handle, stained to match",
            "Three spindles knocked out, cleaned and reglued",
        ),
        "Bring one of the others and we can copy it",
        "Holes are worn too big to hold anything",
    ),
    ("chair", "seat"): (
        ("New webbing under the seat, good for another ten years", "Oak batten under the crack"),
        "Foam has gone. Written down what to buy",
        "Plywood seat has come apart in layers",
    ),
    ("chair", "legs"): (
        (
            "Knocked the joints apart, scraped the old glue, cramped it square",
            "One loose wedge. Tapped in and glued",
        ),
        "The floor is uneven, not the chair",
        "Worm all through the back legs",
    ),
    ("jumper", "collar"): (
        (
            "Picked up the neck stitches and knitted a new band",
            "Neckline run through with elastic thread",
        ),
        "Shown how to block it back to shape at home",
        "Neck has felted solid",
    ),
    ("jumper", "body"): (
        (
            "Seven moth holes darned in orange, on purpose",
            "Two moth holes, invisible unless you know",
        ),
        "Freeze it for two weeks and bring it back. Still has moths",
        "More hole than jumper. Would make a good cushion cover",
    ),
    ("jumper", "seam"): (
        (
            "Mattress stitch under the arm. They did the other side themselves",
            "Seam closed, ten minutes",
        ),
        "Shown the stitch and sent off with a needle",
        "Cut too close to the seam to hold a stitch",
    ),
    ("jumper", "elbow"): (
        (
            "Woven patch on the elbow, second one booked for next month",
            "Swiss darned the thin elbow before it went",
        ),
        "Chose patches in the shop next door, coming back with them",
        "Wool is too thin all round to hold a patch",
    ),
    ("jumper", "cuff"): (
        (
            "Unpicked the cuff and knitted it back an inch shorter",
            "New cuffs in a different blue. Looks meant",
        ),
        "Shown how to crochet an edge at home",
        "Machine-cut knit. It runs as soon as you touch it",
    ),
}
