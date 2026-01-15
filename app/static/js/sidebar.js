// static/js/sidebar.js
$(document).ready(function () {
    const $sidebar = $('.sidebar');
    const $mainContent = $('.main-content');
    const $toggleBtn = $('#toggleSidebar');

    $toggleBtn.on('click', function () {
        $sidebar.toggleClass('collapsed');
        $mainContent.toggleClass('sidebar-collapsed');

        // 若要動畫平滑，確保 CSS 有 transition
        // 儲存狀態（可選）
        const isCollapsed = $sidebar.hasClass('collapsed');
        localStorage.setItem('sidebarCollapsed', isCollapsed);
    });

    // 頁面載入時恢復上次狀態
    const savedState = localStorage.getItem('sidebarCollapsed');
    if (savedState === 'true') {
        $sidebar.addClass('collapsed');
        $mainContent.addClass('sidebar-collapsed');
    }
});
