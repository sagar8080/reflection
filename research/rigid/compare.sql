CREATE MACRO angle_diff(a,b) AS degrees(atan2(sin(a-b), cos(a-b)));
CREATE MACRO distance2d(a,b,c,d) AS sqrt((a-c)^2 + (b-d)^2);

CREATE TEMP TABLE errors AS
WITH paired AS (
    SELECT *,
        CASE WHEN segment=lag(segment,5) OVER w
             THEN degrees(yaw_unwrapped-lag(yaw_unwrapped,5) OVER w) END AS turn_deg,
        angle_diff(ref_yaw,lag(ref_yaw,5) OVER w) AS reference_turn_deg,
        (ref_x,ref_y,ref_yaw)=lag((ref_x,ref_y,ref_yaw)) OVER w AS repeated
    FROM poses JOIN logs USING(episode,frame,video_sha256)
    LEFT JOIN sensitivity USING(episode,frame)
    WINDOW w AS (PARTITION BY episode ORDER BY frame)
)
SELECT *,
       distance2d(x,y,ref_x,ref_y) AS position_error,
       distance2d(centroid_x,centroid_y,ref_x,ref_y) AS centroid_error,
       abs(angle_diff(yaw,ref_yaw)) AS yaw_error,
       abs(angle_diff(radians(turn_deg),radians(reference_turn_deg))) AS rotation_error,
       distance2d(stem_x,stem_y,ref_stem_x,ref_stem_y) AS stem_error,
       distance2d(tool_x,tool_y,ref_tool_x,ref_tool_y) AS tool_error,
       abs(clearance-ref_gap) AS gap_error,
       distance2d(x,y,covered_x,covered_y) AS rigid_shift,
       distance2d(centroid_x,centroid_y,covered_centroid_x,covered_centroid_y) AS centroid_shift,
       abs(angle_diff(yaw,covered_yaw)) AS yaw_shift
FROM paired;
