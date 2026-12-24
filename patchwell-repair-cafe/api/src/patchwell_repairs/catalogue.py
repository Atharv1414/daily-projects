"""What people bring in: six things, the parts of each that fail, and who can mend them.

The website draws each thing with the same part ids, and a contract test holds the two together.
`kg` and `carbon` are illustrative figures for a new one, not a published dataset.
"""

from __future__ import annotations

from dataclasses import dataclass

SKILLS = ("electrics", "electronics", "textiles", "wood")


@dataclass(frozen=True)
class Part:
    id: str
    name: str
    symptom: str  # what a visitor would say
    mend: str  # what usually puts it right
    bring: str
    planted: float  # chance of a fix the seed data is drawn from; never served
    share: float  # how common this fault is for the item


@dataclass(frozen=True)
class Item:
    id: str
    name: str
    a_name: str
    skill: str
    kg: float
    carbon: float  # kg CO2e to make a new one, illustrative
    mains: bool
    parts: tuple[Part, ...]

    def part(self, part_id: str) -> Part | None:
        return next((p for p in self.parts if p.id == part_id), None)


ITEMS: tuple[Item, ...] = (
    Item(
        "toaster",
        "Toaster",
        "a toaster",
        "electrics",
        1.8,
        14,
        True,
        (
            Part(
                "case",
                "Case",
                "It rattles, or a panel has come loose",
                "New screws, and a spacer cut to fit",
                "Any screws that fell out",
                0.92,
                0.07,
            ),
            Part(
                "element",
                "Heating element",
                "One side stays cold",
                "Rejoin a broken wire, if it broke near the end",
                "Nothing extra",
                0.31,
                0.21,
            ),
            Part(
                "lever",
                "Lever and latch",
                "The bread won't stay down",
                "Clean the electromagnet and straighten the latch",
                "Nothing extra",
                0.78,
                0.38,
            ),
            Part(
                "dial",
                "Browning dial",
                "It burns everything, whatever the setting",
                "Clean or replace the timer control",
                "The model number, from underneath",
                0.55,
                0.14,
            ),
            Part(
                "tray",
                "Crumb tray",
                "It smells of burning",
                "A proper clean, and a check for scorched wire",
                "The tray, even if it's bent",
                0.95,
                0.12,
            ),
            Part(
                "lead",
                "Lead and plug",
                "It's completely dead",
                "New fuse, or a new plug on a shortened lead",
                "Nothing extra",
                0.88,
                0.08,
            ),
        ),
    ),
    Item(
        "kettle",
        "Kettle",
        "a kettle",
        "electrics",
        1.1,
        9,
        True,
        (
            Part(
                "lid",
                "Lid and catch",
                "The lid won't stay shut",
                "Reset the spring, or glue the hinge pin",
                "The hinge pin, if you have it",
                0.7,
                0.2,
            ),
            Part(
                "switch",
                "Steam switch",
                "It doesn't turn itself off, or won't stay on",
                "Clear the scale from the steam pipe",
                "Nothing extra. Descaling it first may do the job",
                0.61,
                0.31,
            ),
            Part(
                "window",
                "Water gauge",
                "It leaks down the side",
                "Rarely worth it: the joint must be food-safe and take boiling water",
                "Nothing extra",
                0.12,
                0.16,
            ),
            Part(
                "element",
                "Sealed element",
                "It hums but never boils",
                "Almost never. The element is welded into the base",
                "Nothing extra",
                0.05,
                0.13,
            ),
            Part(
                "base",
                "Power base",
                "It only works if you wiggle it",
                "Clean and re-tension the contacts",
                "The base as well as the kettle",
                0.74,
                0.2,
            ),
        ),
    ),
    Item(
        "lamp",
        "Desk lamp",
        "a desk lamp",
        "electrics",
        1.5,
        12,
        True,
        (
            Part(
                "shade",
                "Shade",
                "It's loose, cracked or hangs down",
                "New shade ring, or a patch from inside",
                "All the pieces",
                0.81,
                0.14,
            ),
            Part(
                "holder",
                "Bulb holder",
                "It flickers, or eats bulbs",
                "Replace the holder. It's a standard part",
                "A bulb that you know works",
                0.93,
                0.27,
            ),
            Part(
                "springs",
                "Springs and arm",
                "It droops",
                "Swap or re-hook a spring, tighten the joints",
                "Any springs that came off",
                0.84,
                0.29,
            ),
            Part(
                "switch",
                "Switch",
                "It works only if you hold the switch",
                "Replace the switch in the lead or base",
                "Nothing extra",
                0.9,
                0.2,
            ),
            Part(
                "weight",
                "Base",
                "It falls over, or scratches the desk",
                "Refix the weight and add new felt",
                "Nothing extra",
                0.96,
                0.1,
            ),
        ),
    ),
    Item(
        "radio",
        "Portable radio",
        "a portable radio",
        "electronics",
        0.9,
        18,
        False,
        (
            Part(
                "aerial",
                "Aerial",
                "The aerial snapped, or stations fade in and out",
                "New telescopic aerial, or resolder the wire",
                "The broken piece",
                0.86,
                0.23,
            ),
            Part(
                "dial",
                "Tuning dial",
                "The dial turns but the needle doesn't",
                "Restring the dial cord",
                "Patience. This one takes a while",
                0.64,
                0.13,
            ),
            Part(
                "volume",
                "Volume knob",
                "It crackles when you turn it",
                "Clean the track inside the control",
                "Nothing extra",
                0.91,
                0.28,
            ),
            Part(
                "speaker",
                "Speaker",
                "It buzzes, or there's no sound",
                "Reglue the cone, or fit a salvaged speaker",
                "Nothing extra",
                0.58,
                0.14,
            ),
            Part(
                "contacts",
                "Battery contacts",
                "It's dead, and a battery has leaked",
                "Clean off the corrosion and re-tin the springs",
                "Fresh batteries",
                0.8,
                0.22,
            ),
        ),
    ),
    Item(
        "chair",
        "Dining chair",
        "a dining chair",
        "wood",
        5.5,
        21,
        False,
        (
            Part(
                "rail",
                "Top rail",
                "The top has come away or split",
                "Glue and cramp. It needs a day to set",
                "Any splinters, however small",
                0.76,
                0.14,
            ),
            Part(
                "spindles",
                "Back spindles",
                "A spindle is loose, broken or missing",
                "Reglue it, or turn a new one",
                "A matching chair to copy from",
                0.69,
                0.22,
            ),
            Part(
                "seat",
                "Seat",
                "The seat sags, or has cracked",
                "New webbing, or a batten underneath",
                "Your own cover fabric, if you want it changed",
                0.72,
                0.17,
            ),
            Part(
                "legs",
                "Leg joints",
                "It wobbles",
                "Take the joint apart, clean out the old glue, start again",
                "Nothing extra",
                0.89,
                0.47,
            ),
        ),
    ),
    Item(
        "jumper",
        "Jumper",
        "a jumper",
        "textiles",
        0.5,
        16,
        False,
        (
            Part(
                "collar",
                "Neckline",
                "The neck has stretched or come undone",
                "Pick up the stitches and knit a new band",
                "Matching wool, if you can find any",
                0.77,
                0.13,
            ),
            Part(
                "body",
                "Body",
                "Moths",
                "Darn it. In a colour that hides it, or one that shows it off",
                "It must be washed, and frozen for two weeks first",
                0.94,
                0.36,
            ),
            Part(
                "seam",
                "Underarm seam",
                "The seam has gone under the arm",
                "Mattress stitch, ten minutes",
                "Nothing extra",
                0.98,
                0.17,
            ),
            Part(
                "elbow",
                "Elbow",
                "The elbow has worn through",
                "A patch, or a woven darn",
                "Patches, if you want your own",
                0.95,
                0.24,
            ),
            Part(
                "cuff",
                "Cuff",
                "The cuff is fraying",
                "Unpick it to sound knitting and work a new cuff",
                "Matching wool, if you can find any",
                0.83,
                0.1,
            ),
        ),
    ),
)

BY_ID = {item.id: item for item in ITEMS}

# Turned away at the door, and why.
NOT_TODAY = (
    ("Microwaves", "The capacitor can hold a lethal charge after it's unplugged."),
    ("Gas appliances", "By law these need a Gas Safe registered engineer."),
    ("Anything petrol", "We share the hall with a playgroup."),
)
