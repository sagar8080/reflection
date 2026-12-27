-- No subject identities enter the simulations. Evaluate only after projecting.
WITH base AS (
    SELECT c.sequence, c.origin_frame, c.parent_version, c.track, c.tick,
           CASE WHEN a.top<>a.front OR b.top<>b.front OR a.top<>b.top THEN 'identity'
                WHEN t.subject IS NULL THEN 'end'
                WHEN t.hidden THEN 'occluded' ELSE 'scored' END AS status,
           t.x_mm, t.y_mm, t.z_mm,
           o.x NOT BETWEEN 0 AND w.width_um OR o.y NOT BETWEEN 0 AND w.length_um
                OR o.z NOT BETWEEN 0 AND w.depth_um AS outside_start,
           c.x NOT BETWEEN 0 AND w.width_um OR c.y NOT BETWEEN 0 AND w.length_um
                OR c.z NOT BETWEEN 0 AND w.depth_um AS outside_coast,
           (p.x,p.y,p.z) <> (d.x,d.y,d.z) AS pair_effect,
           [c.x,c.y,c.z] AS coast, [w.x,w.y,w.z] AS walls,
           [d.x,d.y,d.z] AS drag, [p.x,p.y,p.z] AS coupled
    FROM forks c
    JOIN paths w USING(sequence, origin_frame, parent_version, track, tick)
    JOIN paths d USING(sequence, origin_frame, parent_version, track, tick)
    JOIN paths p USING(sequence, origin_frame, parent_version, track, tick)
    JOIN origins o ON o.version=c.parent_version AND o.track=c.track
    JOIN labels a ON a.sequence=c.sequence AND a.frame=c.origin_frame AND a.velocity=c.track
    JOIN labels b ON b.sequence=c.sequence AND b.frame=c.origin_frame-1 AND b.velocity=c.track
    LEFT JOIN targets t ON t.sequence=c.sequence AND t.frame=c.target_frame AND t.subject=a.top
    WHERE c.rule='coast' AND c.tick IN (3,12) AND w.rule='walls' AND d.rule='drag'
      AND p.rule='coupled' AND w.brake=0 AND d.brake=0 AND p.brake=0
), errors AS (
    SELECT sequence, origin_frame, track, tick, status, outside_start, outside_coast, pair_effect,
           method, priority, sqrt((pos[1]/1000-x_mm)^2+(pos[2]/1000-y_mm)^2+
                                      (pos[3]/1000-z_mm)^2) AS err
    FROM base CROSS JOIN LATERAL (VALUES
        (1, 'coast', coast), (2, 'walls', walls), (3, 'drag', drag), (4, 'coupled', coupled)
    ) AS methods(priority, method, pos)
), comparison AS (
    SELECT *, lag(err) OVER (PARTITION BY sequence, origin_frame, track, tick ORDER BY priority) AS prev
    FROM errors
)
SELECT coalesce(sequence::VARCHAR, 'all') AS recording, tick, subset, method,
       count(*) AS origins, countif(status='identity') AS bad_identity,
       countif(status='end') AS past_end, countif(status='occluded') AS occluded,
       countif(status='scored') AS scored, round(avg(err) FILTER (status='scored'),4) AS mean_mm,
       countif(status='scored' AND err<prev) AS wins, countif(status='scored' AND err>prev) AS losses,
       countif(status='scored' AND err=prev) AS ties
FROM comparison
CROSS JOIN LATERAL (VALUES ('all',true),('outside_start',outside_start),
                            ('outside_coast',outside_coast),('pair_effect',pair_effect)) subsets(subset,keep)
WHERE keep
GROUP BY GROUPING SETS ((sequence,tick,subset,method,priority),(tick,subset,method,priority))
HAVING grouping(sequence)=1 OR subset='all'
ORDER BY sequence NULLS LAST,tick,subset,priority;
