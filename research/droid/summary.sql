-- scores is the per-cutoff table produced by benchmark.py.
-- Score all predictions, then repeat on the retrospective large-change subset.
WITH comparisons AS (
  SELECT episode, ahead_frames, model, baseline, subset,
         100 * abs(prediction - label) AS error_pp,
         100 * abs(reference - label) AS reference_pp
  FROM scores
  CROSS JOIN (VALUES ('all'), ('changed')) AS subsets(subset)
  CROSS JOIN LATERAL (VALUES
    ('camera_now',      camera_now,      'train_median', train_median, actual_now),
    ('camera_forecast', camera_forecast, 'camera_now',   camera_now,   actual_future),
    ('sensor_velocity', sensor_velocity, 'sensor_hold',  sensor_hold,  actual_future),
    ('sensor_fit',      sensor_fit,      'sensor_hold',  sensor_hold,  actual_future),
    ('sensor_control',  sensor_control,  'sensor_hold',  sensor_hold,  actual_future),
    ('sensor_control',  sensor_control,  'sensor_fit',   sensor_fit,   actual_future)
  ) AS methods(model, prediction, baseline, reference, label)
  WHERE subset = 'all' OR abs(actual_future - actual_now) >= 0.1
), per_episode AS (
  SELECT episode, ahead_frames, model, baseline, subset, count(*) AS n,
         avg(error_pp) AS mae, avg(reference_pp) AS ref_mae
  FROM comparisons
  GROUP BY ALL
)
SELECT ahead_frames, subset, model, baseline, sum(n) AS windows,
       count(*) AS episodes, countif(mae < ref_mae) AS wins,
       round(avg(mae), 3) AS mae_pp, round(avg(ref_mae), 3) AS baseline_pp
FROM per_episode
GROUP BY ALL
ORDER BY ahead_frames, subset, model, baseline;
