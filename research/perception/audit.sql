-- DuckDB, from the project root. Independently rebuild all displacement errors.
WITH points AS (
    SELECT c.episode, c.frame, c.x_mm, c.y_mm,
           1000.0 * CAST(r."observation.state"[1] AS DOUBLE) AS rx,
           1000.0 * CAST(r."observation.state"[2] AS DOUBLE) AS ry
    FROM 'runs/perception/camera.csv' c
    JOIN read_parquet(['local-data/rigid/file-12?.parquet',
                       'local-data/rigid/file-13[0-5].parquet']) r
      ON r.episode_index=c.episode AND r.frame_index=c.frame
), differences AS (
    SELECT a.episode, a.frame, b.frame AS target,
           coalesce(b.x_mm-a.x_mm, 0) AS dx, coalesce(b.y_mm-a.y_mm, 0) AS dy,
           b.rx-a.rx AS mx, b.ry-a.ry AS my
    FROM points a JOIN points b ON a.episode=b.episode AND b.frame=a.frame+6
), checked AS (
    SELECT episode, frame, target, sqrt((dx-mx)^2+(dy-my)^2) AS miss,
           sqrt(mx^2+my^2) AS stationary
    FROM differences
)
SELECT count(*) AS windows,
       count(*) FILTER (WHERE miss IS NULL OR w.error_mm IS NULL
                        OR abs(miss-w.error_mm)>0.000001
                        OR abs(stationary-w.zero_mm)>0.000001) AS discrepancies,
       max(miss) AS largest_miss_mm
FROM checked c FULL JOIN 'runs/perception/windows.csv' w
  ON c.episode=w.episode AND c.frame=w.frame AND c.target=w."end";
