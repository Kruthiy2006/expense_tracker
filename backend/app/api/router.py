from fastapi import APIRouter

from app.api.routes import assistant, budget, expenses, health, insights, lifestyle, smart_cart

api_router = APIRouter(prefix="/api")
api_router.include_router(health.router)
api_router.include_router(expenses.router)
api_router.include_router(lifestyle.router)
api_router.include_router(smart_cart.router)
api_router.include_router(budget.router)
api_router.include_router(insights.router)
api_router.include_router(assistant.router)
