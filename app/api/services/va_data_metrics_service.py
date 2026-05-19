import asyncio,time,aiohttp
from collections import defaultdict
from datetime import datetime
from typing import Any,Dict,List

from fastapi import HTTPException,status
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.adapters.va_client import VAClient
from app.core.config import VA_URL
from app.models.company_xref import CompanyXref
from app.models.va_api_logs import VaApiLogs

async def get_va_indicator_list(cid: int,db: AsyncSession)->Dict[str,Any]:
    start_time = time.perf_counter()
    start_dt = datetime.now()
    endpoint = '/api3/parametermeta_opssd'
    
    status_str = 'Success'
    error_msg = None
    total_items = 0
    va_cid = None
    
    try:
        va_cid = await db.scalar(select(CompanyXref.va_cid).where(CompanyXref.sp_cid==cid))
        if not va_cid:
            status_str,error_msg = 'Failed',f'S&P CID {cid} does not exist in the VA CID mapping list'
            raise HTTPException(status_code=status.HTTP_404_NOT_FOUND,detail=error_msg)
        
        client = VAClient()
        
        try:
            await asyncio.to_thread(client.login)
        except Exception as e:
            status_str,error_msg = 'Failed',f'Login Failed: {e}'
            raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED,detail=error_msg)
        
        payloads = [{'cid': va_cid,'additionalinfo': False,'format': 'json'}]
        results_list,task_duration = await asyncio.to_thread(
            client.request_parallel,
            endpoint,
            payloads,
            max_workers=20,
            method='GET'
        )
        
        grouped_data = defaultdict(list)
        
        for r in results_list:
            if not r.get('success'):
                continue
            
            api_response = r.get('data')
            if not isinstance(api_response,dict):
                continue
            
            items = api_response.get('data')
            if not isinstance(items,list):
                continue
            
            for item in items:
                raw_pname = item.get('pname','')
                pid = item.get('pid')
                
                # 拆解字串處理
                parts = raw_pname.split(' - ',1)
                main_item = parts[0].strip()
                sub_item = parts[1].strip() if len(parts) > 1 else None
                
                grouped_data[main_item].append({
                    'pid': pid,
                    'sub_item': sub_item
                })
                total_items+=1
        
        return {
            'success': True,
            'message': f'Processed CID: {cid}',
            'elapsed_seconds': round(time.perf_counter()-start_time,3),
            'statistics': {
                'total_items_retrieved': total_items,
                'thread_pool_duration': round(task_duration,3)
            },
            'data': grouped_data
        }
    except HTTPException: raise
    except Exception as e:
        status_str,error_msg = 'Error',str(e)
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=f'Internal Server Error: {error_msg}'
        )
    finally:
        if total_items == 0 and status_str == 'Success': status_str = 'Failed'
        
        log_entry = VaApiLogs(
            cid=cid,
            va_cid=va_cid,
            endpoint=endpoint,
            status=status_str,
            error_message=error_msg,
            duration_seconds=round(time.perf_counter()-start_time,3),
            total_items_retrieved=total_items,
            start_time=start_dt,
            end_time=datetime.now()
        )
        db.add(log_entry)
        try:
            await db.commit()
        except Exception:
            await db.rollback()

async def get_revisions(cid: int,pid: int,db: AsyncSession)->Dict[str,Any]:
    start_time = time.perf_counter()
    start_dt = datetime.now()
    endpoint = '/api3/revisions'
    current_year = str(start_dt.year)
    
    status_str = 'Success'
    error_msg = None
    total_items = 0
    va_cid = None
    
    try:
        # DB lookup + VA login
        client = VAClient()
        va_cid,login_result = await asyncio.gather(
            db.scalar(select(CompanyXref.va_cid).where(CompanyXref.sp_cid==cid)),
            asyncio.to_thread(client.login),
            return_exceptions=True
        )
        
        if isinstance(login_result,Exception):
            status_str,error_msg = 'Failed',f'Login Failed: {login_result}'
            raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED,detail=error_msg)
        if not va_cid:
            status_str,error_msg = 'Failed',f'S&P CID {cid} does not exist in the VA CID mapping list'
            raise HTTPException(status_code=status.HTTP_404_NOT_FOUND,detail=error_msg)
        
        # VA API 單筆直接請求
        payload = {
            'cid': va_cid,'pid': pid,
            'ds': 'SD','rfrom': '20160101','rto': 'current','format': 'json'
        }
        api_result = await asyncio.to_thread(client.request,endpoint,payload,'GET')
        api_duration = api_result.get('duration',0)
        
        # 資料處理
        annual_map: Dict[str,Dict[str,Any]] = {}
        quarterly_map: Dict[str,Dict[str,Any]] = {}
        
        if api_result.get('success') and isinstance(api_result.get('data'),dict):
            for item in api_result['data'].get('data') or []:
                p = item.get('p')
                v = item.get('v')
                if not p or 'HF' in p or v is None or not str(v):
                    continue
                
                # period 解析：'1Q-2024' → '2024Q1' / 'FY-2024' → '2024'
                year = p.split('-',1)[-1]
                is_quarterly = 'Q' in p
                period = f'{year}Q{p[0]}' if is_quarterly else year
                
                # 過去的預估值跳過，只保留 >= 當年
                dt = item.get('dt','')
                if dt == 'E' and year < current_year:
                    continue
                
                date_label = f'{period}(f)' if dt == 'E' else period
                r = item.get('r','')
                
                # 同 period+type 保留 revision 最新
                target = quarterly_map if is_quarterly else annual_map
                existing = target.get(date_label)
                if not existing or existing['_r'] < r:
                    target[date_label] = {'date': date_label,'value': str(v),'_r': r}
                    if not existing:
                        total_items+=1
        
        # 排序並清理內部欄位
        sort_key = lambda x: (x['date'].replace('(f)',''),x['date'].endswith('(f)'))
        clean = lambda m: sorted(({'date': r['date'],'value': r['value']} for r in m.values()),key=sort_key)
        
        return {
            'success': True,
            'message': f'Processed CID: {cid}, PID: {pid}',
            'elapsed_seconds': round(time.perf_counter()-start_time,3),
            'statistics': {
                'total_items_retrieved': total_items,
                'api_duration': round(api_duration,3)
            },
            'data': {'annual': clean(annual_map),'quarterly': clean(quarterly_map)}
        }
    except HTTPException: raise
    except Exception as e:
        status_str,error_msg = 'Error',str(e)
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=f'Internal Server Error: {error_msg}'
        )
    finally:
        if total_items == 0 and status_str == 'Success': status_str = 'Failed'
        
        log_entry = VaApiLogs(
            cid=cid,va_cid=va_cid,endpoint=endpoint,
            status=status_str,error_message=error_msg,
            duration_seconds=round(time.perf_counter()-start_time,3),
            total_items_retrieved=total_items,
            start_time=start_dt,end_time=datetime.now()
        )
        db.add(log_entry)
        try: await db.commit()
        except Exception: await db.rollback()

async def get_revisions_batch(cid: int,pids: List[int],db: AsyncSession)->Dict[str,Any]:
    start_time = time.perf_counter()
    start_dt = datetime.now()
    endpoint = '/api3/revisions'
    current_year = str(start_dt.year)
    
    status_str = 'Success'
    error_msg = None
    total_items = 0
    va_cid = None
    
    try:
        # DB lookup + VA login
        client = VAClient()
        va_cid,login_result = await asyncio.gather(
            db.scalar(select(CompanyXref.va_cid).where(CompanyXref.sp_cid==cid)),
            asyncio.to_thread(client.login),
            return_exceptions=True
        )
        
        if isinstance(login_result,Exception):
            status_str,error_msg = 'Failed',f'Login Failed: {login_result}'
            raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED,detail=error_msg)
        if not va_cid:
            status_str,error_msg = 'Failed',f'S&P CID {cid} does not exist in the VA CID mapping list'
            raise HTTPException(status_code=status.HTTP_404_NOT_FOUND,detail=error_msg)
        
        # aiohttp 真正並行請求
        url = f'{VA_URL.rstrip("/")}{endpoint}'
        headers = {'Authorization': f'Bearer {client.token}','Accept': 'application/json'}
        api_start = time.perf_counter()
        
        async def fetch_pid(session: aiohttp.ClientSession,pid: int):
            params = {
                'cid': va_cid,'pid': pid,
                'ds': 'SD','rfrom': '20160101','rto': 'current','format': 'json'
            }
            async with session.get(url,params=params,timeout=aiohttp.ClientTimeout(total=60)) as resp:
                data = await resp.json()
                return pid,resp.status,data
        
        async with aiohttp.ClientSession(headers=headers) as session:
            tasks = [fetch_pid(session,pid) for pid in pids]
            responses = await asyncio.gather(*tasks,return_exceptions=True)
        
        api_duration = time.perf_counter()-api_start
        
        # 資料處理
        sort_key = lambda x: (x['date'].replace('(f)',''),x['date'].endswith('(f)'))
        clean = lambda m: sorted(({'date': r['date'],'value': r['value']} for r in m.values()),key=sort_key)
        pid_results: Dict[int,Any] = {}
        
        for result in responses:
            if isinstance(result,Exception):
                continue
            
            pid_val,status_code,data = result
            if status_code < 200 or status_code >= 300 or not isinstance(data,dict):
                continue
            
            annual_map: Dict[str,Dict[str,Any]] = {}
            quarterly_map: Dict[str,Dict[str,Any]] = {}
            
            for item in data.get('data') or []:
                p = item.get('p')
                v = item.get('v')
                if not p or 'HF' in p or v is None or not str(v):
                    continue
                
                year = p.split('-',1)[-1]
                is_quarterly = 'Q' in p
                period = f'{year}Q{p[0]}' if is_quarterly else year
                
                dt = item.get('dt','')
                if dt == 'E' and year < current_year:
                    continue
                
                date_label = f'{period}(f)' if dt == 'E' else period
                r = item.get('r','')
                
                target = quarterly_map if is_quarterly else annual_map
                existing = target.get(date_label)
                if not existing or existing['_r'] < r:
                    target[date_label] = {'date': date_label,'value': str(v),'_r': r}
                    if not existing:
                        total_items+=1
            
            pid_results[pid_val] = {'annual': clean(annual_map),'quarterly': clean(quarterly_map)}
        
        return {
            'success': True,
            'message': f'Processed CID: {cid}, PIDs: {len(pids)}',
            'elapsed_seconds': round(time.perf_counter()-start_time,3),
            'statistics': {
                'total_pids': len(pids),
                'total_items_retrieved': total_items,
                'api_duration': round(api_duration,3)
            },
            'data': pid_results
        }
    except HTTPException: raise
    except Exception as e:
        status_str,error_msg = 'Error',str(e)
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=f'Internal Server Error: {error_msg}'
        )
    finally:
        if total_items == 0 and status_str == 'Success': status_str = 'Failed'
        
        log_entry = VaApiLogs(
            cid=cid,va_cid=va_cid,endpoint=endpoint,
            status=status_str,error_message=error_msg,
            duration_seconds=round(time.perf_counter()-start_time,3),
            total_items_retrieved=total_items,
            start_time=start_dt,end_time=datetime.now()
        )
        db.add(log_entry)
        try: await db.commit()
        except Exception: await db.rollback()
