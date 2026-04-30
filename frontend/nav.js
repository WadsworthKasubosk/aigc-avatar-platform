(function () {
    var p = document.body.getAttribute('data-page') || 'index';
    var href = p === 'index' ? 'index.html' : p + '.html';
    document.querySelectorAll('.nav-links a').forEach(function (a) {
        if (a.getAttribute('href') === href) a.classList.add('active');
    });
})();
