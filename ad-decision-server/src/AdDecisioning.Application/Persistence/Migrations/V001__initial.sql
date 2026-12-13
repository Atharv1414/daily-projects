-- Campaign book. Creatives and targeting are small documents read whole, so they are JSON text.
CREATE TABLE line_items (
    id              TEXT PRIMARY KEY,
    advertiser      TEXT    NOT NULL,
    tier            TEXT    NOT NULL CHECK (tier IN ('Sponsorship', 'Guaranteed', 'Standard', 'House')),
    category        TEXT    NOT NULL,
    cpm_pence       INTEGER NOT NULL CHECK (cpm_pence >= 0),
    impression_goal INTEGER NOT NULL CHECK (impression_goal >= 0),
    flight_start    TEXT    NOT NULL,
    flight_end      TEXT    NOT NULL,
    creatives_json  TEXT    NOT NULL,
    targeting_json  TEXT    NOT NULL,
    cap_max         INTEGER CHECK (cap_max IS NULL OR cap_max > 0),
    cap_window_min  INTEGER CHECK (cap_window_min IS NULL OR cap_window_min > 0),
    first_in_break  INTEGER NOT NULL DEFAULT 0 CHECK (first_in_break IN (0, 1)),
    active          INTEGER NOT NULL DEFAULT 1 CHECK (active IN (0, 1)),
    version         INTEGER NOT NULL DEFAULT 1,
    updated_at      TEXT    NOT NULL,
    CHECK (flight_end > flight_start),
    CHECK ((cap_max IS NULL) = (cap_window_min IS NULL)),
    CHECK (tier <> 'House' OR (impression_goal = 0 AND cpm_pence = 0))
);

-- Every break served. request_id is unique so a replayed request cannot be logged twice.
CREATE TABLE decisions (
    decision_id  TEXT PRIMARY KEY,
    request_id   TEXT    NOT NULL UNIQUE,
    household_id TEXT    NOT NULL,
    decided_at   TEXT    NOT NULL,
    pod_offered  INTEGER NOT NULL CHECK (pod_offered >= 0),
    pod_filled   INTEGER NOT NULL CHECK (pod_filled >= 0 AND pod_filled <= pod_offered)
);

CREATE TABLE decision_slots (
    decision_id      TEXT    NOT NULL REFERENCES decisions (decision_id),
    slot             INTEGER NOT NULL CHECK (slot >= 1),
    line_item_id     TEXT    NOT NULL REFERENCES line_items (id),
    creative_id      TEXT    NOT NULL,
    duration_seconds INTEGER NOT NULL CHECK (duration_seconds > 0),
    price_millipence INTEGER NOT NULL CHECK (price_millipence >= 0),
    PRIMARY KEY (decision_id, slot)
);

-- Confirmed plays. The primary key makes beacon ingestion idempotent; line and price are copied from
-- the decision slot, never taken from the player.
CREATE TABLE impressions (
    decision_id      TEXT    NOT NULL,
    slot             INTEGER NOT NULL,
    line_item_id     TEXT    NOT NULL,
    price_millipence INTEGER NOT NULL,
    received_at      TEXT    NOT NULL,
    late             INTEGER NOT NULL DEFAULT 0 CHECK (late IN (0, 1)),
    PRIMARY KEY (decision_id, slot),
    FOREIGN KEY (decision_id, slot) REFERENCES decision_slots (decision_id, slot)
);
