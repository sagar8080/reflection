SELECT regime, pitch AS design, count(*) AS sweeps, countif(matched) AS matched,
       countif(NOT matched) AS unsupported
FROM coverage GROUP BY regime, pitch ORDER BY regime, pitch;
