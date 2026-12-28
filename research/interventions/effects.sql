-- The two effect baselines have no independent branch-level predictions.
WITH contrasts AS (
    SELECT regime, pitch, method, observed_change_n AS measured, predicted_change_n AS estimate,
           (abs(predicted0_n-observed0_n)+abs(predicted1_n-observed1_n))/2 AS level_error
    FROM pairs
    UNION ALL
    SELECT regime, pitch, 'no_change', observed_change_n, 0, NULL
    FROM pairs WHERE method='base'
    UNION ALL
    SELECT regime, pitch, 'squared_speed', observed_change_n, squared_change_n, NULL
    FROM pairs WHERE method='base' AND regime='static'
)
SELECT regime, coalesce(pitch::VARCHAR, 'all') AS design, method, count(*) AS pairs,
       round(avg(measured), 6) AS measured_change_n, round(avg(estimate), 6) AS predicted_change_n,
       round(avg(abs(estimate-measured)), 6) AS effect_mae_n,
       round(avg(level_error), 6) AS level_mae_n, countif(sign(measured)=sign(estimate)) AS direction_matches
FROM contrasts
GROUP BY GROUPING SETS ((regime,pitch,method),(regime,method))
ORDER BY regime, pitch NULLS LAST, method;
