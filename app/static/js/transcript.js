$(function () {
    /* 抑制 DataTable 錯誤彈窗 */
    $.fn.dataTable.ext.errMode = 'none';

    /* ── 全域設定 ── */
    var _perm = window.USER_PERMISSIONS || {};

    /* ══════════════════════════════════════════
       DataTable
       ══════════════════════════════════════════ */
    var _colClasses = [
        'text-center text-muted',                                   /* 0: ID */
        'text-center fw-bold text-secondary',                       /* 1: 股票代號 */
        'text-center text-muted',                                   /* 2: 法說會日期 */
        'text-center',                                              /* 3: 來源類型 */
        'text-start text-muted text-truncate',                      /* 4: 檔案名稱 */
        'text-center',                                              /* 5: 格式 */
        'text-center',                                              /* 6: 狀態 */
        'text-center',                                              /* 7: 釋出 */
        'text-center',                                              /* 8: 影片釋出 */
        'text-center text-muted small',                             /* 9: 建立時間 */
        'text-center text-muted small',                             /* 10: 更新時間 */
        'text-end'                                                  /* 11: 操作 */
    ];
    var table = $('#transcriptTable').DataTable({
        language: {
            search: '搜尋：',
            lengthMenu: '每頁 _MENU_ 筆',
            info: '第 _START_-_END_ 筆，共 _TOTAL_ 筆',
            infoEmpty: '沒有資料',
            emptyTable: '<div class="text-center text-muted py-4"><i class="bi bi-inbox d-block mb-2" style="font-size:2rem;"></i>目前沒有逐字稿資料</div>',
            paginate: { previous: '‹', next: '›' }
        },
        order: [[0, 'desc']],
        pageLength: 10,
        lengthMenu: [10, 15, 25, 50],
        columnDefs: [
            { orderable: false, targets: [-1, 7, 8] }
        ],
        createdRow: function (row) {
            $(row).children('td').each(function (i) {
                if (_colClasses[i]) $(this).attr('class', _colClasses[i]);
                if (i === 4) $(this).css('max-width', '200px');
            });
        }
    });

    /* ══════════════════════════════════════════
       共用 HTML 生成
       ══════════════════════════════════════════ */
    function statusBadge(s) {
        var map = {
            pending:    '<span class="badge badge-pending"><i class="bi bi-clock me-1"></i>等待中</span>',
            processing: '<span class="badge badge-processing"><i class="bi bi-arrow-repeat me-1 spin"></i>處理中</span>',
            completed:  '<span class="badge badge-completed"><i class="bi bi-check-lg me-1"></i>已完成</span>',
            failed:     '<span class="badge badge-failed"><i class="bi bi-exclamation-triangle me-1"></i>失敗</span>'
        };
        return map[s] || '<span class="text-muted">-</span>';
    }

    function sourceBadge(t) {
        var map = {
            url:       '<span class="badge bg-primary bg-opacity-10 text-primary border-0"><i class="bi bi-link-45deg me-1"></i>URL</span>',
            upload:    '<span class="badge bg-success bg-opacity-10 text-success border-0"><i class="bi bi-upload me-1"></i>上傳</span>',
            exclusive: '<span class="badge badge-pending"><i class="bi bi-star-fill me-1"></i>獨家</span>',
            api:       '<span class="badge bg-info bg-opacity-10 text-info border-0"><i class="bi bi-code-slash me-1"></i>API</span>',
            crawler:   '<span class="badge" style="background:rgba(13,148,136,.1);color:#0d9488;"><i class="bi bi-robot me-1"></i>爬蟲</span>',
            import:    '<span class="badge bg-secondary bg-opacity-10 text-secondary border-0"><i class="bi bi-database-down me-1"></i>資料導入</span>',
            manual:    '<span class="badge" style="background:rgba(124,58,237,.1);color:#7c3aed;"><i class="bi bi-pencil-square me-1"></i>手動新增</span>'
        };
        return map[t] || '<span class="text-muted">-</span>';
    }

    /**
     * 所有按鈕一律渲染，透過 btn-disabled 控制可否點擊。
     * 這樣 WS 更新時只需 toggle class，不需重建 DOM。
     */
    function actionButtons(d) {
        var isCompleted = d.status === 'completed';
        var isFailed    = d.status === 'failed';
        var isProcessing = d.status === 'processing';
        var id = d.id;
        var h = '<div class="btn-group btn-group-sm">';
        /* 預覽 */
        h += '<button class="btn btn-outline-secondary border-0 btn-preview' + (isCompleted ? '' : ' btn-disabled') + '" data-id="' + id + '" title="預覽逐字稿"><i class="bi bi-eye"></i></button>';
        /* 下載 */
        h += '<button class="btn btn-outline-secondary border-0 btn-download' + (isCompleted ? '' : ' btn-disabled') + (_perm.download ? '' : ' btn-no-perm') + '" data-id="' + id + '" title="' + (_perm.download ? '下載原始音檔' : '沒有權限') + '"><i class="bi bi-download"></i></button>';
        /* 原始影音 */
        if (d.audio_url) {
            h += '<a class="btn btn-outline-secondary border-0" href="' + d.audio_url + '" target="_blank" title="開啟原始影音"><i class="bi bi-play-circle"></i></a>';
        }
        /* 重試 */
        h += '<button class="btn btn-outline-secondary border-0 btn-retry' + (isFailed ? '' : ' btn-disabled') + (_perm.create ? '' : ' btn-no-perm') + '" data-id="' + id + '" title="' + (_perm.create ? '重試' : '沒有權限') + '"><i class="bi bi-arrow-clockwise"></i></button>';
        var canDelete = isCompleted || isFailed;
        /* 刪除 */
        h += '<button class="btn btn-outline-secondary border-0 btn-delete' + (canDelete ? '' : ' btn-disabled') + (_perm.delete ? '' : ' btn-no-perm') + '" data-id="' + id + '" title="' + (_perm.delete ? '刪除' : '沒有權限') + '"><i class="bi bi-trash"></i></button>';
        h += '</div>';
        return h;
    }

    function publishToggle(d) {
        var checked = d.is_published ? ' checked' : '';
        var disabled = d.status !== 'completed' ? ' disabled' : '';
        return '<div class="form-check form-switch d-flex justify-content-center mb-0">' +
            '<input class="form-check-input toggle-publish" type="checkbox" data-id="' + d.id + '"' + checked + disabled + '>' +
            '</div>';
    }

    function videoPublishToggle(d) {
        var checked = d.is_video_published ? ' checked' : '';
        var disabled = d.status !== 'completed' ? ' disabled' : '';
        return '<div class="form-check form-switch d-flex justify-content-center mb-0">' +
            '<input class="form-check-input toggle-video-publish" type="checkbox" data-id="' + d.id + '"' + checked + disabled + '>' +
            '</div>';
    }

    /* ══════════════════════════════════════════
       WebSocket 即時狀態更新
       ══════════════════════════════════════════ */
    var ws = null, wsDelay = 1000;

    function connectWS() {
        var proto = location.protocol === 'https:' ? 'wss:' : 'ws:';
        ws = new WebSocket(proto + '//' + location.host + '/transcript/ws');
        ws.onopen = function () { console.log('[WS] Connected'); wsDelay = 1000; };
        ws.onmessage = function (evt) {
            try {
                var msg = JSON.parse(evt.data);
                if (msg.type === 'transcript_update') handleWsUpdate(msg.data);
            } catch (e) { console.warn('[WS] parse error', e); }
        };
        ws.onclose = function () {
            setTimeout(function () { wsDelay = Math.min(wsDelay * 2, 30000); connectWS(); }, wsDelay);
        };
        ws.onerror = function () { ws.close(); };
    }
    connectWS();

    /**
     * WS 更新策略：
     * 使用 DataTable cell().data() API 更新，同時更新內部資料模型和 DOM。
     * 這樣篩選、排序、按鈕狀態才會同步正確。
     */
    function handleWsUpdate(d) {
        /* 找到現有 row (用 DataTable API 遍歷) */
        var rowIdx = null;
        table.rows().every(function (idx) {
            if ($(this.node()).attr('data-id') == d.id) {
                rowIdx = idx;
            }
        });

        if (rowIdx !== null) {
            /* ── 用 cell().data() 更新：同時寫入 DataTable 內部資料 + DOM ── */
            var ft = d.audio_file_type
                ? '<span class="badge bg-light text-secondary border">' + d.audio_file_type.toUpperCase() + '</span>'
                : '-';
            table.cell(rowIdx, 4).data('<span title="' + (d.audio_file_name || '') + '">' + (d.audio_file_name || '-') + '</span>');
            table.cell(rowIdx, 5).data(ft);
            table.cell(rowIdx, 6).data(statusBadge(d.status));
            table.cell(rowIdx, 7).data(publishToggle(d));
            table.cell(rowIdx, 8).data(videoPublishToggle(d));
            table.cell(rowIdx, 10).data('<span>' + d.updated_at + '</span>');
            table.cell(rowIdx, 11).data(actionButtons(d));
            table.draw(false);
        } else {
            /* ── 新增 row ── */
            var ft = d.audio_file_type
                ? '<span class="badge bg-light text-secondary border">' + d.audio_file_type.toUpperCase() + '</span>'
                : '-';
            var newRow = table.row.add([
                    '<span>' + d.id + '</span>',
                    '<span>' + d.stock_code + '</span>',
                    '<span>' + d.earnings_call_date + '</span>',
                    sourceBadge(d.source_type),
                    '<span title="' + (d.audio_file_name || '') + '">' + (d.audio_file_name || '-') + '</span>',
                    ft,
                    statusBadge(d.status),
                    publishToggle(d),
                    videoPublishToggle(d),
                    '<span>' + d.created_at + '</span>',
                    '<span>' + d.updated_at + '</span>',
                    actionButtons(d)
                ]).draw(false);
            $(newRow.node()).attr('data-id', d.id);
        }

        updateStats();
    }

    /* ── 更新統計卡片 ── */
    function updateStats() {
        var t = 0, c = 0, p = 0, f = 0;
        table.rows().every(function () {
            t++;
            var h = this.data()[6] || '';
            if (h.indexOf('已完成') !== -1) c++;
            else if (h.indexOf('處理中') !== -1) p++;
            else if (h.indexOf('失敗') !== -1) f++;
        });
        $('#statTotal').text(t);
        $('#statCompleted').text(c);
        $('#statProcessing').text(p);
        $('#statFailed').text(f);
    }

    /* ══════════════════════════════════════════
       篩選 / 重整
       ══════════════════════════════════════════ */
    function updateClearBtn() {
        var has = $('#filterStatus').val() || $('#filterSource').val();
        $('#btnClearFilters').toggleClass('d-none', !has);
    }
    $('#filterStatus').on('change', function () { table.column(6).search($(this).val()).draw(); updateClearBtn(); });
    $('#filterSource').on('change', function () { table.column(3).search($(this).val()).draw(); updateClearBtn(); });
    $('#btnClearFilters').on('click', function () {
        $('#filterStatus, #filterSource').val('');
        table.columns().search('').draw();
        updateClearBtn();
    });
    $('#btnRefresh').on('click', function () { location.reload(); });

    /* ══════════════════════════════════════════
       批次 URL 上傳
       ══════════════════════════════════════════ */
    function updateUrlRowNums() {
        $('#batchUrlBody tr').each(function (i) { $(this).find('.batch-row-num').text(i + 1); });
        $('#urlRowCount').text($('#batchUrlBody tr').length);
    }

    $('#btnAddUrlRow').on('click', function () {
        var $row = $(
            '<tr>' +
            '<td class="text-muted batch-row-num"></td>' +
            '<td><input type="text" class="form-control form-control-sm bg-light border-0 batch-stock" placeholder="例：2330" maxlength="20"></td>' +
            '<td><input type="date" class="form-control form-control-sm bg-light border-0 batch-date"></td>' +
            '<td><input type="url" class="form-control form-control-sm bg-light border-0 batch-url" placeholder="https://..."></td>' +
            '<td><input type="file" class="form-control form-control-sm bg-light border-0 batch-pdf-zh" accept=".pdf,.pptx"></td>' +
            '<td><input type="file" class="form-control form-control-sm bg-light border-0 batch-pdf-en" accept=".pdf,.pptx"></td>' +
            '<td class="text-center"><input type="checkbox" class="form-check-input batch-exclusive"></td>' +
            '<td><button type="button" class="btn btn-sm btn-link text-danger p-0 batch-remove-row" title="移除"><i class="bi bi-x-lg"></i></button></td>' +
            '</tr>'
        );
        $('#batchUrlBody').append($row);
        updateUrlRowNums();
        $row.find('.batch-stock').focus();
    });

    $(document).on('click', '.batch-remove-row', function () {
        if ($('#batchUrlBody tr').length <= 1) { $('#batchUrlBody input').val(''); return; }
        $(this).closest('tr').remove();
        updateUrlRowNums();
    });

    $('#btnClearUrlRows').on('click', function () {
        $('#batchUrlBody').find('input[type!=file]').val('').prop('checked', false);
        $('#batchUrlBody').find('input[type=file]').val('');
        $('#batchUrlBody tr:gt(0)').remove();
        updateUrlRowNums();
    });

    $('#btnSubmitUrlBatch').on('click', function () {
        var rows = [], hasError = false;
        $('#batchUrlBody tr').each(function () {
            var $tr   = $(this);
            var stock = $tr.find('.batch-stock').val().trim();
            var date  = $tr.find('.batch-date').val();
            var url   = $tr.find('.batch-url').val().trim();
            var excl  = $tr.find('.batch-exclusive').is(':checked');
            var pdfZhEl = $tr.find('.batch-pdf-zh')[0];
            var pdfEnEl = $tr.find('.batch-pdf-en')[0];
            var pdfZh = pdfZhEl && pdfZhEl.files[0] ? pdfZhEl.files[0] : null;
            var pdfEn = pdfEnEl && pdfEnEl.files[0] ? pdfEnEl.files[0] : null;
            if (!stock && !date && !url) return;
            if (!stock || !date || !url) {
                hasError = true;
                $tr.find('input:not([type=checkbox]):not([type=file])').each(function () {
                    $(this).toggleClass('is-invalid', !$(this).val().trim());
                });
                return;
            }
            if (!/^\d{4}-\d{2}-\d{2}$/.test(date) || isNaN(new Date(date).getTime())) {
                hasError = true;
                $tr.find('.batch-date').addClass('is-invalid');
                showToast('danger', '日期格式錯誤，請使用 YYYY-MM-DD');
                return;
            }
            $tr.find('input').removeClass('is-invalid');
            rows.push({ stock_code: stock, earnings_call_date: date, audio_url: url, is_exclusive: excl, pdf_zh: pdfZh, pdf_en: pdfEn });
        });
        if (hasError) { showToast('danger', '請填寫所有必填欄位'); return; }
        if (!rows.length) { showToast('info', '請至少輸入一筆資料'); return; }

        var $btn = $(this), done = 0, fail = 0, total = rows.length;
        $btn.prop('disabled', true).html('<span class="spinner-border spinner-border-sm me-1"></span>送出中...');
        (function sendNext(i) {
            if (i >= total) {
                $btn.prop('disabled', false).html('<i class="bi bi-send me-1"></i>批次送出');
                showToast(fail ? 'warning' : 'success',
                    fail ? '完成 ' + done + '/' + total + ' 筆，' + fail + ' 筆失敗'
                         : '已成功建立 ' + done + ' 筆轉譯任務，狀態將即時更新');
                if (!fail) {
                    $('#batchUrlBody').find('input[type!=file]').val('').prop('checked', false);
                    $('#batchUrlBody').find('input[type=file]').val('');
                    $('#batchUrlBody tr:gt(0)').remove();
                    updateUrlRowNums();
                }
                return;
            }
            var fd = new FormData();
            fd.append('stock_code', rows[i].stock_code);
            fd.append('earnings_call_date', rows[i].earnings_call_date);
            fd.append('audio_url', rows[i].audio_url);
            fd.append('is_exclusive', rows[i].is_exclusive ? 'true' : 'false');
            if (rows[i].pdf_zh) fd.append('pdf_file_zh', rows[i].pdf_zh);
            if (rows[i].pdf_en) fd.append('pdf_file_en', rows[i].pdf_en);
            $.ajax({
                url: '/transcript/batch', method: 'POST',
                data: fd, processData: false, contentType: false,
                success: function () { done++; },
                error:   function () { fail++; },
                complete: function () { sendNext(i + 1); }
            });
        })(0);
    });

    /* ══════════════════════════════════════════
       批次檔案上傳
       ══════════════════════════════════════════ */
    var batchFiles = [];
    var $dropZone = $('#dropZone'), $fileInput = $('#audioFiles');

    $dropZone.on('click', function (e) { if (!$(e.target).closest('input').length) $fileInput.trigger('click'); });
    $dropZone.on('dragover', function (e) { e.preventDefault(); $dropZone.addClass('dragover'); });
    $dropZone.on('dragleave drop', function () { $dropZone.removeClass('dragover'); });
    $dropZone.on('drop', function (e) { e.preventDefault(); addFiles(e.originalEvent.dataTransfer.files); });
    $fileInput.on('change', function () { addFiles(this.files); this.value = ''; });

    function addFiles(fileList) {
        for (var i = 0; i < fileList.length; i++) batchFiles.push({ file: fileList[i], stock: '', date: '', exclusive: false, pdf_zh: null, pdf_en: null });
        renderFileTable();
    }

    function renderFileTable() {
        var $body = $('#batchFileBody').empty();
        $.each(batchFiles, function (i, item) {
            var sizeMB = (item.file.size / 1024 / 1024).toFixed(1);
            $body.append(
                '<tr>' +
                '<td class="text-muted">' + (i + 1) + '</td>' +
                '<td><input type="text" class="form-control form-control-sm bg-light border-0 file-batch-stock" data-idx="' + i + '" placeholder="例：2330" maxlength="20" value="' + (item.stock || '') + '"></td>' +
                '<td><input type="date" class="form-control form-control-sm bg-light border-0 file-batch-date" data-idx="' + i + '" value="' + (item.date || '') + '"></td>' +
                '<td class="text-muted small text-truncate" style="max-width:180px;" title="' + item.file.name + '"><i class="bi bi-file-earmark-music me-1"></i>' + item.file.name + '</td>' +
                '<td class="text-muted small">' + sizeMB + ' MB</td>' +
                '<td><input type="file" class="form-control form-control-sm bg-light border-0 file-batch-pdf-zh" data-idx="' + i + '" accept=".pdf,.pptx"></td>' +
                '<td><input type="file" class="form-control form-control-sm bg-light border-0 file-batch-pdf-en" data-idx="' + i + '" accept=".pdf,.pptx"></td>' +
                '<td class="text-center"><input type="checkbox" class="form-check-input file-batch-exclusive" data-idx="' + i + '"' + (item.exclusive ? ' checked' : '') + '></td>' +
                '<td><button type="button" class="btn btn-sm btn-link text-danger p-0 file-batch-remove" data-idx="' + i + '" title="移除"><i class="bi bi-x-lg"></i></button></td>' +
                '</tr>'
            );
        });
        var has = batchFiles.length > 0;
        $('#fileListSection').toggleClass('d-none', !has);
        $('#btnClearFiles, #btnSubmitFileBatch').toggleClass('d-none', !has);
        $('#fileRowCount').text(batchFiles.length);
    }

    $(document).on('input', '.file-batch-stock', function () { batchFiles[$(this).data('idx')].stock = $(this).val().trim(); });
    $(document).on('input', '.file-batch-date',  function () { batchFiles[$(this).data('idx')].date  = $(this).val(); });
    $(document).on('change', '.file-batch-exclusive', function () { batchFiles[$(this).data('idx')].exclusive = $(this).is(':checked'); });
    $(document).on('change', '.file-batch-pdf-zh', function () { batchFiles[$(this).data('idx')].pdf_zh = this.files[0] || null; });
    $(document).on('change', '.file-batch-pdf-en', function () { batchFiles[$(this).data('idx')].pdf_en = this.files[0] || null; });
    $(document).on('click', '.file-batch-remove', function () { batchFiles.splice($(this).data('idx'), 1); renderFileTable(); });
    $('#btnClearFiles').on('click', function () { batchFiles = []; renderFileTable(); });

    $('#btnSubmitFileBatch').on('click', function () {
        var hasErr = false;
        $.each(batchFiles, function (_, item) { if (!item.stock || !item.date) hasErr = true; });
        if (hasErr) { showToast('danger', '請為每個檔案填寫股票代號和日期'); return; }

        var $btn = $(this), done = 0, fail = 0, total = batchFiles.length;
        $btn.prop('disabled', true).html('<span class="spinner-border spinner-border-sm me-1"></span>上傳中...');
        (function uploadNext(i) {
            if (i >= total) {
                $btn.prop('disabled', false).html('<i class="bi bi-upload me-1"></i>批次上傳');
                showToast(fail ? 'warning' : 'success',
                    fail ? '完成 ' + done + '/' + total + ' 個，' + fail + ' 個失敗'
                         : '已成功上傳 ' + done + ' 個檔案，狀態將即時更新');
                if (!fail) { batchFiles = []; renderFileTable(); }
                return;
            }
            var fd = new FormData();
            fd.append('stock_code', batchFiles[i].stock);
            fd.append('earnings_call_date', batchFiles[i].date);
            fd.append('is_exclusive', batchFiles[i].exclusive ? 'true' : 'false');
            fd.append('file', batchFiles[i].file);
            if (batchFiles[i].pdf_zh) fd.append('pdf_file_zh', batchFiles[i].pdf_zh);
            if (batchFiles[i].pdf_en) fd.append('pdf_file_en', batchFiles[i].pdf_en);
            $.ajax({
                url: '/transcript/upload', method: 'POST', data: fd,
                processData: false, contentType: false,
                success: function () { done++; },
                error:   function () { fail++; },
                complete: function () { uploadNext(i + 1); }
            });
        })(0);
    });

    /* ══════════════════════════════════════════
       手動新增逐字稿
       ══════════════════════════════════════════ */
    $('#manualText').on('input', function () {
        $('#manualCharCount').text($(this).val().length + ' 字');
    });

    $('#btnClearManual').on('click', function () {
        $('#manualStock, #manualDate, #manualText').val('');
        $('#manualPdfZh, #manualPdfEn').val('');
        $('#manualCharCount').text('0 字');
    });

    $('#btnSubmitManual').on('click', function () {
        var stock = $('#manualStock').val().trim();
        var date  = $('#manualDate').val();
        var text  = $('#manualText').val().trim();
        var pdfZh = $('#manualPdfZh')[0].files[0];
        var pdfEn = $('#manualPdfEn')[0].files[0];

        if (!stock) { showToast('danger', '請輸入股票代號'); $('#manualStock').focus(); return; }
        if (!date)  { showToast('danger', '請選擇法說會日期'); $('#manualDate').focus(); return; }
        if (!text && !pdfZh && !pdfEn) { showToast('danger', '請輸入逐字稿內容或上傳 PDF'); return; }

        var fd = new FormData();
        fd.append('stock_code', stock);
        fd.append('earnings_call_date', date);
        fd.append('text', text);
        if (pdfZh) fd.append('pdf_file_zh', pdfZh);
        if (pdfEn) fd.append('pdf_file_en', pdfEn);

        var $btn = $(this);
        $btn.prop('disabled', true).html('<span class="spinner-border spinner-border-sm me-1"></span>新增中...');

        $.ajax({
            url: '/transcript/manual',
            method: 'POST',
            data: fd,
            processData: false,
            contentType: false,
            success: function (res) {
                if (res.success) {
                    showToast('success', res.detail || '手動新增成功');
                    $('#manualStock, #manualDate, #manualText').val('');
                    $('#manualPdfZh, #manualPdfEn').val('');
                    $('#manualCharCount').text('0 字');
                } else {
                    showToast('danger', res.detail || '新增失敗');
                }
            },
            error: function (xhr) {
                showToast('danger', (xhr.responseJSON && xhr.responseJSON.detail) || '新增失敗');
            },
            complete: function () {
                $btn.prop('disabled', false).html('<i class="bi bi-check-lg me-1"></i>新增逐字稿');
            }
        });
    });

    /* ══════════════════════════════════════════
       操作按鈕 (Preview / Download / Delete / Retry)
       ══════════════════════════════════════════ */


    /* ── Preview ── */
    var _previewId = null, _previewRawText = '';
    var _previewOrigStock = '', _previewOrigDate = '';

    $(document).on('click', '.btn-preview:not(.btn-disabled):not(.btn-no-perm)', function () {
        var id = $(this).attr('data-id');
        _previewId = id;
        var $row = $(this).closest('tr');
        /* 先用表格值快速填入 */
        var quickStock = $row.find('td:eq(1)').text().trim();
        var quickDate  = $row.find('td:eq(2)').text().trim();
        $('#previewStockCodeInput').val(quickStock).prop('readonly', true)
            .css({'background':'#f8f9fa','border-color':'#dee2e6'});
        $('#previewDateInput').val(quickDate).prop('readonly', true)
            .css({'background':'#f8f9fa','border-color':'#dee2e6'});
        _previewOrigStock = quickStock;
        _previewOrigDate  = quickDate;
        $('#previewText').html('<div class="text-center text-muted py-5"><div class="spinner-border spinner-border-sm me-2"></div>載入中...</div>');
        $('#previewTextCount').text('');
        $('#previewModal').modal('show');

        $.ajax({
            url: '/transcript/' + id + '/content',
            method: 'GET',
            success: function (res) {
                if (res.success && res.data && res.data.text) {
                    _previewRawText = res.data.text;
                    var $wrap = $('<div>').css({'white-space':'pre-wrap','line-height':'1.8'}).text(res.data.text);
                    $('#previewText').empty().append($wrap);
                    $('#previewTextCount').text(res.data.text.length + ' 字');
                    /* 用 API 回傳值更新 meta 欄位（更準確）*/
                    if (res.data.stock_code !== undefined) {
                        $('#previewStockCodeInput').val(res.data.stock_code);
                        _previewOrigStock = res.data.stock_code;
                    }
                    if (res.data.earnings_call_date !== undefined) {
                        $('#previewDateInput').val(res.data.earnings_call_date);
                        _previewOrigDate = res.data.earnings_call_date;
                    }
                } else {
                    $('#previewText').html('<div class="text-center text-muted py-5">找不到逐字稿內容</div>');
                }
            },
            error: function () {
                $('#previewText').html('<div class="text-center text-danger py-5">載入失敗</div>');
            }
        });
    });

    /* ── Download ── */
    $(document).on('click', '.btn-download:not(.btn-disabled):not(.btn-no-perm)', function () {
        var id = $(this).attr('data-id');
        $.ajax({
            url: '/transcript/download/' + id,
            method: 'GET',
            success: function (res) {
                if (res.success && res.data && res.data.url) {
                    window.open(res.data.url, '_blank');
                } else if (res.success && res.url) {
                    window.open(res.url, '_blank');
                } else {
                    showToast('danger', res.detail || '無法取得下載連結');
                }
            },
            error: function (xhr) {
                showToast('danger', (xhr.responseJSON && xhr.responseJSON.detail) || '下載失敗');
            }
        });
    });

    /* ── Delete ── */
    var pendingDeleteId = null;

    $(document).on('click', '.btn-delete:not(.btn-disabled):not(.btn-no-perm)', function () {
        pendingDeleteId = $(this).attr('data-id');
        $('#deleteModal').modal('show');
    });

    $('#btnConfirmDelete').on('click', function () {
        if (!pendingDeleteId) return;
        var $btn = $(this);
        $btn.prop('disabled', true).html('<span class="spinner-border spinner-border-sm me-1"></span>刪除中...');
        $.ajax({
            url: '/transcript/' + pendingDeleteId,
            method: 'DELETE',
            success: function (res) {
                if (res.success) {
                    showToast('success', '已刪除');
                    var $row = $('button.btn-delete[data-id="' + pendingDeleteId + '"]').closest('tr');
                    table.row($row).remove().draw(false);
                    updateStats();
                } else {
                    showToast('danger', res.detail || '刪除失敗');
                }
            },
            error: function (xhr) {
                showToast('danger', (xhr.responseJSON && xhr.responseJSON.detail) || '刪除失敗');
            },
            complete: function () {
                $btn.prop('disabled', false).html('確認刪除');
                $('#deleteModal').modal('hide');
                pendingDeleteId = null;
            }
        });
    });

    /* ── Retry ── */
    $(document).on('click', '.btn-retry:not(.btn-disabled):not(.btn-no-perm)', function () {
        var id = $(this).attr('data-id');
        var $btn = $(this);
        if (!confirm('確定要重試此逐字稿任務嗎？')) return;
        $btn.prop('disabled', true).html('<span class="spinner-border spinner-border-sm"></span>');
        $.ajax({
            url: '/transcript/' + id + '/retry',
            method: 'POST',
            success: function (res) {
                if (res.success) {
                    showToast('success', res.detail || '已重新排入佇列');
                    setTimeout(function () { location.reload(); }, 1000);
                } else {
                    showToast('danger', res.detail || '重試失敗');
                }
            },
            error: function (xhr) {
                showToast('danger', (xhr.responseJSON && xhr.responseJSON.detail) || '重試失敗');
            },
            complete: function () {
                $btn.prop('disabled', false).html('<i class="bi bi-arrow-clockwise"></i>');
            }
        });
    });

    /* ── Toggle Publish ── */
    $(document).on('change', '.toggle-publish', function () {
        var $cb = $(this);
        var id = $cb.attr('data-id');
        $cb.prop('disabled', true);
        $.ajax({
            url: '/transcript/' + id + '/publish',
            method: 'PATCH',
            success: function (res) {
                if (res.success) {
                    $cb.prop('checked', res.is_published);
                    showToast('success', res.is_published ? '已釋出至 API' : '已取消釋出');
                } else {
                    $cb.prop('checked', !$cb.prop('checked'));
                    showToast('danger', res.detail || '切換失敗');
                }
            },
            error: function (xhr) {
                $cb.prop('checked', !$cb.prop('checked'));
                showToast('danger', (xhr.responseJSON && xhr.responseJSON.detail) || '切換失敗');
            },
            complete: function () {
                $cb.prop('disabled', false);
            }
        });
    });

    /* ── Toggle Video Publish ── */
    $(document).on('change', '.toggle-video-publish', function () {
        var $cb = $(this);
        var id = $cb.attr('data-id');
        console.log('Toggling video publish for ID:', id);
        $cb.prop('disabled', true);
        $.ajax({
            url: '/transcript/' + id + '/video_publish',
            method: 'PATCH',
            success: function (res) {
                if (res.success) {
                    $cb.prop('checked', res.is_video_published);
                    showToast('success', res.is_video_published ? '影片已釋出' : '影片已取消釋出');
                } else {
                    $cb.prop('checked', !$cb.prop('checked'));
                    showToast('danger', res.detail || '切換失敗');
                }
            },
            error: function (xhr) {
                $cb.prop('checked', !$cb.prop('checked'));
                showToast('danger', (xhr.responseJSON && xhr.responseJSON.detail) || '切換失敗');
            },
            complete: function () {
                $cb.prop('disabled', false);
            }
        });
    });

    /* ══════════════════════════════════════════
       Preview 編輯 / 複製
       ══════════════════════════════════════════ */
    function enterEditMode() {
        $('#previewEditArea').val(_previewRawText).removeClass('d-none');
        $('#previewText').addClass('d-none');
        $('#btnEditContent, #btnCopyContent').addClass('d-none');
        $('#btnCancelEdit, #btnSaveContent').removeClass('d-none');
        /* 讓 meta 欄位可編輯 */
        $('.preview-meta-field').prop('readonly', false)
            .css({'background':'#fff','border-color':'#86b7fe'});
    }
    function exitEditMode() {
        $('#previewEditArea').addClass('d-none');
        $('#previewText').removeClass('d-none');
        $('#btnCancelEdit, #btnSaveContent').addClass('d-none');
        $('#btnEditContent, #btnCopyContent').removeClass('d-none');
        /* 恢復 meta 欄位為唯讀 */
        $('.preview-meta-field').prop('readonly', true)
            .css({'background':'#f8f9fa','border-color':'#dee2e6'});
        /* 還原 meta 欄位值 */
        $('#previewStockCodeInput').val(_previewOrigStock);
        $('#previewDateInput').val(_previewOrigDate);
    }

    $('#btnEditContent').on('click', enterEditMode);
    $('#btnCancelEdit').on('click', exitEditMode);
    $('#previewModal').on('hidden.bs.modal', exitEditMode);

    $('#btnSaveContent').on('click', function () {
        if (!_previewId) return;
        var newText = $('#previewEditArea').val();
        var newStock = $('#previewStockCodeInput').val().trim();
        var newDate  = $('#previewDateInput').val();
        var $btn = $(this);
        $btn.prop('disabled', true).html('<span class="spinner-border spinner-border-sm me-1"></span>儲存中...');

        var payload = { text: newText };
        /* 只有變更才送 */
        if (newStock !== _previewOrigStock) payload.stock_code = newStock;
        if (newDate  !== _previewOrigDate)  payload.earnings_call_date = newDate;

        $.ajax({
            url: '/transcript/' + _previewId + '/content',
            method: 'PUT',
            contentType: 'application/json',
            data: JSON.stringify(payload),
            success: function (res) {
                if (res.success) {
                    _previewRawText = newText;
                    _previewOrigStock = newStock;
                    _previewOrigDate  = newDate;
                    var html = $('<div>').text(newText).html().replace(/\n/g, '<br>');
                    $('#previewText').html('<div style="white-space:pre-wrap;line-height:1.8;">' + html + '</div>');
                    $('#previewTextCount').text(newText.length + ' 字');
                    exitEditMode();
                    showToast('success', '已儲存');
                } else {
                    showToast('danger', res.detail || '儲存失敗');
                }
            },
            error: function (xhr) {
                showToast('danger', (xhr.responseJSON && xhr.responseJSON.detail) || '儲存失敗');
            },
            complete: function () {
                $btn.prop('disabled', false).html('<i class="bi bi-check-lg me-1"></i>儲存');
            }
        });
    });

    $('#btnCopyContent').on('click', function () {
        var text = $('#previewText').text();
        if (!text.trim()) { showToast('info', '沒有可複製的內容'); return; }
        navigator.clipboard.writeText(text).then(
            function () { showToast('success', '已複製到剪貼簿'); },
            function () { showToast('danger', '複製失敗'); }
        );
    });

    /* ══════════════════════════════════════════
       Prompt 管理
       ══════════════════════════════════════════ */
    var origA = '', origB = '';

    function loadPrompts() {
        var res = window.SERVER_PROMPT_DATA || {};
        $('#promptStepA').val((res.stepA && res.stepA.content) || '');
        $('#promptStepB').val((res.stepB && res.stepB.content) || '');
        origA = $('#promptStepA').val();
        origB = $('#promptStepB').val();
        updatePromptMeta();
        if (res.stepA && res.stepA.updated_at) $('#stepAUpdatedAt').html('<i class="bi bi-clock-history me-1"></i>最後更新：' + res.stepA.updated_at);
        if (res.stepB && res.stepB.updated_at) $('#stepBUpdatedAt').html('<i class="bi bi-clock-history me-1"></i>最後更新：' + res.stepB.updated_at);
    }

    function checkUnsaved() {
        var ac = $('#promptStepA').val() !== origA, bc = $('#promptStepB').val() !== origB;
        $('#promptUnsavedBadge').toggleClass('d-none', !(ac || bc));
        $('#promptStepA').toggleClass('prompt-unsaved', ac).closest('.prompt-panel').toggleClass('prompt-panel-changed', ac);
        $('#promptStepB').toggleClass('prompt-unsaved', bc).closest('.prompt-panel').toggleClass('prompt-panel-changed', bc);
    }

    function updatePromptMeta() {
        var a = $('#promptStepA').val(), b = $('#promptStepB').val();
        $('#stepACharCount').text(a.length); $('#stepALineCount').text(a.split('\n').length);
        $('#stepBCharCount').text(b.length); $('#stepBLineCount').text(b.split('\n').length);
    }

    $('#promptStepA, #promptStepB').on('input', function () { updatePromptMeta(); checkUnsaved(); });

    $('#btnSavePrompt').on('click', function () {
        var $btn = $(this), aVal = $('#promptStepA').val(), bVal = $('#promptStepB').val();
        var ac = aVal !== origA, bc = bVal !== origB;
        if (!ac && !bc) { showToast('info', '沒有需要儲存的變更'); return; }
        $btn.prop('disabled', true).html('<span class="spinner-border spinner-border-sm me-1"></span>儲存中...');
        var payload = {};
        if (ac) payload.stepA = aVal;
        if (bc) payload.stepB = bVal;
        $.ajax({
            url: '/transcript/prompts', method: 'PUT',
            contentType: 'application/json', data: JSON.stringify(payload),
            success: function (res) {
                if (ac) origA = aVal;
                if (bc) origB = bVal;
                checkUnsaved();
                showToast('success', 'Prompt 已儲存');
                if (res.stepA && res.stepA.updated_at) $('#stepAUpdatedAt').html('<i class="bi bi-clock-history me-1"></i>最後更新：' + res.stepA.updated_at);
                if (res.stepB && res.stepB.updated_at) $('#stepBUpdatedAt').html('<i class="bi bi-clock-history me-1"></i>最後更新：' + res.stepB.updated_at);
            },
            error: function (xhr) { showToast('danger', (xhr.responseJSON && xhr.responseJSON.detail) || '儲存失敗'); },
            complete: function () { $btn.prop('disabled', false).html('<i class="bi bi-save me-1"></i>儲存 Prompt'); }
        });
    });

    $('#btnResetPrompt').on('click', function () {
        if ($('#promptStepA').val() === origA && $('#promptStepB').val() === origB) {
            showToast('info', '目前沒有任何變更'); return;
        }
        if (!confirm('確定要還原為上次儲存的版本嗎？')) return;
        $('#promptStepA').val(origA); $('#promptStepB').val(origB);
        updatePromptMeta(); checkUnsaved();
        showToast('success', '已還原為上次儲存的版本');
    });

    loadPrompts();

    /* ══════════════════════════════════════════
       Toast
       ══════════════════════════════════════════ */
    function showToast(type, msg) {
        var id = 'toast_' + Date.now();
        $('body').append(
            '<div id="' + id + '" class="toast align-items-center text-bg-' + type +
            ' border-0 position-fixed bottom-0 end-0 m-3" role="alert" style="z-index:9999;">' +
            '<div class="d-flex"><div class="toast-body">' + msg + '</div>' +
            '<button type="button" class="btn-close btn-close-white me-2 m-auto" data-bs-dismiss="toast"></button>' +
            '</div></div>'
        );
        var toast = new bootstrap.Toast($('#' + id)[0], { delay: 3000 });
        toast.show();
        $('#' + id).on('hidden.bs.toast', function () { $(this).remove(); });
    }

});