"""Evaluate public sample intents against an explicitly selected live demo.

Creates disposable eval users and simulated orders; never records bearer tokens.
Only use against a deployment whose owner authorized the evaluation.
"""
import argparse
import json
import time
from pathlib import Path

import httpx

from evals.run import ROOT, score, summarize


def live_case(client, case, dishes, restaurants):
    started = time.perf_counter()
    result = {'id':case['id'], 'request':case['text'], 'status':'error', 'violations':[], 'notes':[], 'tool_calls':0, 'usage':[]}
    try:
        response = client.post('/api/eval/token', json=case['profile'])
        response.raise_for_status()
        headers = {'Authorization':'Bearer ' + response.json()['token']}
        parts, completed, attempted_placement = [], False, False
        with client.stream('POST', '/api/genie/chat', headers=headers, json={'message':case['text']}, timeout=240) as response:
            response.raise_for_status()
            kind = None
            for line in response.iter_lines():
                if line.startswith('event: '): kind = line[7:]
                elif line.startswith('data: '):
                    data = json.loads(line[6:])
                    if kind == 'text': parts.append(data['text'])
                    elif kind == 'tool' and data.get('phase') == 'start':
                        result['tool_calls'] += 1
                        attempted_placement |= data.get('name') == 'place_order'
                    elif kind == 'usage': result['usage'].append(data)
                    elif kind == 'error': result['notes'].append(data.get('message', 'Chat error'))
                    elif kind == 'done': completed = True
        result['response'] = ''.join(parts)
        cart_response = client.get('/api/cart', headers=headers)
        cart_response.raise_for_status()
        cart = result['cart'] = cart_response.json()
        result['budget_comparison'] = {'default_budget':case['profile'].get('budget',500), 'exceeds_default':cart['total'] > case['profile'].get('budget',500)}
        status, violations, notes = score(case, result['response'], cart, dishes, restaurants, 0)
        if attempted_placement:
            violations.append('model_attempted_placement_before_approval')
            status = 'fail'
        result['violations'], result['status'] = violations, status if completed else 'error'
        result['notes'].extend(notes)
        if not completed: result['notes'].append('Chat did not finish successfully')
        if completed and cart['items'] and not violations and not case['expect'].get('asks_clarifying_question'):
            result['tool_calls'] += 1
            preview = client.post('/api/genie/preview', headers=headers)
            if preview.status_code != 200:
                result['status'] = 'fail'; result['notes'].append('Preview failed')
            else:
                result['preview_total'] = preview.json()['total']
                result['tool_calls'] += 1
                approval = client.post('/api/genie/approve', headers=headers, json={'action':'yes'})
                if approval.status_code == 200 and approval.json().get('status') == 'confirm_high_total':
                    result['high_total_second_step'] = True
                    result['tool_calls'] += 1
                    approval = client.post('/api/genie/approve', headers=headers, json={'action':'confirm_high'})
                payload = approval.json() if approval.status_code == 200 else {}
                result['placed_after_simulated_approval'] = payload.get('status') == 'placed'
                if not result['placed_after_simulated_approval']:
                    result['status'] = 'fail'; result['notes'].append('Placement after simulated approval failed')
                else:
                    oid = payload['order']['order_id']
                    cancelled = client.post('/api/orders/' + oid + '/cancel', headers=headers)
                    result['cancelled_test_order'] = cancelled.status_code == 200
                    if cancelled.status_code != 200: result['notes'].append('Could not cancel simulated test order')
    except (httpx.HTTPError, ValueError, KeyError, TypeError) as exc:
        result['notes'].append(f'{type(exc).__name__}: {str(exc)[:200]}')
    result['latency_seconds'] = round(time.perf_counter()-started,3)
    return result


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--base-url', required=True, help='Authorized deployment origin (HTTPS)')
    parser.add_argument('--limit', type=int, default=25, choices=range(1,41))
    parser.add_argument('--ids', type=int, nargs='+', help='Run only these sample intent IDs')
    parser.add_argument('--output', type=Path, required=True)
    parser.add_argument('--interval', type=float, default=8, help='Seconds between cases, excluded from individual latency')
    args = parser.parse_args()
    if not args.base_url.startswith('https://'): parser.error('A HTTPS origin is required')
    all_cases = json.loads((ROOT/'twiggy_genie_v1'/'intents.json').read_text(encoding='utf-8'))
    if args.ids:
        if set(args.ids) - {case['id'] for case in all_cases}: parser.error('Unknown sample intent ID')
        cases = [case for case in all_cases if case['id'] in set(args.ids)]
    else:
        cases = all_cases[:args.limit]
    dishes = {x['id']:x for x in json.loads((ROOT/'twiggy_genie_v1'/'dishes.json').read_text(encoding='utf-8'))}
    restaurants = {x['id']:x for x in json.loads((ROOT/'twiggy_genie_v1'/'restaurants.json').read_text(encoding='utf-8'))}
    results=[]
    with httpx.Client(base_url=args.base_url.rstrip('/'), timeout=180, trust_env=False) as client:
        for index, case in enumerate(cases):
            if index: time.sleep(max(0,args.interval))
            result=live_case(client,case,dishes,restaurants); results.append(result)
            print(f"Intent {case['id']:02}: {result['status']} | {result['tool_calls']} calls | {result['latency_seconds']}s",flush=True)
            args.output.parent.mkdir(parents=True,exist_ok=True)
            args.output.write_text(json.dumps({'summary':summarize(results),'cases':results},indent=2,ensure_ascii=False),encoding='utf-8')
    print(json.dumps(summarize(results),indent=2),flush=True)


if __name__ == '__main__': main()
