SELECT coalesce(pitch::VARCHAR, 'all') AS design, method, count(*) AS readings,
       round(avg(abs(predicted_ct-observed_ct)), 7) AS mae_ct,
       round(avg(abs(predicted_n-observed_n)), 6) AS mae_n
FROM hidden
GROUP BY GROUPING SETS ((pitch,method),(method))
ORDER BY pitch NULLS LAST, method;
