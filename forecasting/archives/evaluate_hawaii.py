"""Offline evaluation ONLY. Finals and stage ratios must never enter forecasts."""
import json
from pathlib import Path
from forecasting.archive_replay import audit_archive
from forecasting.reporting_discrepancy import compare


def evaluate(directory):
    data = audit_archive(directory)
    records = data['records']
    finals = {(r['unit'],r['office']):r for r in records if r['final']}
    def aligned(row, labels):
        counts = dict(zip(row['candidates'],row['votes']))
        if set(counts) != set(labels): raise ValueError('Comparator candidate mismatch')
        return tuple(counts[c] for c in labels)
    output = []
    consistency = []
    for office in ('US_SENATE','GOVERNOR'):
        statewide=finals['US:HI',office];labels=statewide['candidates'];scale=sum(statewide['votes'])
        counties=[r for (unit,o),r in finals.items() if unit!='US:HI' and o==office]
        sums=tuple(sum(aligned(r,labels)[i] for r in counties) for i in range(len(labels)))
        consistency.append(dict(office=office, county_sum=sums,statewide=statewide['votes'],
                                candidate_differences=tuple(a-b for a,b in zip(sums,statewide['votes'])),
                                quality_event=sums != tuple(statewide['votes'])))
        previous={}
        for row in records:
            if row['final'] or row['office']!=office:continue
            key=row['unit'],office;final=finals[key];votes=aligned(row,labels)
            end=aligned(final,labels)
            metrics=compare(votes,end,statewide_scale=scale)
            # This is an ex post reporting-stage label, never an available feature.
            stage=sum(votes)/sum(end)
            transition=compare(previous[key],votes,statewide_scale=scale) if key in previous else None
            output.append(dict(file=row['file'],unit=row['unit'],office=office,
                generated_at=row['generated_at'],ex_post_fraction_of_final=stage,
                final_difference=metrics,previous_transition=transition))
            previous[key]=votes
    return dict(archive_sha256=data['sha256'],evaluation_only=True,
        uncertainty_status='INSUFFICIENT_CONFIRMED_CORRECTION_DATA',
        statewide_scale_basis='EX_POST_FINAL_VALID_CONTEST_VOTES; EVALUATION ONLY',
        final_consistency=consistency,comparisons=output)


if __name__=='__main__':
    print(json.dumps(evaluate(Path(__file__).parent/'hawaii'),indent=2))
