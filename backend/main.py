from contextlib import asynccontextmanager

from fastapi import FastAPI, HTTPException
from fastapi.middleware.cors import CORSMiddleware
from starlette.responses import JSONResponse
from starlette.staticfiles import StaticFiles

from backend import auth, carts, catalog, config, database, groups, orders, suggestions
from backend.config import ROOT
from backend.database import connect
from backend.auth import current_user
from backend.carts import add_to_cart, swap_cart_item
from backend.schemas import CartChange, SwapItem
from backend.mcp_server import create_mcp
from backend.genie import register as register_genie
from backend.security import RateLimiter

app = FastAPI(title='Twiggy Genie API')
app.add_middleware(CORSMiddleware, allow_origins=['http://localhost:5173', 'http://127.0.0.1:5173'], allow_methods=['*'], allow_headers=['*'])
rate_limiter = RateLimiter()
LIMITS = {'/api/login':15, '/api/signup':15, '/api/eval/token':120, '/api/genie/chat':30}

@app.middleware('http')
async def protect_requests(request, call_next):
    limit = LIMITS.get(request.url.path) if request.method == 'POST' else None
    host = request.client.host if request.client else 'unknown'
    if limit and not rate_limiter.allow((host,request.url.path), limit):
        response = JSONResponse({'detail':'Too many requests. Please try again later.'}, status_code=429, headers={'Retry-After':'60'})
    elif request.url.path.rstrip('/') == '/mcp':
        try:
            auth.current_user(request.headers.get('authorization'))
        except HTTPException:
            response = JSONResponse({'error':'Valid bearer token required'}, status_code=401, headers={'WWW-Authenticate':'Bearer'})
        else:
            response = await call_next(request)
    else:
        response = await call_next(request)
    response.headers['X-Content-Type-Options'] = 'nosniff'
    response.headers['X-Frame-Options'] = 'DENY'
    response.headers['Referrer-Policy'] = 'no-referrer'
    if request.url.path.startswith(('/api/', '/mcp')):
        response.headers['Cache-Control'] = 'no-store'
    return response
for router in (auth.router, catalog.router, carts.router, orders.router, groups.router, suggestions.router):
    app.include_router(router)

@app.get('/health')
def health():
    return {'ok': True}

mcp = create_mcp()
mcp_app = mcp.streamable_http_app()

@asynccontextmanager
async def lifespan(_app):
    database.initialize()
    async with mcp.session_manager.run():
        yield

app.router.lifespan_context = lifespan
app.router.routes.extend(mcp_app.routes)
register_genie(app)
if config.FRONTEND_DIR.is_dir():
    app.mount('/', StaticFiles(directory=config.FRONTEND_DIR, html=True), name='frontend')
