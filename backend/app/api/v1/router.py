from fastapi import APIRouter

from app.api.v1 import auth, careers, documents, profiles, skills

api_router = APIRouter()
for module in (auth, careers, profiles, skills, documents):
    api_router.include_router(module.router)
