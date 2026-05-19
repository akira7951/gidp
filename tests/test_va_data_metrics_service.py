import pytest
import pytest_asyncio
from unittest.mock import AsyncMock,MagicMock,patch,ANY
from datetime import datetime
from fastapi import HTTPException

from app.api.services.va_data_metrics_service import (
    get_va_indicator_list,
    get_revisions,
    get_revisions_batch
)

# ─── Fixtures ───

@pytest.fixture
def mock_db():
    db = AsyncMock()
    db.add = MagicMock()
    db.commit = AsyncMock()
    db.rollback = AsyncMock()
    return db

@pytest.fixture
def mock_va_client():
    with patch('app.api.services.va_data_metrics_service.VAClient') as MockCls:
        instance = MagicMock()
        instance.login = MagicMock(return_value=0.5)
        instance.token = 'fake-jwt-token'
        MockCls.return_value = instance
        yield instance

@pytest.fixture
def mock_va_api_logs():
    with patch('app.api.services.va_data_metrics_service.VaApiLogs') as MockLog:
        yield MockLog


# ═══════════════════════════════════════════════
#  get_va_indicator_list
# ═══════════════════════════════════════════════

class TestGetVaIndicatorList:

    @pytest.mark.asyncio
    async def test_success_with_grouped_data(self,mock_db,mock_va_client,mock_va_api_logs):
        """正常情境：回傳依主指標分組的 PID 清單"""
        mock_db.scalar = AsyncMock(return_value=16904)
        mock_va_client.request_parallel = MagicMock(return_value=([{
            'success': True,
            'data': {'data': [
                {'pname': 'Revenue - YoY Growth','pid': 48382},
                {'pname': 'Revenue - Margin','pid': 48383},
                {'pname': 'EBITDA','pid': 50021},
            ]}
        }],0.3))

        result = await get_va_indicator_list(cid=380075,db=mock_db)

        assert result['success'] is True
        assert result['statistics']['total_items_retrieved'] == 3
        assert 'Revenue' in result['data']
        assert len(result['data']['Revenue']) == 2
        assert result['data']['Revenue'][0] == {'pid': 48382,'sub_item': 'YoY Growth'}
        assert result['data']['Revenue'][1] == {'pid': 48383,'sub_item': 'Margin'}
        assert result['data']['EBITDA'][0] == {'pid': 50021,'sub_item': None}
        mock_va_api_logs.assert_called_once()

    @pytest.mark.asyncio
    async def test_cid_not_found_raises_404(self,mock_db,mock_va_client,mock_va_api_logs):
        """CID 不存在時應回傳 404"""
        mock_db.scalar = AsyncMock(return_value=None)

        with pytest.raises(HTTPException) as exc_info:
            await get_va_indicator_list(cid=999999,db=mock_db)

        assert exc_info.value.status_code == 404
        assert 'does not exist' in exc_info.value.detail

    @pytest.mark.asyncio
    async def test_login_failure_raises_401(self,mock_db,mock_va_client,mock_va_api_logs):
        """登入失敗應回傳 401"""
        mock_db.scalar = AsyncMock(return_value=16904)
        mock_va_client.login = MagicMock(side_effect=Exception('Auth timeout'))

        with pytest.raises(HTTPException) as exc_info:
            await get_va_indicator_list(cid=380075,db=mock_db)

        assert exc_info.value.status_code == 401
        assert 'Login Failed' in exc_info.value.detail

    @pytest.mark.asyncio
    async def test_api_failure_returns_empty(self,mock_db,mock_va_client,mock_va_api_logs):
        """VA API 回傳失敗時，data 應為空"""
        mock_db.scalar = AsyncMock(return_value=16904)
        mock_va_client.request_parallel = MagicMock(return_value=([{
            'success': False,'data': 'Server Error'
        }],0.1))

        result = await get_va_indicator_list(cid=380075,db=mock_db)

        assert result['success'] is True
        assert result['statistics']['total_items_retrieved'] == 0
        assert len(result['data']) == 0

    @pytest.mark.asyncio
    async def test_pname_without_sub_item(self,mock_db,mock_va_client,mock_va_api_logs):
        """pname 沒有 ' - ' 分隔符時，sub_item 應為 None"""
        mock_db.scalar = AsyncMock(return_value=16904)
        mock_va_client.request_parallel = MagicMock(return_value=([{
            'success': True,
            'data': {'data': [{'pname': 'Net Income','pid': 10001}]}
        }],0.1))

        result = await get_va_indicator_list(cid=380075,db=mock_db)

        assert result['data']['Net Income'][0] == {'pid': 10001,'sub_item': None}

    @pytest.mark.asyncio
    async def test_logs_written_on_success(self,mock_db,mock_va_client,mock_va_api_logs):
        """成功時應寫入 VaApiLogs"""
        mock_db.scalar = AsyncMock(return_value=16904)
        mock_va_client.request_parallel = MagicMock(return_value=([{
            'success': True,'data': {'data': [{'pname': 'Rev','pid': 1}]}
        }],0.1))

        await get_va_indicator_list(cid=380075,db=mock_db)

        mock_va_api_logs.assert_called_once()
        call_kwargs = mock_va_api_logs.call_args[1]
        assert call_kwargs['status'] == 'Success'
        assert call_kwargs['cid'] == 380075
        assert call_kwargs['va_cid'] == 16904
        mock_db.add.assert_called_once()
        mock_db.commit.assert_awaited_once()

    @pytest.mark.asyncio
    async def test_logs_written_on_error(self,mock_db,mock_va_client,mock_va_api_logs):
        """失敗時也應寫入 VaApiLogs（finally 區塊）"""
        mock_db.scalar = AsyncMock(return_value=None)

        with pytest.raises(HTTPException):
            await get_va_indicator_list(cid=999,db=mock_db)

        mock_va_api_logs.assert_called_once()
        call_kwargs = mock_va_api_logs.call_args[1]
        assert call_kwargs['status'] == 'Failed'


# ═══════════════════════════════════════════════
#  get_revisions
# ═══════════════════════════════════════════════

class TestGetRevisions:

    def _make_api_result(self,items):
        return {
            'success': True,
            'data': {'data': items},
            'duration': 0.5
        }

    @pytest.mark.asyncio
    async def test_success_annual_and_quarterly(self,mock_db,mock_va_client,mock_va_api_logs):
        """正常情境：回傳分年度與季度的資料"""
        mock_db.scalar = AsyncMock(return_value=16904)
        mock_va_client.request = MagicMock(return_value=self._make_api_result([
            {'p': 'FY-2023','v': 10.5,'dt': 'A','r': '2024-01-01 00:00:00'},
            {'p': 'FY-2024','v': 20.3,'dt': 'A','r': '2025-01-01 00:00:00'},
            {'p': '1Q-2024','v': 5.1,'dt': 'A','r': '2024-05-01 00:00:00'},
            {'p': '2Q-2024','v': 6.2,'dt': 'A','r': '2024-08-01 00:00:00'},
        ]))

        result = await get_revisions(cid=380075,pid=48382,db=mock_db)

        assert result['success'] is True
        annual = result['data']['annual']
        quarterly = result['data']['quarterly']
        assert len(annual) == 2
        assert len(quarterly) == 2
        assert annual[0] == {'date': '2023','value': '10.5'}
        assert annual[1] == {'date': '2024','value': '20.3'}
        assert quarterly[0] == {'date': '2024Q1','value': '5.1'}
        assert quarterly[1] == {'date': '2024Q2','value': '6.2'}

    @pytest.mark.asyncio
    async def test_estimate_future_has_f_suffix(self,mock_db,mock_va_client,mock_va_api_logs):
        """未來預估值的 date 應帶 (f) 後綴"""
        mock_db.scalar = AsyncMock(return_value=16904)
        mock_va_client.request = MagicMock(return_value=self._make_api_result([
            {'p': 'FY-2028','v': 15.0,'dt': 'E','r': '2026-01-01 00:00:00'},
            {'p': '1Q-2028','v': 3.0,'dt': 'E','r': '2026-01-01 00:00:00'},
        ]))

        result = await get_revisions(cid=380075,pid=48382,db=mock_db)

        assert result['data']['annual'][0] == {'date': '2028(f)','value': '15.0'}
        assert result['data']['quarterly'][0] == {'date': '2028Q1(f)','value': '3.0'}

    @pytest.mark.asyncio
    async def test_past_estimates_filtered_out(self,mock_db,mock_va_client,mock_va_api_logs):
        """過去年份的預估值應被過濾掉"""
        mock_db.scalar = AsyncMock(return_value=16904)
        mock_va_client.request = MagicMock(return_value=self._make_api_result([
            {'p': 'FY-2020','v': 5.0,'dt': 'E','r': '2020-06-01 00:00:00'},
            {'p': 'FY-2024','v': 10.0,'dt': 'A','r': '2025-01-01 00:00:00'},
        ]))

        result = await get_revisions(cid=380075,pid=48382,db=mock_db)

        annual = result['data']['annual']
        assert len(annual) == 1
        assert annual[0]['date'] == '2024'

    @pytest.mark.asyncio
    async def test_hf_periods_filtered_out(self,mock_db,mock_va_client,mock_va_api_logs):
        """含 HF 的 period 應被過濾"""
        mock_db.scalar = AsyncMock(return_value=16904)
        mock_va_client.request = MagicMock(return_value=self._make_api_result([
            {'p': 'HF1-2024','v': 1.0,'dt': 'A','r': '2024-01-01 00:00:00'},
            {'p': 'FY-2024','v': 2.0,'dt': 'A','r': '2024-01-01 00:00:00'},
        ]))

        result = await get_revisions(cid=380075,pid=48382,db=mock_db)

        assert result['statistics']['total_items_retrieved'] == 1
        assert result['data']['annual'][0]['date'] == '2024'

    @pytest.mark.asyncio
    async def test_dedup_keeps_latest_revision(self,mock_db,mock_va_client,mock_va_api_logs):
        """同 period 多筆 revision 應保留最新的"""
        mock_db.scalar = AsyncMock(return_value=16904)
        mock_va_client.request = MagicMock(return_value=self._make_api_result([
            {'p': 'FY-2024','v': 10.0,'dt': 'A','r': '2025-01-01 00:00:00'},
            {'p': 'FY-2024','v': 12.0,'dt': 'A','r': '2025-06-01 00:00:00'},
            {'p': 'FY-2024','v': 11.0,'dt': 'A','r': '2025-03-01 00:00:00'},
        ]))

        result = await get_revisions(cid=380075,pid=48382,db=mock_db)

        assert len(result['data']['annual']) == 1
        assert result['data']['annual'][0]['value'] == '12.0'
        assert result['statistics']['total_items_retrieved'] == 1

    @pytest.mark.asyncio
    async def test_null_value_filtered(self,mock_db,mock_va_client,mock_va_api_logs):
        """v 為 None 的記錄應被過濾"""
        mock_db.scalar = AsyncMock(return_value=16904)
        mock_va_client.request = MagicMock(return_value=self._make_api_result([
            {'p': 'FY-2024','v': None,'dt': 'A','r': '2024-01-01 00:00:00'},
            {'p': 'FY-2023','v': 5.0,'dt': 'A','r': '2024-01-01 00:00:00'},
        ]))

        result = await get_revisions(cid=380075,pid=48382,db=mock_db)

        assert result['statistics']['total_items_retrieved'] == 1

    @pytest.mark.asyncio
    async def test_period_parsing_quarterly(self,mock_db,mock_va_client,mock_va_api_logs):
        """季度 period 解析：'3Q-2024' → '2024Q3'"""
        mock_db.scalar = AsyncMock(return_value=16904)
        mock_va_client.request = MagicMock(return_value=self._make_api_result([
            {'p': '3Q-2024','v': 7.5,'dt': 'A','r': '2025-01-01 00:00:00'},
        ]))

        result = await get_revisions(cid=380075,pid=48382,db=mock_db)

        assert result['data']['quarterly'][0]['date'] == '2024Q3'

    @pytest.mark.asyncio
    async def test_sorted_output(self,mock_db,mock_va_client,mock_va_api_logs):
        """輸出應按時間排序，Actual 排在同期 Estimate 前"""
        current_year = str(datetime.now().year)
        future_year = str(int(current_year) + 2)
        mock_db.scalar = AsyncMock(return_value=16904)
        mock_va_client.request = MagicMock(return_value=self._make_api_result([
            {'p': f'FY-{future_year}','v': 99.0,'dt': 'E','r': '2026-01-01 00:00:00'},
            {'p': 'FY-2020','v': 1.0,'dt': 'A','r': '2021-01-01 00:00:00'},
            {'p': f'FY-{current_year}','v': 50.0,'dt': 'A','r': '2026-01-01 00:00:00'},
        ]))

        result = await get_revisions(cid=380075,pid=48382,db=mock_db)

        dates = [r['date'] for r in result['data']['annual']]
        assert dates == ['2020',current_year,f'{future_year}(f)']

    @pytest.mark.asyncio
    async def test_cid_not_found_raises_404(self,mock_db,mock_va_client,mock_va_api_logs):
        """CID 不存在時應回傳 404"""
        mock_db.scalar = AsyncMock(return_value=None)

        with pytest.raises(HTTPException) as exc_info:
            await get_revisions(cid=999999,pid=48382,db=mock_db)

        assert exc_info.value.status_code == 404

    @pytest.mark.asyncio
    async def test_login_failure_raises_401(self,mock_db,mock_va_client,mock_va_api_logs):
        """登入失敗應回傳 401"""
        mock_db.scalar = AsyncMock(return_value=16904)
        mock_va_client.login = MagicMock(side_effect=ConnectionError('timeout'))

        with pytest.raises(HTTPException) as exc_info:
            await get_revisions(cid=380075,pid=48382,db=mock_db)

        assert exc_info.value.status_code == 401

    @pytest.mark.asyncio
    async def test_output_only_has_date_and_value(self,mock_db,mock_va_client,mock_va_api_logs):
        """輸出每筆記錄只能有 date 和 value，不能有 _r 等內部欄位"""
        mock_db.scalar = AsyncMock(return_value=16904)
        mock_va_client.request = MagicMock(return_value=self._make_api_result([
            {'p': 'FY-2024','v': 10.0,'dt': 'A','r': '2025-01-01 00:00:00'},
        ]))

        result = await get_revisions(cid=380075,pid=48382,db=mock_db)

        record = result['data']['annual'][0]
        assert set(record.keys()) == {'date','value'}


# ═══════════════════════════════════════════════
#  get_revisions_batch
# ═══════════════════════════════════════════════

class TestGetRevisionsBatch:

    @pytest.mark.asyncio
    async def test_success_multiple_pids(self,mock_db,mock_va_client,mock_va_api_logs):
        """正常情境：多 PID 同時回傳，以 PID 為 key"""
        mock_db.scalar = AsyncMock(return_value=16904)

        mock_resp_1 = AsyncMock()
        mock_resp_1.status = 200
        mock_resp_1.json = AsyncMock(return_value={'data': [
            {'p': 'FY-2024','v': 10.0,'dt': 'A','r': '2025-01-01 00:00:00'},
        ]})
        mock_resp_1.__aenter__ = AsyncMock(return_value=mock_resp_1)
        mock_resp_1.__aexit__ = AsyncMock(return_value=False)

        mock_resp_2 = AsyncMock()
        mock_resp_2.status = 200
        mock_resp_2.json = AsyncMock(return_value={'data': [
            {'p': '1Q-2024','v': 5.0,'dt': 'A','r': '2025-01-01 00:00:00'},
        ]})
        mock_resp_2.__aenter__ = AsyncMock(return_value=mock_resp_2)
        mock_resp_2.__aexit__ = AsyncMock(return_value=False)

        call_count = 0
        def mock_get(url,params=None,timeout=None):
            nonlocal call_count
            call_count += 1
            if params.get('pid') == 111:
                return mock_resp_1
            return mock_resp_2

        mock_session = AsyncMock()
        mock_session.get = MagicMock(side_effect=mock_get)
        mock_session.__aenter__ = AsyncMock(return_value=mock_session)
        mock_session.__aexit__ = AsyncMock(return_value=False)

        with patch('app.api.services.va_data_metrics_service.aiohttp.ClientSession',return_value=mock_session):
            result = await get_revisions_batch(cid=380075,pids=[111,222],db=mock_db)

        assert result['success'] is True
        assert result['statistics']['total_pids'] == 2
        assert 111 in result['data']
        assert 222 in result['data']
        assert result['data'][111]['annual'][0] == {'date': '2024','value': '10.0'}
        assert result['data'][222]['quarterly'][0] == {'date': '2024Q1','value': '5.0'}

    @pytest.mark.asyncio
    async def test_cid_not_found_raises_404(self,mock_db,mock_va_client,mock_va_api_logs):
        """CID 不存在時應回傳 404"""
        mock_db.scalar = AsyncMock(return_value=None)

        with pytest.raises(HTTPException) as exc_info:
            await get_revisions_batch(cid=999,pids=[1,2],db=mock_db)

        assert exc_info.value.status_code == 404

    @pytest.mark.asyncio
    async def test_login_failure_raises_401(self,mock_db,mock_va_client,mock_va_api_logs):
        """登入失敗應回傳 401"""
        mock_db.scalar = AsyncMock(return_value=16904)
        mock_va_client.login = MagicMock(side_effect=Exception('auth error'))

        with pytest.raises(HTTPException) as exc_info:
            await get_revisions_batch(cid=380075,pids=[1],db=mock_db)

        assert exc_info.value.status_code == 401

    @pytest.mark.asyncio
    async def test_partial_failure_skips_bad_response(self,mock_db,mock_va_client,mock_va_api_logs):
        """部分 PID 失敗時，跳過失敗的，只回傳成功的"""
        mock_db.scalar = AsyncMock(return_value=16904)

        mock_resp_ok = AsyncMock()
        mock_resp_ok.status = 200
        mock_resp_ok.json = AsyncMock(return_value={'data': [
            {'p': 'FY-2024','v': 10.0,'dt': 'A','r': '2025-01-01 00:00:00'},
        ]})
        mock_resp_ok.__aenter__ = AsyncMock(return_value=mock_resp_ok)
        mock_resp_ok.__aexit__ = AsyncMock(return_value=False)

        mock_resp_fail = AsyncMock()
        mock_resp_fail.status = 500
        mock_resp_fail.json = AsyncMock(return_value={'error': 'server error'})
        mock_resp_fail.__aenter__ = AsyncMock(return_value=mock_resp_fail)
        mock_resp_fail.__aexit__ = AsyncMock(return_value=False)

        def mock_get(url,params=None,timeout=None):
            if params.get('pid') == 111:
                return mock_resp_ok
            return mock_resp_fail

        mock_session = AsyncMock()
        mock_session.get = MagicMock(side_effect=mock_get)
        mock_session.__aenter__ = AsyncMock(return_value=mock_session)
        mock_session.__aexit__ = AsyncMock(return_value=False)

        with patch('app.api.services.va_data_metrics_service.aiohttp.ClientSession',return_value=mock_session):
            result = await get_revisions_batch(cid=380075,pids=[111,222],db=mock_db)

        assert result['success'] is True
        assert 111 in result['data']
        assert 222 not in result['data']

    @pytest.mark.asyncio
    async def test_estimate_filtering_in_batch(self,mock_db,mock_va_client,mock_va_api_logs):
        """批次查詢也應正確過濾過去的預估值"""
        mock_db.scalar = AsyncMock(return_value=16904)

        mock_resp = AsyncMock()
        mock_resp.status = 200
        mock_resp.json = AsyncMock(return_value={'data': [
            {'p': 'FY-2020','v': 5.0,'dt': 'E','r': '2020-06-01 00:00:00'},
            {'p': 'FY-2024','v': 10.0,'dt': 'A','r': '2025-01-01 00:00:00'},
            {'p': 'FY-2028','v': 20.0,'dt': 'E','r': '2026-01-01 00:00:00'},
        ]})
        mock_resp.__aenter__ = AsyncMock(return_value=mock_resp)
        mock_resp.__aexit__ = AsyncMock(return_value=False)

        mock_session = AsyncMock()
        mock_session.get = MagicMock(return_value=mock_resp)
        mock_session.__aenter__ = AsyncMock(return_value=mock_session)
        mock_session.__aexit__ = AsyncMock(return_value=False)

        with patch('app.api.services.va_data_metrics_service.aiohttp.ClientSession',return_value=mock_session):
            result = await get_revisions_batch(cid=380075,pids=[111],db=mock_db)

        annual = result['data'][111]['annual']
        dates = [r['date'] for r in annual]
        assert '2024' in dates
        assert '2028(f)' in dates
        assert '2020' not in dates
        assert '2020(f)' not in dates

    @pytest.mark.asyncio
    async def test_logs_written(self,mock_db,mock_va_client,mock_va_api_logs):
        """批次查詢完成後應寫入 VaApiLogs"""
        mock_db.scalar = AsyncMock(return_value=16904)

        mock_resp = AsyncMock()
        mock_resp.status = 200
        mock_resp.json = AsyncMock(return_value={'data': []})
        mock_resp.__aenter__ = AsyncMock(return_value=mock_resp)
        mock_resp.__aexit__ = AsyncMock(return_value=False)

        mock_session = AsyncMock()
        mock_session.get = MagicMock(return_value=mock_resp)
        mock_session.__aenter__ = AsyncMock(return_value=mock_session)
        mock_session.__aexit__ = AsyncMock(return_value=False)

        with patch('app.api.services.va_data_metrics_service.aiohttp.ClientSession',return_value=mock_session):
            await get_revisions_batch(cid=380075,pids=[111],db=mock_db)

        mock_va_api_logs.assert_called_once()
        mock_db.add.assert_called_once()
        mock_db.commit.assert_awaited_once()
