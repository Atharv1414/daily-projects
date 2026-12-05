/**
 * Price list and workshop rules, a copy of api/src/worktop_designer/catalogue.py.
 * tests/engine.test.js checks it against contract/contract.json, so it cannot drift.
 */
export const CATALOGUE = {
  "blank_hours_tenths": 25,
  "blanks": {
    "620": {
      "3000": 31500,
      "4000": 42000
    },
    "900": {
      "3000": 45500,
      "4000": 61000
    }
  },
  "cutout_gap_mm": 100,
  "cutout_min_depth_mm": 560,
  "cutouts": {
    "hob": {
      "hours_tenths": 10,
      "name": "Hob",
      "pence": 6500,
      "width": 560
    },
    "sink-inset": {
      "hours_tenths": 15,
      "name": "Inset sink",
      "pence": 8500,
      "width": 860
    },
    "sink-undermount": {
      "hours_tenths": 25,
      "name": "Undermount sink + drainer grooves",
      "pence": 14500,
      "width": 760
    },
    "tap": {
      "hours_tenths": 2,
      "name": "Tap hole",
      "pence": 1500,
      "width": 40
    }
  },
  "delivery": {
    "A": {
      "name": "Our van (South Yorkshire, Derbyshire and around)",
      "pence": 0
    },
    "B": {
      "name": "Pallet courier, mainland England and Wales",
      "pence": 9500
    },
    "C": {
      "name": "Pallet courier, mainland Scotland",
      "pence": 18500
    }
  },
  "deposit_percent": 30,
  "edges": {
    "bullnose": {
      "name": "Full bullnose",
      "pence_per_m": 1200
    },
    "pencil": {
      "name": "Pencil round",
      "pence_per_m": 600
    },
    "square": {
      "name": "Square, lightly eased",
      "pence_per_m": 0
    }
  },
  "end_margin_mm": 150,
  "finishes": {
    "hardwax": {
      "hours_per_piece_tenths": 10,
      "name": "Hardwax oil, satin",
      "pence_per_m2": 1800
    },
    "oil": {
      "hours_per_piece_tenths": 0,
      "name": "Danish oil, three coats",
      "pence_per_m2": 0
    }
  },
  "fitting_base_pence": 18000,
  "fitting_per_piece_pence": 6000,
  "joint_hours_tenths": 20,
  "joint_pence": 9500,
  "kerf_mm": 4,
  "max_depth_mm": 900,
  "max_piece_mm": 3980,
  "min_depth_mm": 400,
  "min_piece_mm": 300,
  "not_served": [
    "BT",
    "GY",
    "HS",
    "IM",
    "JE",
    "KW",
    "ZE"
  ],
  "piece_hours_tenths": 5,
  "thickness_percent": {
    "30": 82,
    "40": 100
  },
  "timbers": {
    "beech": {
      "janka": 1300,
      "name": "Steamed beech",
      "origin": "Germany, PEFC",
      "percent": 80
    },
    "iroko": {
      "janka": 1260,
      "name": "Iroko",
      "origin": "West Africa, FSC",
      "percent": 115
    },
    "oak": {
      "janka": 1360,
      "name": "European oak",
      "origin": "France, FSC",
      "percent": 100
    },
    "walnut": {
      "janka": 1010,
      "name": "American black walnut",
      "origin": "USA, FSC",
      "percent": 185
    }
  },
  "trim_mm": 10,
  "vat_percent": 20,
  "zone_a": [
    "BD",
    "CW",
    "DE",
    "DN",
    "HD",
    "HX",
    "LS",
    "M",
    "NG",
    "OL",
    "S",
    "SK",
    "ST",
    "WF"
  ],
  "zone_c": [
    "AB",
    "DD",
    "DG",
    "EH",
    "FK",
    "G",
    "IV",
    "KA",
    "KY",
    "ML",
    "PA",
    "PH",
    "TD"
  ]
}
