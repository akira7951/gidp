"""
共用 API 錯誤回傳函式。

直接回傳 JSONResponse，格式統一為 {"success": false, "message": "..."}。
台股 API service 使用 return 呼叫即可。
"""
from fastapi.responses import JSONResponse


def not_found_response(codes_str: str, label: str):
    """查無資料 → 404"""
    return JSONResponse(
        status_code=404,
        content={'success': False, 'message': f'No data found for {codes_str} ({label})'}
    )


def invalid_metrics_response(invalid: set, allowed: set, label: str):
    """無效指標 → 400"""
    return JSONResponse(
        status_code=400,
        content={'success': False, 'message': f'Invalid {label} composite metrics: {sorted(invalid)}. Allowed: {sorted(allowed)}'}
    )
