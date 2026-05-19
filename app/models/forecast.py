from sqlalchemy import Column,Integer,String,Date,Numeric,DateTime,ForeignKey
from sqlalchemy.orm import relationship
from app.core.database import Base
from app.utils.time import TimeService

class ForecastReport(Base):
    __tablename__ = 'forecast_reports'
    __table_args__ = {'comment': '法人報告與財務預測主表'}
    
    id = Column(Integer,primary_key=True,index=True,autoincrement=True)
    stock_code = Column(String(10),index=True,nullable=False,comment='股票代號')
    forecast_type = Column(String(10),nullable=True,comment='預測類型: annual / quarterly')
    forecast_base_year = Column(String(20),nullable=True,comment='預測基準年/季')
    date_released = Column(Date,nullable=True,comment='發布日期')
    investment_bank_id = Column(Integer,ForeignKey('investment_banks.id'),nullable=True,comment='關聯券商對照表')
    point_of_view = Column(String(50),nullable=True,comment='投資評等與觀點')
    created_by = Column(String(30),nullable=True,comment='建立者 (操作人員帳號或 System)')
    updated_by = Column(String(30),nullable=True,comment='最後修改者')
    is_published = Column(Integer,nullable=False,default=0,comment='是否釋出給API (0=未釋出, 1=已釋出)')
    created_at = Column(DateTime,nullable=False,default=TimeService.taipei_now,comment='建立時間')
    updated_at = Column(DateTime,nullable=False,default=TimeService.taipei_now,onupdate=TimeService.taipei_now,comment='更新時間')
    
    # 關聯
    bank = relationship('InvestmentBank',lazy='joined')
    periods = relationship('ForecastPeriodData',back_populates='report',cascade='all, delete-orphan')

class ForecastPeriodData(Base):
    __tablename__ = 'forecast_period_data'
    __table_args__ = {'comment': '各期預測財務數據明細表'}
    
    id = Column(Integer,primary_key=True,index=True,autoincrement=True)
    report_id = Column(Integer, ForeignKey('forecast_reports.id',ondelete='CASCADE'),comment='關聯主表的外鍵')
    period_index = Column(Integer,comment='預測期數索引 (1~5)')
    eps = Column(Numeric(10,4),comment='預估 EPS')
    revenue = Column(Numeric(18,2),comment='預估營收')
    gross_margin = Column(Numeric(6,2),comment='預估毛利率(%)')
    operating_margin = Column(Numeric(6,2),comment='預估營業利益率(%)')
    created_at = Column(DateTime,nullable=False,default=TimeService.taipei_now,comment='建立時間')
    updated_at = Column(DateTime,nullable=False,default=TimeService.taipei_now,onupdate=TimeService.taipei_now,comment='更新時間')
    
    # 關聯回主表
    report = relationship('ForecastReport',back_populates='periods')

class InvestmentBank(Base):
    __tablename__ = 'investment_banks'
    __table_args__ = {'comment': '券商/研究機構代碼對照表'}

    id = Column(Integer,primary_key=True,index=True,autoincrement=True)
    code = Column(String(10),unique=True,nullable=False,comment='券商代碼 (例: A01, F22)')
    name = Column(String(50),nullable=False,comment='券商簡稱 (例: 一銀, JPM)')
    full_name = Column(String(100),nullable=True,comment='券商全名 (例: J.P. Morgan)')
    category = Column(String(10),nullable=False,comment='類型: 本土 / 外資')
    type_code = Column(String(20),nullable=False,comment='完整類型代碼 (例: 本土A01, 外資F22)')
    is_active = Column(Integer,nullable=False,default=1,comment='是否啟用 (0=停用, 1=啟用)')
    created_at = Column(DateTime,nullable=False,default=TimeService.taipei_now,comment='建立時間')
    updated_at = Column(DateTime,nullable=False,default=TimeService.taipei_now,onupdate=TimeService.taipei_now,comment='更新時間')
