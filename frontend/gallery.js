document.addEventListener('DOMContentLoaded', function () {
    function getBackendUrl() {
        var o = window.location;
        if (o.protocol === 'http:' && o.hostname === '127.0.0.1' && o.port && o.port !== '63342') return o.origin;
        return 'http://127.0.0.1:8188';
    }

    var grid = document.getElementById('gallery-grid');
    if (!grid) return;

    var base = getBackendUrl();
    fetch(base + '/api/generated-list')
        .then(function (r) { return r.json(); })
        .then(function (data) {
            grid.innerHTML = '';
            if (!data.items || data.items.length === 0) {
                var empty = document.createElement('div');
                empty.className = 'gallery-empty';
                empty.textContent = '暂无生成记录，请先在创作中心生成头像。';
                grid.appendChild(empty);
                return;
            }

            data.items.forEach(function (item) {
                var link = document.createElement('a');
                link.href = base + item.url;
                link.target = '_blank';
                link.rel = 'noopener';
                link.className = 'gallery-item';

                var img = document.createElement('img');
                img.src = base + item.url;
                img.alt = item.name;
                link.appendChild(img);

                if (typeof item.score === 'number') {
                    var badge = document.createElement('div');
                    badge.className = 'gallery-score-badge';
                    badge.textContent = item.score + ' / 100';
                    link.appendChild(badge);
                }

                var meta = document.createElement('div');
                meta.className = 'gallery-item-meta';
                meta.innerHTML =
                    '<strong>' + (item.grade || '-') + ' 级作品</strong>' +
                    '<span>' + (item.summary || '自动评分将在生成后展示') + '</span>';
                link.appendChild(meta);

                grid.appendChild(link);
            });
        })
        .catch(function () {
            grid.innerHTML = '';
            var empty = document.createElement('div');
            empty.className = 'gallery-empty';
            empty.textContent = '加载失败，请确认后端已启动。';
            grid.appendChild(empty);
        });
});
