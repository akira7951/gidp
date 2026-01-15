$(document).ready(function(){
    $('#table-loading').show();
    $('#scheduleTable').hide();

    setTimeout(function(){
        $('#scheduleTable').DataTable({
            'pageLength': 30,
            'lengthMenu': [[30,50,80,100],[30,50,80,100]],
            'ordering': true,
            'order': [],
            'info': true,
            'searching': true,
            'autoWidth': true,
            'deferRender': true,
            'columnDefs': [
                {'className': 'text-center','targets': '_all'}
            ],
            'language': {
                'lengthMenu': '顯示 _MENU_ 筆',
                'emptyTable': '目前無簡介翻譯設定',
                'search': '搜尋:',
                'paginate': { 'next': '下一頁','previous': '上一頁' },
                'info': '顯示第 _START_ 至 _END_ 項結果，共 _TOTAL_ 項',
                'infoEmpty': '顯示第 0 至 0 項結果，共 0 項',
                'infoFiltered': '(從 _MAX_ 項結果中過濾)',
                'loadingRecords': '載入中...',
                'processing': '處理中...'
            },
            'initComplete': function(settings,json){
                $('#table-loading').fadeOut(200,function(){
                    $('#scheduleTable').fadeIn(300);
                    $($.fn.dataTable.tables(true)).DataTable().columns.adjust();
                });
            }
        });
    },100);
});

// reload table
function reloadTableData(callback)
{
    const dt = $('#scheduleTable').DataTable();
    
    let targetUrl = window.location.href;
    const separator = targetUrl.includes('?') ? '&' : '?';
    const noCacheUrl = `${targetUrl}${separator}t=${new Date().getTime()}`;

    $.get(noCacheUrl,function(htmlData){
        const doc = new DOMParser().parseFromString(htmlData,'text/html');
        const newRows = $(doc).find('#scheduleTable tbody tr');
        
        dt.clear();

        if(newRows.length > 0){
            const firstCellText = $(newRows[0]).find('td').first().text().trim();
            // 排除無資料的提示列
            if(!(newRows.length === 1 && (firstCellText.includes('無簡介') || firstCellText.includes('No data')))){
                newRows.each(function(){
                    dt.row.add(this);
                });
            }
        }
        
        dt.draw(false);

        if(callback && typeof callback === 'function'){
            callback();
        }

    }).fail(function(){
        alert("資料同步失敗，請手動重新整理頁面");
        if (callback && typeof callback === 'function') callback();
    });
}

// display loading
function showLoading(message = '正在處理中...')
{
    $('#loading-text').text(message);
    $('#batch-loading-overlay').fadeIn(200);
}

function hideLoading()
{
    $('#batch-loading-overlay').fadeOut(200);
}

// 單筆新增
function addSingleSchedule()
{
    const cid = $('#input_single_cid').val();
    if(!cid){alert('請輸入 CID'); return;}

    $.ajax({
        url: '/schedule/company/description',
        method: 'POST',
        contentType: 'application/json',
        data: JSON.stringify({cid: parseInt(cid)}),
        success: function(res)
        {
            alert(res.message || '新增完成');
            $('#input_single_cid').val('');
            reloadTableData();
        },
        error: function(xhr)
        {
            const msg = xhr.responseJSON ? xhr.responseJSON.detail : '新增失敗';
            alert(msg);
        }
    });
}

// 批次新增
function addBatchSchedule()
{
    const rawText = $('#input_batch_cids').val();
    if(!rawText){alert('請輸入資料'); return;}

    const cids = rawText.split(/[\n,]+/).map(t=>t.trim()).filter(t=>t !== '').map(t=>parseInt(t));
    if(cids.length === 0){alert('無法解析 CID'); return;}

    showLoading(`正在批次新增 ${cids.length} 筆資料...`);

    $.ajax({
        url: '/schedule/company/description/batch',
        method: 'POST',
        contentType: 'application/json',
        data: JSON.stringify({cids: cids}),
        success: function(res)
        {
            $('#input_batch_cids').val('');
            showLoading('新增完成，正在更新列表...');

            setTimeout(function(){
                reloadTableData(function(){
                    hideLoading();
                    alert(res.message || '批次新增完成');
                });
            },1000);
        },
        error: function(xhr)
        {
            const msg = xhr.responseJSON ? xhr.responseJSON.detail: '批次新增失敗';
            alert(msg);
        }
    });
}

// 批次刪除
function deleteBatchSchedule()
{
    const rawText = $('#input_delete_cids').val();
    if(!rawText){alert('請輸入要刪除的 CID'); return;}

    const cids = rawText.split(/[\n,]+/).map(t=>t.trim()).filter(t=>t !== '').map(t=>parseInt(t));
    if(cids.length === 0){alert('無法解析 CID'); return;}

    if(confirm(`確定要刪除以下 ${cids.length} 筆公司的翻譯排程嗎？\n列表: ${cids.join(", ")}`)){
        $.ajax({
            url: '/schedule/company/description/batch',
            method: 'DELETE',
            contentType: 'application/json',
            data: JSON.stringify({cids: cids}),
            success: function(res)
            {
                alert(res.message || '刪除請求已送出');
                $('#input_delete_cids').val('');

                const dt = $('#scheduleTable').DataTable();
                const rowsToRemove = [];
                dt.rows().every(function(rowIdx){
                    const cellText = $(this.cell(rowIdx,1).node()).text().trim();
                    if(cids.includes(parseInt(cellText))){
                        rowsToRemove.push(rowIdx);
                    }
                });
                dt.rows(rowsToRemove).remove().draw(false);
            },
            error: function(xhr)
            {
                const msg = xhr.responseJSON ? xhr.responseJSON.detail : '刪除失敗';
                alert(msg);
            }
        });
    }
}

// 全部刪除
function deleteAllSchedules()
{
    if(confirm('Warning：您確定要「全部刪除」所有翻譯排程嗎？\n\n此動作將清空目前的排程列表，且無法復原！')){
        if(confirm('再次確認：真的要清空所有資料嗎？')){
            $.ajax({
                url: '/schedule/company/description/all',
                method: 'DELETE',
                success: function(res)
                {
                    alert(res.message || '已清空所有排程');
                    $('#scheduleTable').DataTable().clear().draw();
                },
                error: function(xhr)
                {
                    const msg = xhr.responseJSON ? xhr.responseJSON.detail : '清空失敗';
                    alert(msg);
                }
            });
        }
    }
}

// 刪除單筆
function deleteItem(id)
{
    if(confirm('確定刪除此項目?')){
        $.ajax({
            url: `/schedule/company/description/${id}`,
            method: 'DELETE',
            success: function(res)
            {
                alert(res.message || '刪除完成');
                reloadTableData();
            },
            error: function(xhr)
            {
                const msg = xhr.responseJSON ? xhr.responseJSON.detail : '刪除失敗';
                alert(msg)
            }
        });
    }
}

let previewModal = null;

// 預覽與編輯
function previewItem(cid)
{
    if(!cid) return;

    $('#modal_cid_display').text(cid);
    $('#modal_cid_hidden').val(cid);
    $('#en_short').val('Loading...');
    $('#en_long').val('Loading...');
    $('#zh_short').val('Loading...');
    $('#zh_long').val('Loading...');

    if(!previewModal){
        previewModal = new bootstrap.Modal(document.getElementById('previewModal'));
    }
    previewModal.show();

    $.ajax({
        url: `/schedule/company/${cid}/description`,
        method: 'GET',
        success: function(res)
        {
            if(res.success){
                const data = res.data;
                $('#en_short').val(data.short_desc || '');
                $('#en_long').val(data.long_desc || '');
                $('#zh_short').val(data.short_desc_zh || '');
                $('#zh_long').val(data.long_desc_zh || '');
            }
        },
        error: function()
        {
            alert('取得資料失敗，請稍後再試');
            $('#en_short').val('Error');
        }
    });
}

// 儲存翻譯
function saveTranslation()
{
    const cid = $('#modal_cid_hidden').val();
    const zhShort = $('#zh_short').val() || ''; 
    const zhLong = $('#zh_long').val() || '';

    if(!cid) return;

    const $btn = $('.modal-footer .btn-primary');
    const originalText = $btn.html();
    $btn.prop('disabled',true).html('<span class="spinner-border spinner-border-sm"></span> 儲存中...');

    $.ajax({
        url: `/schedule/company/${cid}/description`,
        method: 'PUT',
        contentType: 'application/json',
        data: JSON.stringify({
            short_desc_zh: zhShort,
            long_desc_zh: zhLong
        }),
        success: function(res)
        {
            if(res.success){
                alert(res.message);
                previewModal.hide();
                reloadTableData();
            }else{
                alert(res.message);
            }
        },
        error: function(xhr)
        {
            const msg = xhr.responseJSON ? xhr.responseJSON.detail : '儲存失敗';
            alert(msg);
        },
        complete: function()
        {
            $btn.prop('disabled',false).html(originalText);
        }
    });
}
