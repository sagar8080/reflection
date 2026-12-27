-- All lengths are micrometres and all deltas are per tick. Clock starts at frame 1.
CREATE TABLE versions (
    sequence INTEGER, frame INTEGER, time_ns BIGINT, version VARCHAR UNIQUE,
    parent VARCHAR, source_revision VARCHAR, fps INTEGER, lifetime INTEGER,
    PRIMARY KEY (sequence, frame)
);
CREATE TABLE states (
    sequence INTEGER, frame INTEGER, track INTEGER, status VARCHAR, last_frame INTEGER,
    x BIGINT, y BIGINT, z BIGINT, dx BIGINT, dy BIGINT, dz BIGINT, separation_um BIGINT,
    PRIMARY KEY (sequence, frame, track)
);
CREATE TABLE origins (
    id BIGINT PRIMARY KEY, sequence INTEGER, frame INTEGER, track INTEGER, version VARCHAR,
    x BIGINT, y BIGINT, z BIGINT, dx BIGINT, dy BIGINT, dz BIGINT
);
CREATE TABLE projections (
    id BIGINT, rule VARCHAR, tick INTEGER, x BIGINT, y BIGINT, z BIGINT,
    PRIMARY KEY (id, rule, tick)
);
CREATE VIEW observations AS
    SELECT sequence, frame, track, x, y, z, separation_um FROM states WHERE x IS NOT NULL;

-- Empty frames have versions even when no tracks exist.
CREATE MACRO at_time(seq, ns) AS TABLE
    WITH selected AS (
        SELECT * FROM versions WHERE sequence=seq AND time_ns<=ns
        ORDER BY frame DESC LIMIT 1
    )
    SELECT v.sequence, v.frame, v.time_ns, v.version, s.track, s.status,
           s.last_frame, v.frame-s.last_frame AS age, s.x, s.y, s.z,
           s.dx, s.dy, s.dz, s.separation_um
    FROM selected v LEFT JOIN states s USING(sequence,frame);

CREATE VIEW distances AS
    SELECT a.sequence, a.frame, a.track AS first_track, b.track AS second_track,
           sqrt((a.x-b.x)^2+(a.y-b.y)^2+(a.z-b.z)^2)/1000 AS distance_mm
    FROM observations a JOIN observations b USING(sequence,frame)
    WHERE a.track < b.track;

-- Batch IDs are transport keys only. A fork is named by its parent version and rule.
CREATE VIEW forks AS
    SELECT o.sequence, o.frame AS origin_frame, o.version AS parent_version, o.track,
           p.rule, p.tick, o.frame+p.tick AS target_frame, p.x, p.y, p.z
    FROM projections p JOIN origins o USING(id);

-- Compose a branch where only the chosen track stops. NULL means everyone coasts.
CREATE MACRO branch(seq, origin_tick, stop_id) AS TABLE
    SELECT * FROM forks
    WHERE sequence=seq AND origin_frame=origin_tick
      AND (stop_id IS NULL OR EXISTS (
          SELECT 1 FROM origins o WHERE o.sequence=seq AND o.frame=origin_tick AND o.track=stop_id))
      AND rule=CASE WHEN track=stop_id THEN 'hold' ELSE 'coast' END;
