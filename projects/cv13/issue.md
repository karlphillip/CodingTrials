# Global track association at a crossing

Greedy matching loses tracks at crossings. A track is [class,x,y,vx,vy,age]
and its predicted center is (x+age*vx,y+age*vy). A detection is [class,x,y].
Use only same-class edges with squared pixel distance <= gate2. Match one-to-one
to maximize cardinality, then minimize SUM of squared distances, then take the
lexicographically smallest assignment in track input order (unmatched sorts
AFTER all detection indices). Return zero-based detection indices, using -1
for unmatched tracks. No ordering assumptions. Integer inputs. Up to 12 of each.
