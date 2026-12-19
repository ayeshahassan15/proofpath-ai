from fastapi import APIRouter

from app.api.v1 import (
    admin,
    assessments,
    auth,
    careers,
    documents,
    github,
    learning,
    me,
    passport,
    profiles,
    projects,
    skills,
)

api_router = APIRouter()
for module in (auth, careers, profiles, skills, documents, assessments, github, learning, projects, passport, me,
               admin):
    api_router.include_router(module.router)
