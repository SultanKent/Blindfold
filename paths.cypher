MATCH (a:Question)-[t:PROBE]->(b:Question),
      (a)-[x:TRAIN]-(c:Question)-[z:TRAIN]-(b)
WHERE x.y + z.y > 0
RETURN t.idx AS probe, a.id AS a, c.id AS via, b.id AS b,
       x.idx AS left_id, z.idx AS right_id, x.y AS lhs, z.y AS rhs,
       x.y * z.y AS guess
