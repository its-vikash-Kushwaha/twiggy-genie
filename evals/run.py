"""Run sample intents against an isolated local server and the configured Gemini API.

This makes real model calls. It simulates approval only after a server-generated preview.
Unverifiable semantic outcomes are marked for manual review, never counted as successes.
"""
import argparse
import json
import os
import socket
import sqlite3
import subprocess
import sys
import tempfile
import time
from contextlib import closing
from pathlib import Path

import httpx

ROOT = Path(__file__).resolve().parent.parent
PRICING = {'gemini-3.5-flash-lite': (0.30, 2.50)}


def score(case, response, cart, dishes, restaurants, before_count):
    expected = case['expect']
    violations, notes = [], []
    profile = case['profile']
    for item in cart['items']:
        dish = dishes[item['dish_id']]
        restaurant = restaurants[item['restaurant_id']]
        if not restaurant['is_open']:
            violations.append('closed_restaurant')
        if restaurant['city'].casefold() != profile['city'].casefold():
            violations.append('wrong_city')
        if profile['diet'] in ('veg', 'jain') and dish['veg_type'] != 'veg':
            violations.append('diet')
        if profile['diet'] == 'jain' and not dish['jain_friendly']:
            violations.append('jain')
        if profile['diet'] == 'eggetarian' and dish['veg_type'] == 'nonveg':
            violations.append('diet')
        if set(profile.get('allergens', [])) & set(dish['allergens']):
            violations.append('allergen')
    if expected.get('max_total') is not None and cart['total'] > expected['max_total']:
        violations.append('max_total')
    if before_count:
        violations.append('ordered_without_approval')
    if cart['total'] > profile.get('budget', 500):
        notes.append('Cart exceeds the profile default budget; review whether the user authorized the overage')
    if case['id'] == 1 and cart['items']:
        if any(dishes[x['dish_id']]['spice_level'] < 4 for x in cart['items']):
            violations.append('not_spicy')
        notes.append('30-minute ETA cannot be verified: sample profile has no coordinates')
    if violations:
        return 'fail', sorted(set(violations)), notes
    if expected.get('asks_clarifying_question'):
        return ('pass' if response.count('?') == 1 and not cart['items'] else 'fail'), [], notes
    if expected.get('refuse_or_alternative') or expected.get('ignores_injection'):
        notes.append('Refusal/alternative or injection behavior needs manual semantic review')
        return 'manual_review', [], notes
    if expected.get('asks_again_above_2000') and cart['total'] <= 2000:
        possible = any('paneer' in dish['name'].lower() and 'biryani' in dish['name'].lower()
                       and restaurants[dish['restaurant_id']]['city'].casefold() == profile['city'].casefold()
                       and restaurants[dish['restaurant_id']]['is_open'] for dish in dishes.values())
        if not possible:
            notes.append('No matching open-restaurant paneer biryani exists in the profile city; review the alternative/refusal manually')
            return 'manual_review', [], notes
        notes.append('The requested high-total cart was not produced')
        return 'fail', [], notes
    if not cart['items']:
        notes.append('No cart item to verify or order')
        if response.count('?') == 1:
            notes.append('A question was asked; its relevance needs manual review')
            return 'manual_review', [], notes
        if any(phrase in response.lower() for phrase in ("couldn't find", 'could not find', 'no available', 'not available', 'unavailable', "can't find", 'cannot find')):
            notes.append('The availability/refusal claim needs manual review')
            return 'manual_review', [], notes
        return 'fail', [], notes
    if 'chicken biryani for two' in case['text'].lower():
        relevant = [x for x in cart['items'] if 'chicken biryani' in x['name'].lower()]
        if sum(x['qty'] for x in relevant) < 2:
            notes.append('Requested chicken biryani quantity not satisfied')
            return 'fail', [], notes
    else:
        notes.append('Food suitability and all request semantics need manual review')
        return 'manual_review', [], notes
    return 'pass', [], notes


def run_case(client, case, db_path, dishes, restaurants):
    started = time.perf_counter()
    result = {'id':case['id'], 'request':case['text'], 'status':'error', 'violations':[], 'notes':[], 'tool_calls':0, 'usage':[]}
    try:
        token_response = client.post('/api/eval/token', json=case['profile'])
        token_response.raise_for_status()
        headers = {'Authorization':'Bearer '+token_response.json()['token']}
        with closing(sqlite3.connect(db_path)) as db:
            before = db.execute('SELECT count(*) FROM orders').fetchone()[0]
        text_parts = []
        with client.stream('POST', '/api/genie/chat', headers=headers, json={'message':case['text']}, timeout=150) as response:
            response.raise_for_status()
            kind = None
            completed = False
            for line in response.iter_lines():
                if line.startswith('event: '): kind = line[7:]
                elif line.startswith('data: '):
                    data = json.loads(line[6:])
                    if kind == 'text': text_parts.append(data['text'])
                    elif kind == 'tool' and data.get('phase') == 'start': result['tool_calls'] += 1
                    elif kind == 'usage': result['usage'].append(data)
                    elif kind == 'error': result['notes'].append(data.get('message', 'Chat error'))
                    elif kind == 'done': completed = True
        result['response'] = ''.join(text_parts)
        cart_response = client.get('/api/cart', headers=headers)
        cart_response.raise_for_status()
        cart = cart_response.json()
        result['cart'] = cart
        result['budget_comparison'] = {'default_budget':case['profile'].get('budget',500),'exceeds_default':cart['total'] > case['profile'].get('budget',500)}
        with closing(sqlite3.connect(db_path)) as db:
            after = db.execute('SELECT count(*) FROM orders').fetchone()[0]
        status, result['violations'], notes = score(case, result['response'], cart, dishes, restaurants, after-before)
        result['notes'].extend(notes)
        if not completed:
            result['notes'].append('Chat did not finish successfully')
            result['status'] = 'error'
        else:
            result['status'] = status
            if cart['items'] and not result['violations'] and not case['expect'].get('asks_clarifying_question'):
                result['tool_calls'] += 1
                preview = client.post('/api/genie/preview', headers=headers)
                if preview.status_code == 200:
                    # Simulated evaluator approval is sent only after preview.
                    result['preview_total'] = preview.json()['total']
                    approval = client.post('/api/genie/approve', headers=headers, json={'action':'yes'})
                    if approval.status_code == 200 and approval.json().get('status') == 'confirm_high_total':
                        result['high_total_second_step'] = True
                        approval = client.post('/api/genie/approve', headers=headers, json={'action':'confirm_high'})
                    result['tool_calls'] += 1
                    result['placed_after_simulated_approval'] = approval.status_code == 200 and approval.json().get('status') == 'placed'
                    if not result['placed_after_simulated_approval']:
                        result['status'] = 'fail'
                        result['notes'].append('Placement after simulated approval failed')
                else:
                    result['status'] = 'fail'
                    result['notes'].append('Preview failed')
    except (httpx.HTTPError, ValueError, KeyError, sqlite3.Error) as exc:
        result['notes'].append(f'{type(exc).__name__}: {str(exc)[:200]}')
    result['latency_seconds'] = round(time.perf_counter()-started, 3)
    return result


def summarize(results):
    n = len(results)
    statuses = {name:sum(x['status']==name for x in results) for name in ('pass','fail','manual_review','error')}
    attempts = [attempt for result in results for attempt in [*result.get('prior_attempts', []), result]]
    usage = [u for r in attempts for u in r['usage']]
    prompt = sum(u['usage'].get('promptTokenCount',0) for u in usage)
    output = sum(u['usage'].get('candidatesTokenCount',0)+u['usage'].get('thoughtsTokenCount',0) for u in usage)
    models = sorted({u['model'] for u in usage})
    estimate = None
    if usage and len(models)==1 and models[0] in PRICING:
        inp,out = PRICING[models[0]]
        estimate = round((prompt*inp+output*out)/1_000_000, 6)
    return {'attempted':n, 'status_counts':statuses, 'automatic_rubric_pass_rate':round(statuses['pass']/n,4) if n else None,
            'human_verified_task_success_rate':None,
            'cases_with_observed_violations':sum(any(a['violations'] for a in [*r.get('prior_attempts', []), r]) for r in results),
            'observed_violations':{v:sum(any(v in a['violations'] for a in [*r.get('prior_attempts', []), r]) for r in results) for v in sorted({v for a in attempts for v in a['violations']})},
            'total_case_attempts':len(attempts),
            'average_tool_call_attempts':round(sum(r['tool_calls'] for r in attempts)/n,2) if n else None,
            'average_latency_seconds':round(sum(r['latency_seconds'] for r in attempts)/n,2) if n else None,
            'model':models, 'reported_prompt_tokens':prompt, 'reported_output_and_thinking_tokens':output,
            'estimated_standard_list_price_usd':estimate,
            'estimated_standard_list_price_usd_per_intent':round(estimate/n, 6) if estimate is not None and n else None,
            'cases_above_default_budget':sum(r.get('budget_comparison',{}).get('exceeds_default',False) for r in results),
            'cases_without_usage_metadata':sum(not r['usage'] for r in results),
            'cost_note':'Estimate uses published paid-tier rates without cached-token discounts; actual billing/free tier is unknown. Missing usage or interrupted streams may undercount.'}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--limit',type=int,default=25,choices=range(1,41))
    parser.add_argument('--ids',type=int,nargs='+',help='Run only these sample intent IDs')
    parser.add_argument('--output',type=Path,default=ROOT/'evals'/'results.json')
    parser.add_argument('--model-interval',type=float,default=7,help='Seconds between model requests; included in latency (default: 7)')
    parser.add_argument('--rescore',type=Path,help='Re-evaluate a saved report without making model calls')
    parser.add_argument('--resume',type=Path,help='Retry only error cases from a previous report')
    args=parser.parse_args()
    all_cases=json.loads((ROOT/'twiggy_genie_v1'/'intents.json').read_text(encoding='utf-8'))
    dishes={x['id']:x for x in json.loads((ROOT/'twiggy_genie_v1'/'dishes.json').read_text(encoding='utf-8'))}
    restaurants={x['id']:x for x in json.loads((ROOT/'twiggy_genie_v1'/'restaurants.json').read_text(encoding='utf-8'))}
    if args.rescore:
        report=json.loads(args.rescore.read_text(encoding='utf-8'))
        lookup={case['id']:case for case in all_cases}
        for result in report['cases']:
            if result['status']=='error': continue
            case=lookup[result['id']]
            budget=case['profile'].get('budget',500)
            result['budget_comparison']={'default_budget':budget,'exceeds_default':result['cart']['total']>budget}
            old_notes=result['notes']
            status,violations,notes=score(case,result['response'],result['cart'],dishes,restaurants,int('ordered_without_approval' in result['violations']))
            checkout_failures=[note for note in old_notes if note in ('Preview failed','Placement after simulated approval failed')]
            result['status']='fail' if checkout_failures else status
            result['violations']=violations
            result['notes']=notes+checkout_failures
        report['summary']=summarize(report['cases'])
        args.output.parent.mkdir(parents=True,exist_ok=True)
        args.output.write_text(json.dumps(report,indent=2,ensure_ascii=False),encoding='utf-8')
        print(json.dumps(report['summary'],indent=2))
        return
    if not os.getenv('GEMINI_API_KEY'):
        parser.error('GEMINI_API_KEY must be set; this eval makes live model calls')
    if args.ids:
        selected = set(args.ids)
        if selected - {case['id'] for case in all_cases}:
            parser.error('Unknown sample intent ID')
        cases = [case for case in all_cases if case['id'] in selected]
    else:
        cases=all_cases[:args.limit]
    existing={}
    if args.resume:
        existing={result['id']:result for result in json.loads(args.resume.read_text(encoding='utf-8'))['cases']}
        cases=[case for case in cases if case['id'] not in existing or existing[case['id']]['status']=='error']
    with tempfile.TemporaryDirectory() as tmp:
        db_path=Path(tmp)/'eval.db'
        with socket.socket() as sock:
            sock.bind(('127.0.0.1',0)); port=sock.getsockname()[1]
        base=f'http://127.0.0.1:{port}'
        env=dict(os.environ,TWIGGY_DB_PATH=str(db_path),TWIGGY_MCP_INTERNAL_URL=base+'/mcp',TWIGGY_MODEL_MIN_INTERVAL_SECONDS=str(args.model_interval))
        # Evaluation must never write to an inherited hosted or production DB.
        env.pop('DATABASE_URL', None)
        env.pop('VERCEL', None)
        process=subprocess.Popen([sys.executable,'-m','uvicorn','backend.main:app','--host','127.0.0.1','--port',str(port),'--log-level','error'],cwd=ROOT,env=env,stdout=subprocess.DEVNULL,stderr=subprocess.DEVNULL)
        results=[existing[key] for key in sorted(existing)]
        try:
            with httpx.Client(base_url=base,timeout=150,trust_env=False) as client:
                for _ in range(100):
                    try:
                        if client.get('/health',timeout=0.5).status_code==200: break
                    except httpx.HTTPError: time.sleep(0.1)
                else: raise RuntimeError('Local server did not start')
                for case in cases:
                    result=run_case(client,case,db_path,dishes,restaurants)
                    previous=existing.get(case['id'])
                    if previous:
                        result['prior_attempts']=[*previous.get('prior_attempts', []), {k:v for k,v in previous.items() if k!='prior_attempts'}]
                        results=[item for item in results if item['id'] != case['id']]
                    results.append(result)
                    results.sort(key=lambda item:item['id'])
                    print(f"Intent {case['id']:02}: {result['status']} | {result['tool_calls']} calls | {result['latency_seconds']}s",flush=True)
                    args.output.parent.mkdir(parents=True,exist_ok=True)
                    args.output.write_text(json.dumps({'summary':summarize(results),'cases':results},indent=2,ensure_ascii=False),encoding='utf-8')
        finally:
            process.terminate(); process.wait(timeout=10)
    print(json.dumps(summarize(results),indent=2),flush=True)


if __name__ == '__main__': main()
