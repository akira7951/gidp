$(document).ready(function(){
    var currentRoleId = null;

    //  角色選擇
    $('#roleSelector').on('change',function(){
        currentRoleId = parseInt($(this).val());
        loadPermissions(currentRoleId);
    });

    // 頁面載入時自動載入第一個角色
    var firstVal = $('#roleSelector').val();
    if(firstVal){
        currentRoleId = parseInt(firstVal);
        loadPermissions(currentRoleId);
    }

    // 載入角色權限 
    function loadPermissions(roleId){
        var $c = $('#permissionList');
        $c.html('<div class="text-center py-4"><span class="spinner-border spinner-border-sm me-2"></span>載入中...</div>');

        $.get('/permissions/role',{role_id: roleId},function(res){
            if(res.success) renderPermissions(res.data,roleId);
        }).fail(function(xhr){
            $c.html('<div class="alert alert-danger">載入失敗 (' + xhr.status + ')</div>');
        });
    }

    // 渲染權限
    function renderPermissions(groups,roleId){
        var html = '';
        groups.forEach(function(g){
            html += '<div class="permission-module">';
            html += '<div class="module-header">';
            html += '  <div><span class="module-name">' + g.feature_name + '</span><span class="module-key">' + g.feature_key + '</span></div>';
            html += '  <div class="form-check form-switch mb-0">';
            html += '    <input class="form-check-input perm-toggle" type="checkbox" data-role="' + roleId + '" data-key="' + g.feature_key + '" data-is-module="1"' + (g.is_enabled ? ' checked' : '') + '>';
            html += '  </div>';
            html += '</div>';

            if(g.children && g.children.length){
                g.children.forEach(function(c){
                    html += '<div class="action-row">';
                    html += '  <div><i class="bi bi-arrow-return-right text-muted me-2"></i><span class="action-name">' + c.feature_name + '</span><span class="action-key">' + c.feature_key + '</span></div>';
                    html += '  <div class="form-check form-switch mb-0">';
                    html += '    <input class="form-check-input perm-toggle" type="checkbox" data-role="' + roleId + '" data-key="' + c.feature_key + '" data-parent="' + g.feature_key + '"' + (c.is_enabled ? ' checked' : '') + (g.is_enabled ? '' : ' disabled') + '>';
                    html += '  </div>';
                    html += '</div>';
                });
            }
            html += '</div>';
        });
        $('#permissionList').html(html || '<div class="text-muted text-center py-4">無功能資料</div>');
    }

    // Toggle 權限
    $(document).on('change','.perm-toggle',function(){
        var $t = $(this);
        var roleId = $t.data('role');
        var key = $t.data('key');
        var enabled = $t.is(':checked');
        var isModule = $t.data('is-module');

        $('#savingIndicator').fadeIn(100);
        $t.prop('disabled',true);

        // 模組關閉 → 子功能全部關閉
        if(isModule){
            var $mod = $t.closest('.permission-module');
            var $children = $mod.find('.action-row .perm-toggle');
            if(!enabled){
                $children.prop('checked',false).prop('disabled',true);
                $children.each(function(){ savePerm($(this).data('role'),$(this).data('key'),false); });
            } else {
                $children.prop('disabled',false);
            }
        }

        savePerm(roleId,key,enabled,function(){
            $t.prop('disabled',false);
            $('#savingIndicator').fadeOut(200);
            var $el = isModule ? $t.closest('.module-header') : $t.closest('.action-row');
            $el.addClass('flash-success');
            setTimeout(function(){ $el.removeClass('flash-success'); },400);
        },function(){
            $t.prop('checked',!$t.is(':checked'));
            $t.prop('disabled',false);
            $('#savingIndicator').fadeOut(200);
        });
    });

    function savePerm(roleId,key,enabled,ok,fail){
        $.ajax({
            url: '/permissions',type: 'PUT',contentType: 'application/json',
            data: JSON.stringify({role_id: roleId,feature_key: key,enabled: enabled ? 1 : 0}),
            success: function(){ if(ok) ok(); },
            error: function(){ if(fail) fail(); }
        });
    }

    // 新增角色
    // Modal 開啟時載入功能清單
    $('#createRoleModal').on('show.bs.modal',function(){
        var $fc = $('#newRoleFeatures');
        $fc.html('<div class="text-center py-3"><span class="spinner-border spinner-border-sm"></span> 載入中...</div>');
        // 用 role_id=0 的資料結構取得全部功能（不關心 enabled 狀態）
        $.get('/permissions/role',{role_id: -1},function(res){
            if(!res.success) return;
            var html = '';
            res.data.forEach(function(g){
                html += '<div class="border rounded mb-2 p-3">';
                html += '<div class="form-check"><input class="form-check-input new-role-check" type="checkbox" value="' + g.feature_key + '" id="nr_' + g.feature_key + '">';
                html += '<label class="form-check-label fw-bold" for="nr_' + g.feature_key + '">' + g.feature_name + '</label></div>';
                if(g.children && g.children.length){
                    html += '<div class="ps-4 mt-2">';
                    g.children.forEach(function(c){
                        html += '<div class="form-check"><input class="form-check-input new-role-check" type="checkbox" value="' + c.feature_key + '" data-parent="' + g.feature_key + '" id="nr_' + c.feature_key + '">';
                        html += '<label class="form-check-label" for="nr_' + c.feature_key + '">' + c.feature_name + ' <span class="text-muted" style="font-size:0.7rem">(' + c.feature_key + ')</span></label></div>';
                    });
                    html += '</div>';
                }
                html += '</div>';
            });
            $fc.html(html);
        });
    });

    $('#btnCreateRole').on('click',function(){
        var name = $('#newRoleName').val().trim();
        var desc = $('#newRoleDesc').val().trim();
        if(!name){ alert('請輸入角色名稱'); return; }

        var keys = [];
        $('.new-role-check:checked').each(function(){ keys.push($(this).val()); });

        var $btn = $(this);
        $btn.prop('disabled',true).html('<span class="spinner-border spinner-border-sm me-1"></span>建立中...');

        $.ajax({
            url: '/permissions/role',type: 'POST',contentType: 'application/json',
            data: JSON.stringify({role_name: name,description: desc,feature_keys: keys}),
            success: function(res){
                if(res.success){
                    alert(res.message);
                    location.reload();
                }
            },
            error: function(xhr){
                alert('建立失敗：'+(xhr.responseJSON ? xhr.responseJSON.detail : '未知錯誤'));
            },
            complete: function(){
                $btn.prop('disabled',false).html('<i class="bi bi-check-lg me-1"></i>建立角色');
            }
        });
    });

    // 刪除角色
    $('#btnDeleteRole').on('click',function(){
        var roleId = parseInt($('#roleSelector').val());
        var roleName = $('#roleSelector option:selected').text().trim();

        if(roleId === 0){
            alert('系統管理員角色無法刪除');
            return;
        }

        if(!confirm('確定要刪除角色「'+roleName+'」？\n此操作將同時刪除該角色的所有權限設定，且無法復原。')){
            return;
        }

        $.ajax({
            url: '/permissions/role?role_id='+roleId,
            type: 'DELETE',
            success: function(res){
                if(res.success){
                    alert(res.message);
                    location.reload();
                }
            },
            error: function(xhr){
                alert('刪除失敗：'+(xhr.responseJSON ? xhr.responseJSON.detail : '未知錯誤'));
            }
        });
    });
});
