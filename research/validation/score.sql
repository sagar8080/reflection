-- Never join across recordings. Inputs already have a consecutive, verified clock.
CREATE MACRO length2(a,b) AS sqrt(a*a+b*b);
CREATE TEMP TABLE evidence AS
WITH joined AS (
  SELECT *, lead(x,6) OVER w - x AS visible_dx, lead(y,6) OVER w - y AS visible_dy,
         lead(rigid_x,6) OVER w - rigid_x AS fitted_dx,
         lead(rigid_y,6) OVER w - rigid_y AS fitted_dy,
         lead(log_x,6) OVER w - log_x AS logged_dx,
         lead(log_y,6) OVER w - log_y AS logged_dy,
         lead(tool_x,6) OVER w - tool_x AS tool_dx,
         lead(tool_y,6) OVER w - tool_y AS tool_dy,
         lead(ref_tool_x,6) OVER w - ref_tool_x AS measured_dx,
         lead(ref_tool_y,6) OVER w - ref_tool_y AS measured_dy,
         lead(frame,6) OVER w AS target_frame,
         count(x) OVER band=12 AND min(green) OVER band >= 0.9*green
             AND max(green) OVER band <= 1.1*green AS stable
  FROM forecasts JOIN logs USING (episode,frame,video_sha256)
  WINDOW w AS (PARTITION BY episode ORDER BY frame),
         band AS (PARTITION BY episode ORDER BY frame ROWS BETWEEN 5 PRECEDING AND 6 FOLLOWING)
)
SELECT *,
       CASE WHEN frame<10 THEN 'warmup'
            WHEN target_frame IS NULL THEN 'end'
            WHEN history_dx IS NULL THEN 'input_gap'
            WHEN visible_dx IS NULL THEN 'target_gap'
            ELSE 'scored' END AS eligibility,
       length2(tool_x-ref_tool_x,tool_y-ref_tool_y) AS tool_error,
       length2(tool_dx-measured_dx,tool_dy-measured_dy) AS tool_delta_error,
       length2(measured_dx,measured_dy) AS tool_hold_error,
       mask_status IS NOT NULL AND frame%10=9 AS trial_end,
       length2(mask_x-ref_x,mask_y-ref_y) AS masked_error,
       length2(held_x-ref_x,held_y-ref_y) AS held_error,
       length2(origin_x-ref_x,origin_y-ref_y) AS original_error
FROM joined;

CREATE TEMP TABLE summary AS
SELECT episode, count(*) AS frames, max(repeats) AS repeats,
       countif(eligibility IN ('scored','input_gap','target_gap')) AS possible,
       countif(eligibility='input_gap') AS input_gap,
       countif(eligibility='target_gap') AS target_gap,
       countif(eligibility='scored') AS scored,
       count(tool_error) AS tool_frames, avg(tool_error) AS tool_mm,
       count(tool_delta_error) AS tool_pairs, avg(tool_delta_error) AS tool_delta_mm,
       avg(tool_hold_error) FILTER (tool_delta_error IS NOT NULL) AS tool_hold_mm,
       countif(trial_end) AS trials,
       countif(trial_end AND masked_error IS NULL) AS rejected,
       avg(held_error) FILTER (trial_end) AS held_mm,
       avg(coalesce(masked_error,held_error)) FILTER (trial_end) AS fallback_mm,
       avg(held_error) FILTER (trial_end AND masked_error IS NOT NULL) AS matched_hold_mm,
       avg(masked_error) FILTER (trial_end) AS masked_mm,
       count(original_error) FILTER (trial_end) AS original_n,
       avg(original_error) FILTER (trial_end) AS original_mm
FROM evidence GROUP BY episode;
