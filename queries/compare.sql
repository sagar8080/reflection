-- events is a run's full log, including the common history in each branch.
WITH orders AS (
  SELECT branch, order_id,
    min(CASE WHEN kind = 'arrive' THEN t_s END) AS arrival,
    min(CASE WHEN kind = 'start' THEN t_s END) AS started,
    max(CASE WHEN kind = 'finish' THEN t_s END) AS finished
  FROM events
  GROUP BY branch, order_id
)
SELECT branch, count(*) AS orders,
       sum(started - arrival) AS total_wait_s, max(finished) AS finished_s
FROM orders
GROUP BY branch
ORDER BY branch;
