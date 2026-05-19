// static/js/sidebar.js
$(document).ready(function () {
    var $sidebar = $('.sidebar');
    var $mainContent = $('.main-content');
    var $toggleBtn = $('#toggleSidebar');

    $toggleBtn.on('click', function () {
        $sidebar.toggleClass('collapsed');
        $mainContent.toggleClass('sidebar-collapsed');
        $toggleBtn.toggleClass('active');

        // 收合時關閉所有已展開的子選單
        if ($sidebar.hasClass('collapsed')) {
            $sidebar.find('.collapse.show').removeClass('show');
            $sidebar.find('[aria-expanded="true"]').attr('aria-expanded', 'false');
        }

        // 儲存狀態
        var isCollapsed = $sidebar.hasClass('collapsed');
        localStorage.setItem('sidebarCollapsed', isCollapsed);
    });

    // 收合狀態下，停用 collapse toggle (由 CSS hover 接管)
    $sidebar.on('click', '.nav-item > a[data-bs-toggle="collapse"]', function (e) {
        if ($sidebar.hasClass('collapsed')) {
            e.preventDefault();
            e.stopPropagation();
        }
    });

    // 頁面載入時恢復上次狀態
    var savedState = localStorage.getItem('sidebarCollapsed');
    if (savedState === 'true') {
        $sidebar.addClass('collapsed');
        $mainContent.addClass('sidebar-collapsed');
        $toggleBtn.addClass('active');
    }
});
