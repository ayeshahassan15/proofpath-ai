from fastapi import APIRouter

from app.api.v1 import assessments, auth, careers, documents, github, learning, profiles, projects, skills

api_router = APIRouter()
for module in (auth, careers, profiles, skills, documents, assessments, github, learning, projects):
    api_router.include_router(module.router)
