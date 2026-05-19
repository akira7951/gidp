from fastapi import HTTPException,status,UploadFile,Request
from fastapi.templating import Jinja2Templates
from typing import List,Final,Dict,Any
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy import select,update,insert,bindparam
import io,time,pandas as pd

from app.utils.time import TimeService
from app.models.company_xref import CompanyXref
from app.models.va_status import VAStatus
from app.models.company import Company

templates = Jinja2Templates(directory='app/views')

class SyncVACidConfig:
    STATUS_MAPPING: Final[Dict[str,int]] = {
        'Suspended': 0,
        'Active': 1,
        'Inactive - Acquired': 2,
        'Inactive - Bankruptcy': 3,
        'Inactive - Delisted': 4,
        'Inactive - Transitioned': 5
    }
    
    REQUIRED_COLUMNS = {'VACOMPANYID','COMPANYID','COMPANYNAME','STATUSNAME'}

class VASyncData:
    def __init__(self,db: AsyncSession,file: UploadFile):
        self.db = db
        self.file = file
        self.df: pd.DataFrame = pd.DataFrame()
        self.processed_data: List[Dict[str,Any]] = []
        self.stats = {'status': 'success','total_processed': 0,'inserted': 0,'updated': 0,'errors': []}
        self.now = TimeService.taipei_now()
        
    async def _load_file(self):
        """read Excel/CSV"""
        contents = await self.file.read()
        try:
            if self.file.filename.endswith('.csv'):
                self.df = pd.read_csv(io.BytesIO(contents))
            else:
                self.df = pd.read_excel(io.BytesIO(contents))
        except Exception as e:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail=f'檔案讀取失敗:{str(e)}'
            )
    
    def _clean_data(self):
        """資料清洗 去除無效 ID"""
        self.df.dropna(subset=['COMPANYID'],inplace=True)
        
        # conver to int
        self.df['COMPANYID'] = pd.to_numeric(self.df['COMPANYID'],errors='coerce')
        self.df['VACOMPANYID'] = pd.to_numeric(self.df['VACOMPANYID'],errors='coerce')
        
        self.df.dropna(subset=['COMPANYID','VACOMPANYID'],inplace=True)
        
        self.df['COMPANYID'] = self.df['COMPANYID'].astype(int)
        self.df['VACOMPANYID'] = self.df['VACOMPANYID'].astype(int)
        
    def _transform_data(self):
        """資料轉換 mapping status"""
        results = []
        for _,row in self.df.iterrows():
            status_str = str(row['STATUSNAME']).strip()
            status_code = SyncVACidConfig.STATUS_MAPPING.get(status_str)
            
            results.append({
                'sp_cid': row['COMPANYID'],
                'va_cid': row['VACOMPANYID'],
                'va_name': str(row['COMPANYNAME']) if pd.notna(row['COMPANYNAME']) else None,
                'va_status': status_code,
                'mapped_at': self.now
            })
        
        self.processed_data = results
        self.stats['total_processed'] = len(results)
        
    async def _sync_to_db(self):
        """資料同步 upsert"""
        if not self.processed_data:
            return
        
        upload_va_cids = [item['va_cid'] for item in self.processed_data]
        
        existing_cids = set()
        chunk_size = 2000
        for i in range(0,len(upload_va_cids),chunk_size):
            chunk = upload_va_cids[i:i+chunk_size]
            stmt = select(CompanyXref.va_cid).where(CompanyXref.va_cid.in_(chunk))
            result = await self.db.execute(stmt)
            existing_cids.update(r[0] for r in result.fetchall())
        
        to_insert = []
        to_update = []
        
        for item in self.processed_data:
            if item['va_cid'] in existing_cids:
                to_update.append(item)
            else:
                to_insert.append(item)
        
        if to_insert:
            await self.db.execute(insert(CompanyXref),to_insert)
            self.stats['inserted'] = len(to_insert)
        
        # 批次更新
        if to_update:
            for item in to_update:
                item['b_va_cid'] = item['va_cid']
            
            stmt = (
                update(CompanyXref.__table__)
                .where(CompanyXref.va_cid==bindparam('b_va_cid'))
                .values(
                    sp_cid=bindparam('sp_cid'),
                    va_name=bindparam('va_name'),
                    va_status=bindparam('va_status'),
                    mapped_at=bindparam('mapped_at')
                )
            )
            await self.db.execute(stmt,to_update)
            self.stats['updated'] = len(to_update)
        
        await self.db.commit()

    async def run(self):
        start_time = time.perf_counter()
        try:
            await self._load_file()
            self._clean_data()
            self._transform_data()
            await self._sync_to_db()
        except Exception as e:
            self.stats['status'] = 'error'
            self.stats['errors'].append(str(e))
            raise e
        finally:
            elapsed = round(time.perf_counter()-start_time,3)
            self.stats['elapsed_seconds'] = elapsed
        return self.stats

async def va_index(request: Request,db: AsyncSession)->Jinja2Templates:
    stmt = (
        select(
            CompanyXref.sp_cid,
            CompanyXref.va_cid,
            CompanyXref.va_name,
            CompanyXref.mapped_at,
            Company.company_name,
            VAStatus.status
        )
        .outerjoin(VAStatus,CompanyXref.va_status==VAStatus.code)
        .outerjoin(Company,CompanyXref.sp_cid==Company.company_id)
        .order_by(CompanyXref.sp_cid.asc())
    )
    result = await db.execute(stmt)
    rows = result.all()
    
    return templates.TemplateResponse(
        'va.html',
        {
            'request': request,
            'header_title': 'Visiblealpha 資料同步',
            'va_list': rows
        }
    )

async def upload_document(db: AsyncSession,file: UploadFile):
    pipeline = VASyncData(db,file)
    return await pipeline.run()
