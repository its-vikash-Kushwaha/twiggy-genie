import os
from pathlib import Path

from backend.import_dataset import ROOT

DB_PATH = Path(os.environ.get('TWIGGY_DB_PATH', ROOT / 'twiggy.db'))
FRONTEND_DIR = Path(os.environ.get('TWIGGY_FRONTEND_DIR', ROOT / 'frontend' / 'dist'))

def mcp_internal_url():
    return os.getenv('TWIGGY_MCP_INTERNAL_URL', 'http://127.0.0.1:8000/mcp')

def gemini_api_key():
    return os.getenv('GEMINI_API_KEY')

def gemini_model():
    return os.getenv('GEMINI_MODEL', 'gemini-3.5-flash-lite')

def mcp_transport_allowlists():
    hosts = os.getenv('TWIGGY_MCP_ALLOWED_HOSTS', 'localhost:*,127.0.0.1:*')
    origins = os.getenv('TWIGGY_MCP_ALLOWED_ORIGINS', 'http://localhost:*,http://127.0.0.1:*')
    host_list = [item.strip() for item in hosts.split(',') if item.strip()]
    origin_list = [item.strip() for item in origins.split(',') if item.strip()]
    host_list.append('127.0.0.1:8000')  # In-process Genie-to-MCP transport.
    # Vercel supplies deployment hostnames without a scheme. Custom domains
    # must still be explicitly added to the allowlists above.
    for name in ('VERCEL_URL', 'VERCEL_BRANCH_URL', 'VERCEL_PROJECT_PRODUCTION_URL'):
        hostname = os.getenv(name, '').strip()
        if hostname and '/' not in hostname and ':' not in hostname:
            host_list.append(hostname)
            origin_list.append('https://' + hostname)
    return host_list, origin_list
