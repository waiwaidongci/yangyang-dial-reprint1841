import logging
from contextlib import asynccontextmanager

from fastapi import APIRouter, FastAPI
from sqlalchemy.exc import IntegrityError

from migrations.bootstrap import bootstrap
from scripts.seed_demo import seed
from src.config.settings import SEED_DEMO
from src.middlewares.body_limit import BodyLimit
from src.middlewares.errors import data_conflict, invalid_data, missing_data
from src.middlewares.request_id import request_id
from src.routes import auth, datasets, retractions, runs, system


@asynccontextmanager
async def lifespan(_):
    bootstrap()
    if SEED_DEMO:
        try:
            seed()
        except Exception:
            logging.getLogger(__name__).exception('演示数据初始化失败')
    yield


def _unique_operation_id(route):
    methods = '_'.join(sorted(getattr(route, 'methods', set()) or set())).lower()
    path = getattr(route, 'path_format', getattr(route, 'path', '')).strip('/')
    safe_path = ''.join(char if (char.isalnum() or char in '_-') else '_' for char in path).strip('_')
    return f'{methods}_{safe_path}' or getattr(route, 'name', 'operation')


app = FastAPI(
    title='钟表字盘返印编码册 API', lifespan=lifespan,
    docs_url='/api/docs', openapi_url='/api/openapi.json',
    generate_unique_id_function=_unique_operation_id,
)
app.add_middleware(BodyLimit)
app.middleware('http')(request_id)
app.add_exception_handler(ValueError, invalid_data)
app.add_exception_handler(LookupError, missing_data)
app.add_exception_handler(IntegrityError, data_conflict)
api = APIRouter(prefix='/api')
for module in (system, auth, datasets, runs, retractions):
    api.include_router(module.router)
app.include_router(api)
