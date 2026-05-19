$(document).ready(function(){
    $('#usersTable').DataTable({
        'pageLength': 10,
        'lengthMenu': [[10,30,50],[10,30,50]],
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
            'emptyTable': '目前無使用者',
            'search': '搜尋:',
            'paginate': { 'next': '下一頁','previous': '上一頁' },
            'info': '顯示第 _START_ 至 _END_ 項結果，共 _TOTAL_ 項',
            'infoEmpty': '顯示第 0 至 0 項結果，共 0 項',
            'infoFiltered': '(從 _MAX_ 項結果中過濾)',
            'loadingRecords': '載入中...',
            'processing': '處理中...'
        }
    });

    // password generator
    function generateStrongPassword(length)
    {
        const charset = "abcdefghijklmnopqrstuvwxyzABCDEFGHIJKLMNOPQRSTUVWXYZ0123456789";
        const letters = "abcdefghijklmnopqrstuvwxyzABCDEFGHIJKLMNOPQRSTUVWXYZ";
        const numbers = "0123456789";

        let reVal = '';

        reVal+=letters.charAt(Math.floor(Math.random()*letters.length));
        reVal+=numbers.charAt(Math.floor(Math.random()*numbers.length));

        for(let i=0,n=charset.length;i<length-2;i++){
            reVal+=charset.charAt(Math.floor(Math.random()*n));
        }

        return reVal.split('').sort(function(){return 0.5-Math.random()}).join('');
    }

    // 產生密碼
    $('#btnGeneratePass').on('click',function()
    {
        var newPassword = generateStrongPassword(12);
        var passInput = $('#password');
        passInput.val(newPassword);
    });

    // 建立帳號
    $('#createUserForm').on('submit',function(e)
    {
        e.preventDefault();

        var forData = {
            username: $('#username').val(),
            email: $('#email').val(),
            password: $('#password').val(),
            role_id: parseInt($('#role').val())
        };

        var $btn = $(this).find('button[type="submit"]');
        var originalBtnText = $btn.html();
        $btn.prop('disabled',true).html('<span class="spinner-border spinner-border-sm" role="status" aria-hidden="true"></span> 處理中...');

        $.ajax({
            url: '/users',
            type: 'POST',
            contentType: 'application/json',
            data: JSON.stringify(forData),
            success: function(response)
            {
                alert('帳號建立完成');
                $('#createUserForm')[0].reset();
                location.reload();
            },
            error: function(xhr,status,error)
            {
                var errorMsg = 'Exception error';
                if(xhr.responseJSON){
                    if(xhr.status == 422 && Array.isArray(xhr.responseJSON.detail)){
                        var firstError = xhr.responseJSON.detail[0];
                        errorMsg = firstError.loc[1]+': '+firstError.msg;
                    }else if(xhr.responseJSON.detail){
                        errorMsg = xhr.responseJSON.detail;
                    }
                }
                alert(errorMsg);
            },
            complete: function()
            {
                $btn.prop('disabled',false).html(originalBtnText);
            }
        });
    });

    // 刪除帳號
    $(document).on('click','.btn-delete',function(){
        const uid = $(this).data('id');
        const $row = $(this).closest('tr');

        if(!confirm('確定要刪除這位使用者嗎?')){
            return;
        }

        $.ajax({
            url: `/users/${uid}`,
            type: 'DELETE',
            success: function(res)
            {
                alert('刪除完成');
                $row.fadeOut(300,function(){
                    $(this).remove();
                });
            },
            error: function(xhr)
            {
                alert('刪除失敗: '+(xhr.responseJSON ? xhr.responseJSON.detail : '未知錯誤'));
            }
        });
    });

    // 編輯帳號 - 開啟 Modal
    $(document).on('click','.btn-edit',function(){
        var $btn = $(this);
        $('#editUserId').val($btn.attr('data-id'));
        $('#editEmail').val($btn.attr('data-email'));
        $('#editUsername').val($btn.attr('data-name'));
        $('#editRole').val($btn.attr('data-role-id'));
        $('#editStatus').val($btn.attr('data-is-active'));
        $('#editPassword').val('');

        var modal = new bootstrap.Modal(document.getElementById('editUserModal'));
        modal.show();
    });

    // 編輯帳號 - 產生密碼
    $('#btnEditGeneratePass').on('click',function(){
        $('#editPassword').val(generateStrongPassword(12));
    });

    // 編輯帳號 - 儲存
    $('#btnSaveEdit').on('click',function(){
        var uid = $('#editUserId').val();
        var formData = {
            username: $('#editUsername').val(),
            role_id: parseInt($('#editRole').val()),
            is_active: parseInt($('#editStatus').val())
        };

        var password = $('#editPassword').val().trim();
        if(password){
            formData.password = password;
        }

        if(!formData.username){
            alert('使用者名稱不可為空');
            return;
        }

        var $btn = $(this);
        var originalBtnText = $btn.html();
        $btn.prop('disabled',true).html('<span class="spinner-border spinner-border-sm" role="status" aria-hidden="true"></span> 處理中...');

        $.ajax({
            url: `/users/${uid}`,
            type: 'PUT',
            contentType: 'application/json',
            data: JSON.stringify(formData),
            success: function(response)
            {
                alert('更新完成');
                bootstrap.Modal.getInstance(document.getElementById('editUserModal')).hide();
                location.reload();
            },
            error: function(xhr)
            {
                var errorMsg = '更新失敗';
                if(xhr.responseJSON){
                    if(xhr.status == 422 && Array.isArray(xhr.responseJSON.detail)){
                        var firstError = xhr.responseJSON.detail[0];
                        errorMsg = firstError.loc[1]+': '+firstError.msg;
                    }else if(xhr.responseJSON.detail){
                        errorMsg = xhr.responseJSON.detail;
                    }
                }
                alert(errorMsg);
            },
            complete: function()
            {
                $btn.prop('disabled',false).html(originalBtnText);
            }
        });
    });
});
