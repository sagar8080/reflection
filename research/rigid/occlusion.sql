WITH challenged AS (
    SELECT *, rigid_shift IS NOT NULL AND centroid_shift IS NOT NULL AS paired
    FROM errors WHERE side IS NOT NULL
)
SELECT coalesce(episode::VARCHAR,'all') AS clip, count(*) AS attempted,
       countif(covered_status<>'tracked') AS rejected, countif(paired) AS matched,
       round(avg(100*(1-covered_area/area)),3) AS mean_hidden_pct,
       round(avg(rigid_shift) FILTER (paired),4) AS origin_mm,
       round(avg(centroid_shift) FILTER (paired),4) AS centroid_mm,
       round(avg(yaw_shift) FILTER (paired),4) AS yaw_deg,
       countif(rigid_shift<centroid_shift) AS improved,
       countif(rigid_shift>centroid_shift) AS worsened,
       countif(yaw_shift>45 AND paired) AS large_turns
FROM challenged GROUP BY GROUPING SETS ((episode),()) ORDER BY episode NULLS LAST;
