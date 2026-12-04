"""Refresh the six single-race public series; never import authentication/trading."""
import argparse
from datetime import datetime, timezone
import json

from discover import fetch_market_snapshot
from .store import SourceStore

SERIES=(('MN','US_SENATE','SENATEMN'),('MN','GOVERNOR','GOVPARTYMN'),
        ('OH','US_SENATE','SENATEOHS'),('OH','GOVERNOR','GOVPARTYOH'),
        ('TX','US_SENATE','SENATETX'),('TX','GOVERNOR','GOVPARTYTX'))


def discover(store):
    markets=[]
    for state,office,series in SERIES:
        snap=fetch_market_snapshot(series)
        rid=store.retain('kalshi-public-discovery',snap['url'],snap['url'],snap['raw'],
            received_at=datetime.fromisoformat(snap['received_at']),
            metadata=dict(headers=snap['headers'],series=series,ingested_at=datetime.now(timezone.utc).isoformat()))
        for market in snap['markets']:
            if market.get('event_ticker')!=series+'-26':continue
            # Only these exact single-race series/events are eligible. Display
            # candidate names do not change the party-based legal proposition.
            if market.get('market_type')!='binary' or not market.get('rules_primary'):
                continue
            fields=('ticker','event_ticker','title','yes_sub_title','status','rules_primary',
                    'rules_secondary','early_close_condition','close_time','expected_expiration_time','custom_strike')
            markets.append(dict({k:market.get(k) for k in fields},state=state,office=office,
                candidate_label=market.get('yes_sub_title'),settlement_basis='PARTY_SWORN_IN',
                direct_candidate_person_settlement=False,source_url=snap['url'],receipt_id=rid,
                retrieved_at=snap['received_at'],raw_sha256=snap['sha256']))
    return markets


if __name__=='__main__':
    parser=argparse.ArgumentParser(description=__doc__);parser.add_argument('--database',required=True)
    args=parser.parse_args();store=SourceStore(args.database)
    try:print(json.dumps(discover(store),indent=2))
    finally:store.close()
