-- Exploratory. One row per uninterrupted spell of agreement while the
-- gripper signal is high. Subtracting the row number from the original
-- frame index starts a new block after any gap or change of side.
WITH agreed AS (
    SELECT frame, CASE WHEN relation1 = relation2 THEN relation1 END AS side
    FROM tracks
    WHERE gripper >= 0.5
), blocks AS (
    SELECT frame, side,
           frame - row_number() OVER (PARTITION BY side ORDER BY frame) AS block
    FROM agreed WHERE side IN ('inside', 'outside')
)
SELECT min(frame) AS start_frame, max(frame) + 1 AS end_exclusive,
       side, count(*) AS frames
FROM blocks
GROUP BY side, block
ORDER BY start_frame;
