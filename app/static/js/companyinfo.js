$(function(){
    $('#countrySelect,#categorySelect,#companySelect').select2({ width: '100%' });

    const $countrySelect = $('#countrySelect');
    const $categorySelect = $('#categorySelect');
    const $companySelect  = $('#companySelect');
    
    // global 目前選中的cid
    let currentCompanyId = null;
    
    const loadedTabs = {
        product: false,
        competitor: false,
        event: false,
        futureEvent: false
    };

    // 簡介語言切換
    $(document).on('click', '.btn-lang', function(){
        const target = $(this).data('target');
        const lang = $(this).data('lang');
        const $container = $(this).closest('.card');

        $container.find('.btn-lang').removeClass('btn-secondary active').addClass('btn-outline-secondary');
        $(this).removeClass('btn-outline-secondary').addClass('btn-secondary active');

        $container.find('.desc-content').addClass('d-none');
        $container.find(`#box_${target}_${lang}`).removeClass('d-none');
    });

    // 選國家 → 取得市場
    $countrySelect.on('change',function(){
        const countryId = $(this).val();
        $categorySelect.prop('disabled',true).html(`<option value="">載入中...</option>`);
        $companySelect.prop('disabled',true).html(`<option value="">請先選擇市場分類</option>`);

        $.ajax({
            url: `/company-info/exchange_list/${countryId}`,
            dataType: 'json',
            method: 'POST',
            success: function(res){
                if(!res.success){
                    $categorySelect.html(`<option value="">載入失敗</option>`).prop('disabled',true);
                    return;
                }
                const list = res.data.exchange || [];
                $categorySelect.html(`<option value="" disabled selected>請選擇市場分類</option>`);
                $.each(list, function(_,m){
                    $categorySelect.append(`<option value="${m.code}">${m.name}</option>`);
                });
                $categorySelect.prop('disabled', false);
            },
            error: function(){
                $categorySelect.html(`<option value="">載入失敗</option>`).prop('disabled',true);
            }
        });
    });

    // 選市場 → 取得公司
    $categorySelect.on('change',function(){
        const countryId = $countrySelect.val();
        const marketId  = $(this).val();

        $companySelect.prop('disabled',true).html(`<option value="">載入中...</option>`);

        $.ajax({
            url: `/company-info/company?country_id=${countryId}&symbol=${marketId}`,
            method: 'POST',
            dataType: 'json',
            success: function(res){
                if(!res.success){
                    $companySelect.html(`<option value="">載入失敗</option>`).prop('disabled',true);
                    return;
                }
                const list = res.data || [];
                $companySelect.html(`<option value="" disabled selected>請選擇公司</option>`);
                
                const shorten = (text,max=40) => text.length > max ? text.substring(0,max) + "…" : text;
                
                $.each(list,function(_, c){
                    const name = shorten(c.company_name);
                    $companySelect.append(`<option value="${c.company_id}">${c.code} - ${name}</option>`);
                });
                $companySelect.prop('disabled',false);
            },
            error: function(){
                $companySelect.html(`<option value="">載入失敗</option>`).prop('disabled',true);
            }
        });
    });

    // 選公司 → 顯示公司明細 & 重置所有 Tab
    $companySelect.on('change',function(){
        const companyId = $(this).val();
        currentCompanyId = companyId;

        // 1. 重置載入狀態標記
        loadedTabs.product = false;
        loadedTabs.competitor = false;
        loadedTabs.event = false;
        loadedTabs.futureEvent = false;

        // 2. 徹底銷毀並清空所有 DataTables
        ['#productsTable', '#competitorsTable', '#eventsTable', '#futureEventsTable'].forEach(id => {
            if ($.fn.DataTable.isDataTable(id)) {
                $(id).DataTable().destroy();
            }
            $(id).find('tbody').empty();
        });

        const firstTabEl = document.querySelector('#basic-tab');
        const firstTab = new bootstrap.Tab(firstTabEl);
        firstTab.show();

        $.ajax({
            url: `/company-info/company/${companyId}`,
            method: 'GET',
            dataType: 'json',
            success: function(res){
                if(!res.success){
                    $('#companyDetailCard').show();
                    return;
                }
            
                const d = res.data;
                const formatText = (text) => text ? text.replace(/\n/g, '<br>') : '暫無資料';
                const formatUrl = (url)=>{
                    if(!url) return '#';
                    if(!url.match(/^https?:\/\//)){
                        return 'http://'+url
                    }
                    return url;
                }
            
                // render
                $('#d_cid').text(d.id || '');
                $('#va_cid').text(d.va_cid || '');
                $('#d_c_name').text(d.c_name || '');
                $('#d_ind').text(d.industry || '');
                $('#d_status').text(d.status || '');
                $('#d_type').text(d.type || '');
                $('#d_phone').text(d.phone || '');
                $('#d_fax').text(d.fax || '');
                $('#d_city').text(d.city || '');
                $('#d_zipcode').text(d.zip_code || '');
                $('#d_addr1').text(d.addr1 || '');
                $('#d_addr2').text(d.addr2 || '');
                $('#d_addr3').text(d.addr3 || '');
                $('#d_addr4').text(d.addr4 || '');
                $('#d_founded').text(d.founded || '');
                $('#d_webpage').text(d.webpage || '').attr('href',formatUrl(d.webpage));
                $('#box_short_zh').html(formatText(d.short_desc_zh));
                $('#box_short_en').html(formatText(d.short_desc));
                $('#box_long_zh').html(formatText(d.long_desc_zh));
                $('#box_long_en').html(formatText(d.long_desc));
            
                // 預設顯示英文
                $('.btn-lang[data-lang="en"]').click();

                $('#companyDetailCard').fadeIn();
            },
            error: function(){
                console.error('network error');
            }
        });
    });

    // Products Tab
    $('#product-tab').on('shown.bs.tab', function (e){
        if(!currentCompanyId) return;
        if(loadedTabs.product) return; 

        $('#product-loading').removeClass('d-none');
        $('#productsTable').hide(); 
        $('#product-alert').remove();
        
        $.ajax({
            url: `/company-info/company/${currentCompanyId}/products`,
            method: 'GET',
            success: function(res){
                $('#product-loading').addClass('d-none');
                const products = res.data || [];
                
                if(products.length === 0){
                    $('#product-content').append('<div id="product-alert" class="alert alert-light text-center">暫無產品資料</div>');
                    loadedTabs.product = true;
                    return;
                }

                let rows = '';
                products.forEach(p => {
                    const desp = (p.desp || '').replace(/\n/g, '<br>');
                    rows += `
                        <tr>
                            <td class="fw-bold text-secondary align-center" style="width: 30%">${p.title || '無標題'}</td>
                            <td class="text-secondary align-top" style="line-height: 1.6;">${desp}</td>
                        </tr>`;
                });
                
                $('#productsTable tbody').html(rows);
                $('#productsTable').show(); // 顯示表格

                $('#productsTable').DataTable({
                    "pageLength": 10,
                    "lengthChange": false,
                    "ordering": false,
                    "info": true,
                    "searching": false,
                    "language": { "emptyTable": "暫無產品資料", "paginate": { "next": "下一頁", "previous": "上一頁" } }
                });

                loadedTabs.product = true;
            },
            error: function(xhr, status, error){
                $('#product-loading').addClass('d-none');
                
                let errorMsg = '載入失敗';
                if(xhr.responseJSON && xhr.responseJSON.detail){
                    errorMsg = xhr.responseJSON.detail;
                }

                $('#product-alert').remove();

                if(xhr.status === 404){
                    $('#product-content').append('<div id="product-alert" class="alert alert-light text-center">暫無產品資料</div>');
                    loadedTabs.product = true;
                } else if(xhr.status === 500){
                    $('#product-content').append(`<div id="product-alert" class="alert alert-danger text-center">伺服器錯誤 (${errorMsg})</div>`);
                } else {
                    console.error("Product AJAX Error:", status, error);
                    $('#product-content').append(`<div id="product-alert" class="alert alert-warning text-center">${errorMsg}</div>`);
                }
            }
        });
    });

    // Competitors Tab
    $('#competitor-tab').on('shown.bs.tab',function(e){
        if(!currentCompanyId) return;
        if(loadedTabs.competitor) return;

        $('#competitor-loading').removeClass('d-none');
        $('#competitorsTable').hide();
        $('#competitor-alert').remove(); // 清除舊 alert

        $.ajax({
            url: `/company-info/company/${currentCompanyId}/competitors`,
            method: 'GET',
            success: function(res){
                $('#competitor-loading').addClass('d-none');
                
                const rawData = res.data || [];
                const listData = Array.isArray(rawData) ? rawData : (rawData.competitors || []);

                if(listData.length === 0){
                    $('#competitor-content').append('<div id="competitor-alert" class="alert alert-light text-center">暫無競爭者資料</div>');
                    loadedTabs.competitor = true;
                    return;
                }

                let rows = '';
                listData.forEach(c => {
                    rows += `
                        <tr>
                            <td class="fw-bold text-secondary align-center">${c.company_name}</td>
                            <td class="text-secondary align-top">${c.ind || '-'}</td>
                            <td class="text-secondary align-top">${c.country || '-'}</td>
                        </tr>`;
                });
                
                $('#competitorsTable tbody').html(rows);
                $('#competitorsTable').show();

                $('#competitorsTable').DataTable({
                    "pageLength": 10,
                    "lengthChange": false,
                    "ordering": false,
                    "info": true,
                    "searching": false,
                    "language": { "emptyTable": "暫無競爭者資料", "paginate": { "next": "下一頁", "previous": "上一頁" } }
                });

                loadedTabs.competitor = true;
            },
            error: function(xhr, status, error){
                $('#competitor-loading').addClass('d-none');

                let errorMsg = '載入失敗，請稍後再試';
                if(xhr.responseJSON && xhr.responseJSON.detail){
                    errorMsg = xhr.responseJSON.detail;
                }

                $('#competitor-alert').remove();

                if(xhr.status === 404){
                    $('#competitor-content').append('<div id="competitor-alert" class="alert alert-light text-center">暫無競爭者資料</div>');
                    loadedTabs.competitor = true; 
                } else if (xhr.status === 500){
                    $('#competitor-content').append(`<div id="competitor-alert" class="alert alert-danger text-center">伺服器錯誤 (${errorMsg})</div>`);
                } else {
                    console.error("AJAX Error:", status, error);
                    $('#competitor-content').append(`<div id="competitor-alert" class="alert alert-warning text-center">${errorMsg}</div>`);
                }
            }
        });
    });

    // Important Events (Historical)
    $('#event-tab').on('shown.bs.tab',function(e){
        if(!currentCompanyId) return;
        if(loadedTabs.event) return;

        $('#event-loading').removeClass('d-none');
        $('#eventsTable').hide();

        $.ajax({
            url: `/company-info/company/${currentCompanyId}/events?future=false`,
            method: 'GET',
            success: function(res){
                $('#event-loading').addClass('d-none');
                const events = res.data || [];
                
                let rows = '';
                events.forEach(ev => {
                    const announce_at_utc = ev.announce_at_utc ? new Date(ev.announce_at_utc).toLocaleDateString() : '-';
                    const event_at_utc = ev.event_at_utc ? new Date(ev.event_at_utc).toLocaleDateString() : '-';
                    rows += `
                        <tr>
                            <td class="fw-bold text-dark align-center">${ev.title || '無標題'}</td>
                            <td class="text-secondary align-center small" style="line-height: 1.5;">${ev.summary || ''}</td>
                            <td class="text-secondary align-center text-nowrap">${announce_at_utc}</td>
                            <td class="text-secondary align-center text-nowrap">${event_at_utc}</td>
                            <td class="text-muted align-center"><span class="badge bg-light text-dark border">${ev.type || ''}</span></td>
                        </tr>`;
                });
                
                if($.fn.DataTable.isDataTable('#eventsTable')){
                    $('#eventsTable').DataTable().destroy();
                }

                $('#eventsTable tbody').html(rows);
                $('#eventsTable').show();

                $('#eventsTable').DataTable({
                    "pageLength": 10,
                    "lengthChange": false,
                    "ordering": false,
                    "info": true,
                    "searching": false,
                    "language": { "emptyTable": "暫無重要事件", "search": "搜尋:", "paginate": { "next": "下一頁", "previous": "上一頁" } }
                });

                loadedTabs.event = true;
            },
            error: function(){
                $('#event-loading').addClass('d-none');
            }
        });
    });

    // Future Events (Upcoming)
    $('#future-event-tab').on('shown.bs.tab',function (e){
        if(!currentCompanyId) return;
        if(loadedTabs.futureEvent) return;

        $('#future-event-loading').removeClass('d-none');
        $('#futureEventsTable').hide();

        $.ajax({
            url: `/company-info/company/${currentCompanyId}/events?future=true`,
            method: 'GET',
            success: function(res){
                $('#future-event-loading').addClass('d-none');
                const events = res.data || [];
                
                let rows = '';
                events.forEach(ev => {
                    const announce_at_utc = ev.announce_at_utc ? new Date(ev.announce_at_utc).toLocaleDateString() : '-';
                    const event_at_utc = ev.event_at_utc ? new Date(ev.event_at_utc).toLocaleDateString() : '-';
                    rows += `
                        <tr>
                            <td class="fw-bold text-dark align-center">${ev.title || '無標題'}</td>
                            <td class="text-secondary align-center small" style="line-height: 1.5;">${ev.summary || ''}</td>
                            <td class="text-secondary align-center text-nowrap">${announce_at_utc}</td>
                            <td class="text-secondary align-center text-nowrap">${event_at_utc}</td>
                            <td class="text-muted align-center"><span class="badge bg-light text-dark border">${ev.type || ''}</span></td>
                        </tr>`;
                });
                
                if($.fn.DataTable.isDataTable('#futureEventsTable')){
                    $('#futureEventsTable').DataTable().destroy();
                }

                $('#futureEventsTable tbody').html(rows);
                $('#futureEventsTable').show();

                $('#futureEventsTable').DataTable({
                    "pageLength": 10,
                    "lengthChange": false,
                    "ordering": false,
                    "info": true,
                    "searching": false,
                    "language": { "emptyTable": "暫無未來事件", "search": "搜尋:", "paginate": { "next": "下一頁", "previous": "上一頁" } }
                });

                loadedTabs.futureEvent = true;
            },
            error: function(){
                $('#future-event-loading').addClass('d-none');
            }
        });
    });
});
