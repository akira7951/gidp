from fastapi import Request
from fastapi.templating import Jinja2Templates

templates = Jinja2Templates(directory='app/views')

def get_error404(request: Request)->Jinja2Templates:
    return templates.TemplateResponse(
        'error/404.html',{'request': request}
    )

def get_construction(request: Request)->Jinja2Templates:
    return templates.TemplateResponse(
        'error/construction.html',{'request': request}
    )

async def get_dashboard_data(request: Request)->Jinja2Templates:
    users: list[dict] = [
        {
            'id': 1,
            'name': 'Alice',
            'email': 'alice@example.com',
        },
        {
            'id': 2,
            'name': 'Bob',
            'email': 'bob@example.com',
        },
        {
            'id': 3,
            'name': 'Charlie',
            'email': 'charlie@example.com',
        }
    ]
    
    stats = {
        'total_users': len(users),
        'active_stocks': 2330,
        'favorite_stocks': 45
    }
    
    return templates.TemplateResponse(
        'dashboard.html',
        {
            'request': request,
            'header_title': 'Dashboard',
            'stats': stats,
            'users': users
        }
    )
