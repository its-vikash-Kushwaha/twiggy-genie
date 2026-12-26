"""Run two multi-turn Gemini journeys on a local isolated test server."""
import argparse
import json
import os
from pathlib import Path
import socket
import subprocess
import sys
import tempfile
import time

import httpx


def chat(client, headers, message):
    response = client.post('/api/genie/chat', headers=headers, json={'message': message})
    response.raise_for_status()
    events = {}
    for block in response.text.split('\n\n'):
        lines = block.splitlines()
        if len(lines) == 2 and lines[0].startswith('event: ') and lines[1].startswith('data: '):
            events.setdefault(lines[0][7:], []).append(json.loads(lines[1][6:]))
    cart = client.get('/api/cart', headers=headers)
    cart.raise_for_status()
    return {
        'request': message, 'done': 'done' in events, 'errors': events.get('error', []),
        'model_usage_events': len(events.get('usage', [])),
        'tools': [event['name'] for event in events.get('tool', []) if event['phase'] == 'start'],
        'tool_errors': [event['message'] for event in events.get('tool', [])
                        if event['phase'] == 'error' and 'message' in event],
        'reply': ''.join(event['text'] for event in events.get('text', [])), 'cart': cart.json(),
    }


def run_journey(client, name, messages):
    signup = client.post('/api/eval/token', json={'city': 'Bengaluru', 'diet': 'veg', 'allergens': ['tree nuts']})
    signup.raise_for_status()
    headers = {'Authorization': 'Bearer ' + signup.json()['token']}
    turns = []
    for message in messages:
        turn = chat(client, headers, message)
        turns.append(turn)
        print(f'{name} turn {len(turns)}: done={turn["done"]}, model events={turn["model_usage_events"]}, tools={turn["tools"]}', flush=True)
        if not turn['done']:
            break
    return {'journey': name, 'turns': turns}


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument('--output', type=Path, default=Path('evals/results-unseen-journeys.json'))
    parser.add_argument('--interval', type=float, default=8)
    parser.add_argument('--journey', choices=('all', 'swap', 'budget'), default='all')
    args = parser.parse_args()
    scenarios = [
        ('Named dish, dietary swap, and quantity follow-up', [
            'Please put one Mysore Masala Dosa from Chaat Hub 1 in my basket.',
            'Actually replace that with a milder vegetarian item from the same kitchen, with no tree nuts.',
            'Can you increase the replacement to three servings?',
        ]),
        ('Named dish and budget carried into a later request', [
            'I want one Medu Vada from Chaat Hub 1 in my cart, with a cart budget of ₹420.',
            'Could you add another serving of the same item if it still fits the limit?',
        ]),
    ]
    if args.journey != 'all':
        scenarios = [scenarios[0 if args.journey == 'swap' else 1]]
    with tempfile.TemporaryDirectory() as tmp:
        with socket.socket() as reserve:
            reserve.bind(('127.0.0.1', 0))
            port = reserve.getsockname()[1]
        env = dict(os.environ, TWIGGY_DB_PATH=str(Path(tmp) / 'unseen.db'),
                   TWIGGY_MODEL_MIN_INTERVAL_SECONDS=str(args.interval))
        for name in ('DATABASE_URL', 'VERCEL'):
            env.pop(name, None)
        process = subprocess.Popen(
            [sys.executable, '-m', 'uvicorn', 'backend.main:app', '--host', '127.0.0.1',
             '--port', str(port), '--log-level', 'error'],
            env=env, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
        )
        try:
            with httpx.Client(base_url=f'http://127.0.0.1:{port}', timeout=160, trust_env=False) as client:
                for _ in range(100):
                    try:
                        if client.get('/health', timeout=1).is_success:
                            break
                    except httpx.HTTPError:
                        time.sleep(0.1)
                else:
                    raise RuntimeError('Local app did not start')
                results = []
                for name, messages in scenarios:
                    results.append(run_journey(client, name, messages))
                    args.output.parent.mkdir(parents=True, exist_ok=True)
                    args.output.write_text(json.dumps(results, indent=2, ensure_ascii=False), encoding='utf-8')
        finally:
            process.terminate()
            process.wait(timeout=15)


if __name__ == '__main__':
    main()
