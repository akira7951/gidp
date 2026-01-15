from fastapi import APIRouter,Request
from fastapi.responses import HTMLResponse

from app.api.services import admin_service

router = APIRouter()

@router.get('/error404',response_class=HTMLResponse,summary='Error 404 Page')
async def error_page(request: Request):
    return admin_service.get_error404(request=request)

@router.get('/construction',response_class=HTMLResponse,summary='Construction Page')
async def error_page(request: Request):
    return admin_service.get_construction(request=request)

@router.get('',response_class=HTMLResponse,summary='Admin Dashboard')
async def dashboard(request: Request):
    return await admin_service.get_dashboard_data(request=request)
