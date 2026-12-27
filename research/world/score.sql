-- This query runs after the history database is closed and reopened read-only.
-- Subjects are scoring keys only. The target need not still carry the same track ID.
WITH cases AS (
    SELECT h.sequence, h.origin_frame, h.track, h.tick,
           CASE WHEN a.top<>a.front OR b.top<>b.front OR a.top<>b.top THEN 'identity'
                WHEN t.subject IS NULL THEN 'end'
                WHEN t.hidden THEN 'occluded' ELSE 'scored' END AS status,
           sqrt((h.x/1000-t.x_mm)^2+(h.y/1000-t.y_mm)^2+(h.z/1000-t.z_mm)^2) AS hold_mm,
           sqrt((c.x/1000-t.x_mm)^2+(c.y/1000-t.y_mm)^2+(c.z/1000-t.z_mm)^2) AS coast_mm
    FROM forks h
    JOIN forks c USING(sequence,origin_frame,track,tick)
    JOIN labels a ON a.sequence=h.sequence AND a.frame=h.origin_frame AND a.velocity=h.track
    JOIN labels b ON b.sequence=h.sequence AND b.frame=h.origin_frame-1 AND b.velocity=h.track
    LEFT JOIN targets t ON t.sequence=h.sequence AND t.frame=h.target_frame AND t.subject=a.top
    WHERE h.rule='hold' AND c.rule='coast' AND h.tick IN (3,12)
)
SELECT coalesce(sequence::VARCHAR, 'all') AS recording, tick, count(*) AS origins,
       countif(status='identity') AS bad_identity, countif(status='end') AS past_end,
       countif(status='occluded') AS occluded, countif(status='scored') AS scored,
       round(avg(hold_mm) FILTER (status='scored'), 3) AS mean_hold_mm,
       round(avg(coast_mm) FILTER (status='scored'), 3) AS mean_coast_mm,
       round(median(hold_mm) FILTER (status='scored'), 3) AS median_hold_mm,
       round(median(coast_mm) FILTER (status='scored'), 3) AS median_coast_mm,
       countif(status='scored' AND coast_mm<hold_mm) AS coast_wins
FROM cases
GROUP BY GROUPING SETS ((sequence,tick), (tick))
ORDER BY sequence NULLS LAST,tick;
