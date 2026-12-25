from contextlib import asynccontextmanager

from fastapi import FastAPI, HTTPException
from fastapi.middleware.cors import CORSMiddleware
from starlette.responses import JSONResponse

from backend import auth, carts, catalog, database, orders
from backend.config import ROOT
from backend.database import connect
from backend.auth import current_user
from backend.carts import add_to_cart, swap_cart_item
from backend.schemas import CartChange, SwapItem
from backend.mcp_server import create_mcp
from backend.genie import register as register_genie

app = FastAPI(title='Twiggy Genie API')
app.add_middleware(CORSMiddleware, allow_origins=['http://localhost:5173', 'http://127.0.0.1:5173'], allow_methods=['*'], allow_headers=['*'])
for router in (auth.router, catalog.router, carts.router, orders.router):
    app.include_router(router)

@app.get('/health')
def health():
    return {'ok': True}

@app.middleware('http')
async def authenticate_mcp(request, call_next):
    if request.url.path.rstrip('/') == '/mcp':
        try:
            auth.current_user(request.headers.get('authorization'))
        except HTTPException:
            return JSONResponse({'error':'Valid bearer token required'}, status_code=401, headers={'WWW-Authenticate':'Bearer'})
    return await call_next(request)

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
