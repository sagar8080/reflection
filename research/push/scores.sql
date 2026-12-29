-- Only compare estimates against the same target on the same frame.
WITH paired AS (
    SELECT episode, horizon, subset, method, error_px, history_error,
           history_error - error_px AS delta
    FROM predictions
    CROSS JOIN LATERAL (VALUES ('all',true),('quiet',quiet),('onset',onset),('stable',stable))
        AS groupset(subset,keep)
    CROSS JOIN LATERAL (VALUES ('hold',hold_error),('block',block_error),
                               ('current',current_error),('stale',stale_error))
        AS methods(method,error_px)
    WHERE status='scored' AND keep
), clips AS (
    SELECT episode, horizon, subset, method, count(*) AS scored,
           sum(error_px) AS err, sum(history_error) AS full_err,
           countif(delta < -1e-9) AS wins, countif(delta > 1e-9) AS losses,
           countif(abs(delta) <= 1e-9) AS ties, avg(delta) AS mean_delta
    FROM paired GROUP BY ALL
)
SELECT coalesce(episode::VARCHAR, 'all') AS recording, horizon, subset, method,
       sum(scored) AS scored, round(sum(err)/sum(scored),6) AS comparison_px,
       round(sum(full_err)/sum(scored),6) AS history_px,
       sum(wins) AS history_wins, sum(losses) AS history_losses, sum(ties) AS ties,
       countif(mean_delta < -1e-9) AS episodes_improved, count(*) AS episodes,
       round(avg(mean_delta),6) AS equal_episode_change_px
FROM clips
GROUP BY GROUPING SETS ((episode,horizon,subset,method),(horizon,subset,method))
ORDER BY episode NULLS LAST, horizon, subset, method;
