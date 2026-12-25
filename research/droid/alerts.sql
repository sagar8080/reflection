-- Pool one decision per complete second. A blank rate has no denominator.
WITH counts AS (
  SELECT subset, method, count(DISTINCT episode) AS episodes,
         countif(warn AND changed) AS tp, countif(warn AND NOT changed) AS fp,
         countif(NOT warn AND changed) AS fn, countif(NOT warn AND NOT changed) AS tn
  FROM alerts
  CROSS JOIN (VALUES ('all'), ('quiet')) AS subsets(subset)
  CROSS JOIN LATERAL (VALUES ('camera', camera), ('motion', motion),
                             ('always', true), ('never', false)) AS methods(method, warn)
  WHERE subset = 'all' OR quiet
  GROUP BY ALL
)
SELECT *, round(tp / nullif(tp + fp, 0), 4) AS "precision",
          round(tp / nullif(tp + fn, 0), 4) AS recall,
          round(fp / nullif(fp + tn, 0), 4) AS false_positive_rate,
          round(2 * tp / nullif(2 * tp + fp + fn, 0), 4) AS f1
FROM counts
ORDER BY subset, method;
