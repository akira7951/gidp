$(function () {
    // ═══ DataTable 共用設定 ═══
    var dtLang = {
        search: '搜尋：',
        lengthMenu: '顯示 _MENU_ 筆',
        info: '第 _START_ 至 _END_ 筆，共 _TOTAL_ 筆',
        infoEmpty: '目前沒有資料',
        zeroRecords: '沒有符合的結果',
        paginate: { previous: '‹', next: '›' }
    };
    var dtOpts = {
        order: [[0, 'desc']],
        language: dtLang,
        pageLength: 10,
        columnDefs: [
            { targets: 0, className: 'text-center text-muted' },         // ID
            { targets: 1, className: 'text-center' },                    // 股票代號 (has inner span)
            { targets: 2, className: 'text-center text-muted' },         // 預測基準年/季
            { targets: 3, className: 'text-center text-muted' },         // 發布日期
            { targets: 4, className: 'text-center text-muted' },         // 發布券商
            { targets: 5, className: 'text-center' },                    // 投資觀點
            { targets: 6, className: 'text-center' },                    // 釋出
            { targets: 7, className: 'text-center text-muted small' },   // 建立時間
            { targets: 8, className: 'text-center', orderable: false, searchable: false }  // 操作
        ]
    };

    // 季預測 DataTable
    var dtQ = $('#forecastTableQ').DataTable($.extend({}, dtOpts, {
        initComplete: function () {
            $('[data-skeleton="quarterly"]').fadeOut(200, function () { $(this).remove(); });
            $('[data-tablewrap="quarterly"]').removeClass('d-none').hide().fadeIn(300);
        }
    }));

    // 年預測 DataTable
    var dtA = $('#forecastTableA').DataTable($.extend({}, dtOpts, {
        initComplete: function () {
            $('[data-skeleton="annual"]').fadeOut(200, function () { $(this).remove(); });
            $('[data-tablewrap="annual"]').removeClass('d-none').hide().fadeIn(300);
        }
    }));

    // 依 forecast_type 取得對應 DataTable 實例
    function getDt(type) { return type === 'annual' ? dtA : dtQ; }

    // 當前操作的 forecast_type
    var activeForecastType = 'quarterly';

    var formModal = new bootstrap.Modal('#formModal');
    var detailModal = new bootstrap.Modal('#detailModal');
    var deleteModal = new bootstrap.Modal('#deleteModal');
    var deleteTargetId = null;
    var periodCounter = 0;

    // ═══ Toast ═══
    function showToast(msg, type) {
        var $t = $('#appToast');
        $t.removeClass('text-bg-success text-bg-danger text-bg-warning').addClass('text-bg-' + (type || 'success'));
        $('#toastMsg').text(msg);
        bootstrap.Toast.getOrCreateInstance($t[0]).show();
    }

    // ═══ Base Year 下拉選項 ═══
    function populateBaseYear(type, selectedVal) {
        var $sel = $('#fmBaseYear');
        $sel.find('option:not(:first), optgroup').remove();
        var curYear = new Date().getFullYear();

        if (type === 'annual') {
            $('#fmBaseYearLabel').text('預測基準年');
            for (var y = curYear - 4; y <= curYear + 2; y++) {
                $sel.append('<option value="' + y + '">' + y + '</option>');
            }
        } else {
            $('#fmBaseYearLabel').text('預測基準季');
            for (var y = curYear - 4; y <= curYear + 1; y++) {
                var $g = $('<optgroup label="' + y + '">');
                for (var q = 1; q <= 4; q++) {
                    $g.append('<option value="' + y + 'Q' + q + '">' + y + 'Q' + q + '</option>');
                }
                $sel.append($g);
            }
        }
        if (selectedVal) {
            // 若選項不存在（更早期的資料），動態補入
            if ($sel.find('option[value="' + selectedVal + '"]').length === 0) {
                $sel.append('<option value="' + selectedVal + '">' + selectedVal + '</option>');
            }
            $sel.val(selectedVal);
        }
    }

    // ═══ Row Builder (for DataTable AJAX update) ═══
    function buildRowData(d) {
        var bankName = d.investment_bank || '-';
        var pov = d.point_of_view
            ? '<span class="badge bg-primary bg-opacity-10 text-primary border-0">' + d.point_of_view + '</span>'
            : '-';
        var publishChk = '<div class="form-check form-switch d-flex justify-content-center mb-0">' +
            '<input class="form-check-input toggle-publish" type="checkbox" data-id="' + d.id + '">' +
            '</div>';
        var actions = '<div class="btn-group btn-group-sm">' +
            '<button class="btn btn-outline-secondary border-0 btn-detail" data-id="' + d.id + '" title="檢視明細"><i class="bi bi-eye"></i></button>' +
            '<button class="btn btn-outline-secondary border-0 btn-edit" data-id="' + d.id + '" title="編輯"><i class="bi bi-pencil"></i></button>' +
            '<button class="btn btn-outline-secondary border-0 btn-delete" data-id="' + d.id + '" title="刪除"><i class="bi bi-trash"></i></button>' +
            '</div>';
        return [
            d.id,
            '<span class="fw-bold text-secondary">' + d.stock_code + '</span>',
            d.forecast_base_year || '-',
            d.date_released || '-',
            bankName,
            pov,
            publishChk,
            d.created_at || '-',
            actions
        ];
    }

    // ═══ Period Rows ═══
    function addPeriodRow(data) {
        periodCounter++;
        var idx = data ? data.period_index : periodCounter;
        var html = '<div class="period-row" data-period-idx="' + periodCounter + '">' +
            '<div class="d-flex justify-content-between align-items-center mb-2">' +
            '<span class="period-header">第 <span class="period-num">' + idx + '</span> 期</span>' +
            '<button type="button" class="btn btn-sm btn-link text-danger p-0 btn-remove-period" title="移除"><i class="bi bi-x-lg"></i></button>' +
            '</div>' +
            '<div class="row g-2">' +
            '<div class="col-md-3"><label class="form-label small">EPS</label><input type="number" step="0.0001" class="form-control form-control-sm p-eps" placeholder="0.00" value="' + (data && data.eps != null ? data.eps : '') + '"></div>' +
            '<div class="col-md-3"><label class="form-label small">營收</label><input type="number" step="0.01" class="form-control form-control-sm p-revenue" placeholder="0" value="' + (data && data.revenue != null ? data.revenue : '') + '"></div>' +
            '<div class="col-md-3"><label class="form-label small">毛利率(%)</label><input type="number" step="0.01" class="form-control form-control-sm p-gross" placeholder="0.00" value="' + (data && data.gross_margin != null ? data.gross_margin : '') + '"></div>' +
            '<div class="col-md-3"><label class="form-label small">營業利益率(%)</label><input type="number" step="0.01" class="form-control form-control-sm p-op" placeholder="0.00" value="' + (data && data.operating_margin != null ? data.operating_margin : '') + '"></div>' +
            '</div></div>';
        $('#periodsContainer').append(html);
    }

    function collectPeriods() {
        var periods = [];
        $('#periodsContainer .period-row').each(function (i) {
            var eps = $(this).find('.p-eps').val();
            var rev = $(this).find('.p-revenue').val();
            var gm = $(this).find('.p-gross').val();
            var op = $(this).find('.p-op').val();
            periods.push({
                period_index: i + 1,
                eps: eps ? parseFloat(eps) : null,
                revenue: rev ? parseFloat(rev) : null,
                gross_margin: gm ? parseFloat(gm) : null,
                operating_margin: op ? parseFloat(op) : null
            });
        });
        return periods;
    }

    function resetForm() {
        $('#editReportId').val('');
        $('#fmForecastType').val('');
        $('#fmStockCode').val('');
        $('#fmBaseYear').val('');
        $('#fmDateReleased').val('');
        $('#fmInvBank').val('').trigger('change');
        $('#fmInvBankType').val('');
        $('#fmPointOfView').val('');
        periodCounter = 0;
        $('#periodsContainer').empty();
    }

    // ═══ Open Create ═══
    $(document).on('click', '.btn-open-create', function () {
        var type = $(this).data('forecast-type') || 'quarterly';
        activeForecastType = type;
        resetForm();
        $('#fmForecastType').val(type);
        populateBaseYear(type);
        var label = type === 'annual' ? '年' : '季';
        $('#formModalTitle').html('<i class="bi bi-plus-circle me-2"></i>新增' + label + '報告');
        addPeriodRow(null);
        formModal.show();
    });

    // Add period (max 5)
    var MAX_PERIODS = 5;
    $('#btnAddPeriod').on('click', function () {
        if ($('#periodsContainer .period-row').length >= MAX_PERIODS) {
            showToast('最多只能新增 ' + MAX_PERIODS + ' 期', 'warning');
            return;
        }
        addPeriodRow(null);
    });

    // Remove period row
    $(document).on('click', '.btn-remove-period', function () {
        $(this).closest('.period-row').remove();
        $('#periodsContainer .period-row').each(function (i) {
            $(this).find('.period-num').text(i + 1);
        });
    });

    // ═══ Save (Create or Update) ═══
    $('#btnSaveReport').on('click', function () {
        var stock = $('#fmStockCode').val().trim();
        if (!stock) { showToast('請輸入股票代號', 'warning'); return; }

        var forecastType = $('#fmForecastType').val() || activeForecastType;
        var payload = {
            stock_code: stock,
            forecast_base_year: $('#fmBaseYear').val().trim() || null,
            date_released: $('#fmDateReleased').val() || null,
            investment_bank_id: parseInt($('#fmInvBank').val()) || null,
            point_of_view: $('#fmPointOfView').val().trim() || null,
            periods: collectPeriods()
        };

        var editId = $('#editReportId').val();
        var url = editId ? '/forecast/' + editId : '/forecast';
        var method = editId ? 'PUT' : 'POST';

        $.ajax({
            url: url, method: method,
            contentType: 'application/json',
            data: JSON.stringify(payload),
            success: function (res) {
                if (res.success) {
                    showToast(res.message, 'success');
                    formModal.hide();
                    var savedId = res.data?.id || editId;
                    var targetDt = getDt(forecastType);
                    $.getJSON('/forecast/' + savedId, function (detail) {
                        if (!detail.success) return;
                        var rowData = buildRowData(detail.data);
                        if (editId) {
                            var existingRow = targetDt.row($('tr[data-id="' + editId + '"]'));
                            if (existingRow.length) {
                                existingRow.data(rowData).draw(false);
                                $(existingRow.node()).attr('data-id', editId);
                            }
                        } else {
                            var newRow = targetDt.row.add(rowData).draw(false);
                            $(newRow.node()).attr('data-id', savedId);
                        }
                    });
                } else {
                    showToast(res.message, 'danger');
                }
            },
            error: function (xhr) { showToast('操作失敗: ' + (xhr.responseJSON?.message || xhr.statusText), 'danger'); }
        });
    });

    // ═══ Edit ═══
    $(document).on('click', '.btn-edit', function () {
        var id = $(this).data('id');
        resetForm();
        $('#editReportId').val(id);

        $.getJSON('/forecast/' + id, function (res) {
            if (!res.success) { showToast(res.message, 'danger'); return; }
            var d = res.data;
            var type = d.forecast_type || 'quarterly';
            activeForecastType = type;
            $('#fmForecastType').val(type);
            populateBaseYear(type, d.forecast_base_year || '');

            var label = type === 'annual' ? '年' : '季';
            $('#formModalTitle').html('<i class="bi bi-pencil me-2"></i>編輯' + label + '報告 #' + id);
            $('#fmStockCode').val(d.stock_code);
            $('#fmDateReleased').val(d.date_released || '');
            $('#fmInvBank').val(d.investment_bank_id || '').trigger('change');
            // 若 point_of_view 值不在既有選項中，動態補入
            var pov = d.point_of_view || '';
            if (pov && $('#fmPointOfView option[value="' + pov + '"]').length === 0) {
                $('#fmPointOfView').append('<option value="' + pov + '">' + pov + '</option>');
            }
            $('#fmPointOfView').val(pov);

            if (d.periods && d.periods.length) {
                d.periods.forEach(function (p) { addPeriodRow(p); });
            } else {
                addPeriodRow(null);
            }
            formModal.show();
        });
    });

    // ═══ Detail ═══
    $(document).on('click', '.btn-detail', function () {
        var id = $(this).data('id');
        $('#detailBody').html('<div class="text-center text-muted py-5"><div class="spinner-border spinner-border-sm me-2"></div>載入中...</div>');
        detailModal.show();

        $.getJSON('/forecast/' + id, function (res) {
            if (!res.success) { $('#detailBody').html('<div class="text-center text-danger py-3">' + res.message + '</div>'); return; }
            var d = res.data;
            function cell(label, value, icon) {
                var iconHtml = icon ? '<i class="bi bi-' + icon + ' me-1" style="color:#94a3b8;font-size:.8rem;"></i>' : '';
                return '<div class="detail-cell"><div class="detail-cell-label">' + iconHtml + label + '</div><div class="detail-cell-value">' + (value || '-') + '</div></div>';
            }

            function metaTag(icon, label, text) {
                if (!text) return '';
                return '<span class="detail-meta-tag"><i class="bi bi-' + icon + '"></i><span class="detail-meta-label">' + label + '</span>' + text + '</span>';
            }

            var html = '<div class="detail-header">' +
                '<div class="detail-stock-badge">' + d.stock_code + '</div>' +
                '<div class="detail-meta">' +
                metaTag('calendar3', '預測基準', d.forecast_base_year) +
                metaTag('calendar-event', '發布日期', d.date_released) +
                metaTag('clock-history', '建立時間', d.created_at) +
                '</div>' +
                '</div>';

            html += '<div class="detail-grid">' +
                cell('發布券商', d.investment_bank, 'bank') +
                cell('券商代碼', d.type_of_inv_bank, 'tag') +
                cell('投資觀點', d.point_of_view ? '<span class="badge bg-primary bg-opacity-10 text-primary">' + d.point_of_view + '</span>' : null, 'graph-up') +
                '</div>';

            if (d.periods && d.periods.length) {
                html += '<hr class="detail-divider"><h6 class="fw-bold text-secondary mb-3"><i class="bi bi-bar-chart-line me-1"></i>各期預測數據</h6>';
                html += '<div class="table-responsive"><table class="table table-sm align-middle detail-period-table" style="border-collapse:separate;border-spacing:0;">' +
                    '<thead><tr>' +
                    '<th class="text-center" style="width:12%;border-radius:8px 0 0 0;">期數</th><th class="text-center">EPS</th><th class="text-center">營收</th>' +
                    '<th class="text-center">毛利率(%)</th><th class="text-center" style="border-radius:0 8px 0 0;">營業利益率(%)</th></tr></thead><tbody>';
                d.periods.forEach(function (p) {
                    html += '<tr>' +
                        '<td class="text-center"><span class="badge bg-secondary bg-opacity-10 text-secondary">第 ' + p.period_index + ' 期</span></td>' +
                        '<td class="text-center">' + (p.eps != null ? p.eps : '-') + '</td>' +
                        '<td class="text-center">' + (p.revenue != null ? Number(p.revenue).toLocaleString() : '-') + '</td>' +
                        '<td class="text-center">' + (p.gross_margin != null ? p.gross_margin + '%' : '-') + '</td>' +
                        '<td class="text-center">' + (p.operating_margin != null ? p.operating_margin + '%' : '-') + '</td>' +
                        '</tr>';
                });
                html += '</tbody></table></div>';
            } else {
                html += '<hr class="detail-divider"><div class="text-muted text-center py-3 bg-light rounded"><i class="bi bi-inbox me-1"></i>無預測期數資料</div>';
            }
            $('#detailBody').html(html);
        });
    });

    // ═══ Delete ═══
    $(document).on('click', '.btn-delete', function () {
        deleteTargetId = $(this).data('id');
        deleteModal.show();
    });
    $('#btnConfirmDelete').on('click', function () {
        if (!deleteTargetId) return;
        $.ajax({
            url: '/forecast/' + deleteTargetId, method: 'DELETE',
            success: function (res) {
                deleteModal.hide();
                if (res.success) {
                    showToast(res.message, 'success');
                    // 從兩個 table 中尋找該列並移除
                    var $tr = $('tr[data-id="' + deleteTargetId + '"]');
                    if ($tr.length) {
                        var parentTable = $tr.closest('table').attr('id');
                        var targetDt = parentTable === 'forecastTableA' ? dtA : dtQ;
                        targetDt.row($tr).remove().draw(false);
                    }
                } else {
                    showToast(res.message, 'danger');
                }
            },
            error: function (xhr) { showToast('刪除失敗', 'danger'); }
        });
    });

    // ═══ Toggle Publish ═══
    $(document).on('change', '.toggle-publish', function () {
        var $cb = $(this);
        var id = $cb.data('id');
        $.ajax({
            url: '/forecast/' + id + '/publish',
            method: 'PATCH',
            success: function (res) {
                if (res.success) {
                    showToast(res.message, 'success');
                } else {
                    $cb.prop('checked', !$cb.prop('checked'));
                    showToast(res.message, 'danger');
                }
            },
            error: function () {
                $cb.prop('checked', !$cb.prop('checked'));
                showToast('操作失敗', 'danger');
            }
        });
    });

    // ═══ Bulk Publish ═══
    $(document).on('click', '.btn-bulk-publish', function () {
        var $btn = $(this);
        var type = $btn.data('forecast-type') || 'quarterly';
        var label = type === 'annual' ? '年預測' : '季預測';

        if (!confirm('確定要將所有未釋出的' + label + '報告一鍵釋出嗎？')) return;

        $btn.prop('disabled', true).html('<span class="spinner-border spinner-border-sm me-1"></span>處理中...');

        $.ajax({
            url: '/forecast/bulk-publish?forecast_type=' + type,
            method: 'PATCH',
            success: function (res) {
                $btn.prop('disabled', false).html('<i class="bi bi-send-check me-1"></i>一鍵釋出');
                if (res.success) {
                    showToast(res.message, 'success');
                    if (res.data && res.data.count > 0) {
                        // 將對應 table 內所有 toggle 打勾
                        var tableId = type === 'annual' ? '#forecastTableA' : '#forecastTableQ';
                        $(tableId).find('.toggle-publish').prop('checked', true);
                    }
                } else {
                    showToast(res.message, 'danger');
                }
            },
            error: function (xhr) {
                $btn.prop('disabled', false).html('<i class="bi bi-send-check me-1"></i>一鍵釋出');
                showToast('操作失敗: ' + (xhr.responseJSON?.message || xhr.statusText), 'danger');
            }
        });
    });

    // ═══ Import CSV/XLSX ═══
    var importModal = new bootstrap.Modal('#importModal', { backdrop: 'static', keyboard: false });
    var importFile = null;
    var isImporting = false;

    function lockImportModal(lock) {
        isImporting = lock;
        $('#importModalClose').prop('disabled', lock).css('pointer-events', lock ? 'none' : '');
        $('#importModalCancelBtn').prop('disabled', lock);
    }

    $(document).on('click', '.btn-open-import', function () {
        activeForecastType = $(this).data('forecast-type') || 'quarterly';
        importFile = null;
        isImporting = false;
        $('#importFileInput').val('');
        $('#importFileInfo').addClass('d-none');
        $('#importProcessing').addClass('d-none');
        $('#importResult').addClass('d-none');
        $('#importDropzone').removeClass('d-none');
        $('#btnDoImport').prop('disabled', true);
        lockImportModal(false);
        importModal.show();
    });

    // Dropzone click
    $('#importDropzone').on('click', function (e) {
        if (e.target.id === 'importFileInput') return;
        $('#importFileInput').trigger('click');
    });
    $('#importFileInput').on('click', function (e) { e.stopPropagation(); });

    // Drag & Drop
    $('#importDropzone').on('dragover', function (e) {
        e.preventDefault(); $(this).addClass('drag-over');
    }).on('dragleave drop', function (e) {
        e.preventDefault(); $(this).removeClass('drag-over');
    }).on('drop', function (e) {
        var files = e.originalEvent.dataTransfer.files;
        if (files.length) setImportFile(files[0]);
    });

    $('#importFileInput').on('change', function () {
        if (this.files.length) setImportFile(this.files[0]);
    });

    function setImportFile(f) {
        var ext = f.name.split('.').pop().toLowerCase();
        if (!['csv', 'xlsx', 'xls'].includes(ext)) {
            showToast('僅支援 .csv / .xlsx / .xls 格式', 'warning');
            return;
        }
        if (f.size > 10 * 1024 * 1024) {
            showToast('檔案大小超過 10MB 限制', 'warning');
            return;
        }
        importFile = f;
        $('#importFileName').text(f.name);
        $('#importFileSize').text((f.size / 1024).toFixed(1) + ' KB');
        $('#importFileInfo').removeClass('d-none');
        $('#importDropzone').addClass('d-none');
        $('#importResult').addClass('d-none');
        $('#btnDoImport').prop('disabled', false);
    }

    $('#btnClearFile').on('click', function () {
        importFile = null;
        $('#importFileInput').val('');
        $('#importFileInfo').addClass('d-none');
        $('#importDropzone').removeClass('d-none');
        $('#btnDoImport').prop('disabled', true);
    });

    // Do Import (streaming NDJSON)
    $('#btnDoImport').on('click', function () {
        if (!importFile) return;
        var $btn = $(this);
        $btn.prop('disabled', true).html('<span class="spinner-border spinner-border-sm me-1"></span>匯入中...');
        $('#importProcessing').removeClass('d-none');
        $('#importProcessingText').text('資料匯入處理中...');
        $('#importProcessingDetail').text('');
        $('#importStreamBar').css('width', '0%');
        $('#importFileInfo').addClass('d-none');
        $('#importResult').addClass('d-none');
        lockImportModal(true);

        var fd = new FormData();
        fd.append('file', importFile);
        fd.append('forecast_type', activeForecastType);

        fetch('/forecast/import', { method: 'POST', body: fd })
            .then(function (resp) {
                var reader = resp.body.getReader();
                var decoder = new TextDecoder();
                var buf = '';

                function pump() {
                    return reader.read().then(function (result) {
                        if (result.done) return;
                        buf += decoder.decode(result.value, { stream: true });
                        var lines = buf.split('\n');
                        buf = lines.pop();
                        lines.forEach(function (line) {
                            if (!line.trim()) return;
                            try { var evt = JSON.parse(line); } catch (e) { return; }
                            if (evt.type === 'start') {
                                $('#importProcessingText').text('已處理 0 / ' + evt.total);
                            } else if (evt.type === 'progress') {
                                var pct = Math.round(evt.imported / evt.total * 100);
                                $('#importProcessingText').text('已處理 ' + evt.imported + ' / ' + evt.total + ' (' + pct + '%)');
                                $('#importStreamBar').css('width', pct + '%');
                                $('#importProcessingDetail').text('已略過 ' + evt.skipped + ' 筆');
                            } else if (evt.type === 'done') {
                                showDoneResult(evt);
                            }
                        });
                        return pump();
                    });
                }
                return pump();
            })
            .catch(function () {
                $('#importProcessing').addClass('d-none');
                lockImportModal(false);
                $btn.prop('disabled', false).html('<i class="bi bi-cloud-arrow-up me-1"></i>開始匯入');
                $('#importResult').html('<div class="alert alert-danger py-2 px-3" style="font-size:.85rem;"><i class="bi bi-x-circle me-1"></i>匯入失敗（連線中斷）</div>').removeClass('d-none');
            });

        function showDoneResult(res) {
            $('#importProcessing').addClass('d-none');
            lockImportModal(false);
            $btn.prop('disabled', true).html('<i class="bi bi-cloud-arrow-up me-1"></i>開始匯入');
            var d = res.data || {};
            var html = '<div class="alert ' + (res.success ? 'alert-success' : 'alert-danger') + ' py-2 px-3 mb-2" style="font-size:.85rem;">';
            html += '<i class="bi bi-' + (res.success ? 'check-circle' : 'x-circle') + ' me-1"></i>' + res.message + '</div>';
            if (d.total !== undefined) {
                html += '<div class="d-flex gap-3 mb-2">';
                html += '<span class="badge bg-secondary bg-opacity-10 text-secondary px-3 py-2">總筆數 ' + d.total + '</span>';
                html += '<span class="badge bg-success bg-opacity-10 text-success px-3 py-2">成功 ' + d.imported + '</span>';
                if (d.skipped > 0) html += '<span class="badge bg-warning bg-opacity-10 text-warning px-3 py-2">略過 ' + d.skipped + '</span>';
                if (d.error_count > 0) html += '<span class="badge bg-danger bg-opacity-10 text-danger px-3 py-2">錯誤 ' + d.error_count + '</span>';
                html += '</div>';
            }
            if (d.errors && d.errors.length) {
                html += '<div class="small text-muted mb-1">錯誤明細（前 50 筆）：</div>';
                html += '<div style="max-height:150px;overflow-y:auto;"><table class="table table-sm table-bordered mb-0" style="font-size:.8rem;"><thead><tr><th>行號</th><th>原因</th></tr></thead><tbody>';
                d.errors.forEach(function (err) {
                    html += '<tr><td class="text-center">' + err.line + '</td><td>' + err.reason + '</td></tr>';
                });
                html += '</tbody></table></div>';
            }
            $('#importResult').html(html).removeClass('d-none');
            if (res.success && d.imported > 0) {
                setTimeout(function () { location.reload(); }, 2000);
            }
        }
    });

    // ═══════════════════════════════════════════════
    //  InvestmentBank CRUD
    // ═══════════════════════════════════════════════

    // DataTable for bank list
    var dtBank = $('#bankTable').DataTable({
        order: [[0, 'desc']],
        language: dtLang,
        pageLength: 10,
        columnDefs: [
            { targets: 0, className: 'text-center text-muted' },          // ID
            { targets: 1, className: 'text-center' },                     // 代碼
            { targets: 2, className: 'text-center fw-bold' },             // 簡稱
            { targets: 3, className: 'text-center text-muted' },          // 全名
            { targets: 4, className: 'text-center' },                     // 類型
            { targets: 5, className: 'text-center text-muted' },          // 完整代碼
            { targets: 6, className: 'text-center' },                     // 啟用
            { targets: 7, className: 'text-center', orderable: false, searchable: false }  // 操作
        ]
    });


    var bankFormModal = new bootstrap.Modal('#bankFormModal');

    function resetBankForm() {
        $('#bfId').val('');
        $('#bfCode').val('').prop('readonly', false);
        $('#bfName').val('');
        $('#bfFullName').val('');
        $('#bfCategory').val('');
        $('#bfActive').val('1');
    }

    // Add bank
    $('#btnAddBank').on('click', function () {
        resetBankForm();
        $('#bankFormTitle').html('<i class="bi bi-building me-2"></i>新增券商');
        bankFormModal.show();
    });

    // Edit bank
    $(document).on('click', '.btn-edit-bank', function () {
        resetBankForm();
        var d = $(this).data('bank');
        $('#bfId').val(d.id);
        $('#bfCode').val(d.code);
        $('#bfName').val(d.name);
        $('#bfFullName').val(d.full_name || '');
        $('#bfCategory').val(d.category);
        $('#bfActive').val(String(d.is_active));
        $('#bankFormTitle').html('<i class="bi bi-pencil me-2"></i>編輯券商 #' + d.id);
        bankFormModal.show();
    });

    function buildBankRow(d) {
        var catClass = d.category === '外資' ? 'bg-primary text-primary' : 'bg-secondary text-secondary';
        var activeIcon = d.is_active ? '<i class="bi bi-check-circle-fill text-success"></i>' : '<i class="bi bi-x-circle text-muted"></i>';
        var bankJson = JSON.stringify({id:d.id,code:d.code,name:d.name,full_name:d.full_name||'',category:d.category,is_active:d.is_active}).replace(/"/g,'&quot;');
        return [
            d.id,
            '<code>' + d.code + '</code>',
            '<span class="fw-bold">' + d.name + '</span>',
            '<span class="text-muted">' + (d.full_name || '-') + '</span>',
            '<span class="badge ' + catClass + ' bg-opacity-10">' + d.category + '</span>',
            '<code>' + d.type_code + '</code>',
            activeIcon,
            '<div class="btn-group btn-group-sm">' +
                '<button class="btn btn-outline-secondary border-0 btn-edit-bank" data-bank=\'' + bankJson + '\' title="編輯"><i class="bi bi-pencil"></i></button>' +
                '<button class="btn btn-outline-secondary border-0 btn-delete-bank" data-id="' + d.id + '" data-name="' + d.name + '" title="刪除"><i class="bi bi-trash"></i></button>' +
            '</div>'
        ];
    }

    // Helper: sync forecast form bank dropdown
    function syncBankDropdown(action, d) {
        var $sel = $('#fmInvBank');
        if (action === 'add' && d.is_active) {
            // 找到對應 optgroup 並插入
            var groupLabel = d.category === '外資' ? '外資券商' : '本土券商';
            var $group = $sel.find('optgroup[label="' + groupLabel + '"]');
            if ($group.length) {
                $group.append('<option value="' + d.id + '" data-type-code="' + d.type_code + '">' + d.name + '（' + (d.full_name || d.code) + '）</option>');
            }
        } else if (action === 'update') {
            var $opt = $sel.find('option[value="' + d.id + '"]');
            if (d.is_active) {
                if ($opt.length) {
                    $opt.text(d.name + '（' + (d.full_name || d.code) + '）').attr('data-type-code', d.type_code);
                } else {
                    syncBankDropdown('add', d);
                }
            } else {
                $opt.remove();
            }
        } else if (action === 'delete') {
            $sel.find('option[value="' + d.id + '"]').remove();
        }
    }

    // Save bank (create or update)
    $('#btnSaveBank').on('click', function () {
        var code = $('#bfCode').val().trim();
        var name = $('#bfName').val().trim();
        var category = $('#bfCategory').val();
        if (!code || !name || !category) {
            showToast('代碼、簡稱、類型為必填', 'warning');
            return;
        }
        var payload = {
            code: code,
            name: name,
            full_name: $('#bfFullName').val().trim() || null,
            category: category,
            is_active: parseInt($('#bfActive').val())
        };
        var editId = $('#bfId').val();
        var url = editId ? '/forecast/banks/' + editId : '/forecast/banks';
        var method = editId ? 'PUT' : 'POST';

        $.ajax({
            url: url, method: method,
            contentType: 'application/json',
            data: JSON.stringify(payload),
            success: function (res) {
                if (res.success) {
                    showToast(res.message, 'success');
                    bankFormModal.hide();
                    var d = res.data;
                    if (editId) {
                        // 更新既有行
                        var $row = $('#bankTable').find('tr[data-bank-id="' + editId + '"]');
                        if ($row.length) {
                            dtBank.row($row).data(buildBankRow(d)).draw(false);
                            $row.attr('data-bank-id', d.id);
                        }
                        syncBankDropdown('update', d);
                    } else {
                        // 新增行
                        var newRow = dtBank.row.add(buildBankRow(d)).draw(false);
                        $(newRow.node()).attr('data-bank-id', d.id);
                        syncBankDropdown('add', d);
                    }
                } else {
                    showToast(res.message, 'danger');
                }
            },
            error: function (xhr) {
                showToast('操作失敗: ' + (xhr.responseJSON?.message || xhr.statusText), 'danger');
            }
        });
    });

    // Delete bank
    $(document).on('click', '.btn-delete-bank', function () {
        var id = $(this).data('id');
        var name = $(this).data('name');
        if (!confirm('確定要刪除券商「' + name + '」嗎？\n（若有關聯報告則無法刪除）')) return;

        var $btn = $(this);
        $.ajax({
            url: '/forecast/banks/' + id,
            method: 'DELETE',
            success: function (res) {
                if (res.success) {
                    showToast(res.message, 'success');
                    var $row = $btn.closest('tr');
                    dtBank.row($row).remove().draw(false);
                    syncBankDropdown('delete', { id: id });
                } else {
                    showToast(res.message, 'danger');
                }
            },
            error: function (xhr) {
                showToast('刪除失敗: ' + (xhr.responseJSON?.message || xhr.statusText), 'danger');
            }
        });
    });
});
