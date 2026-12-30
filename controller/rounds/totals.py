"""Round totals shared by the evaluator and offline CSV reports."""


def counts(rows):
    direct = sum(r["direct"]["solved"] for r in rows)
    final = sum(r["assisted"]["solved"] for r in rows)
    return dict(projects=len(rows), round1=direct, eligible=len(rows)-direct,
                recovered=final-direct, final=final,
                round1_s=sum(r["round1_s"] for r in rows),
                round1_model_s=sum(r["round1_model_s"] for r in rows),
                round2_model_s=sum(r["round2_model_s"] or 0 for r in rows),
                round2_s=sum(r["round2_s"] or 0 for r in rows))
