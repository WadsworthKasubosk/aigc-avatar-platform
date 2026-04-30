document.addEventListener('DOMContentLoaded', function () {
    function getBackendUrl() {
        var o = window.location;
        if (o.protocol === 'http:' && o.hostname === '127.0.0.1' && o.port && o.port !== '63342') return o.origin;
        return 'http://127.0.0.1:8188';
    }

    var dropZone = document.getElementById('drop-zone');
    var fileInput = document.getElementById('file-input');
    var imagePreview = document.getElementById('image-preview');
    var uploadHint = document.getElementById('upload-hint');
    var generateBtn = document.getElementById('generate-btn');
    var promptInput = document.getElementById('prompt-input');
    var controlType = document.getElementById('control-type');
    var stylePresets = document.querySelectorAll('.style-item');
    var resultImg = document.getElementById('result-img');
    var resultEmpty = document.getElementById('result-empty');
    var resultLoading = document.getElementById('result-loading');
    var downloadBtn = document.getElementById('download-btn');
    var redoBtn = document.getElementById('redo-btn');
    var scorePanel = document.getElementById('score-panel');
    var scoreValue = document.getElementById('score-value');
    var scoreGrade = document.getElementById('score-grade');
    var scoreSummary = document.getElementById('score-summary');
    var scoreMetrics = document.getElementById('score-metrics');

    var currentFile = null;
    var basePrompt = 'high quality masterpiece, digital art, portrait';

    if (controlType) controlType.value = 'simple';

    dropZone.addEventListener('click', function () { fileInput.click(); });
    fileInput.addEventListener('change', function (e) { handleFileSelection(e.target.files[0]); });
    dropZone.addEventListener('dragover', function (e) {
        e.preventDefault();
        dropZone.style.borderColor = 'var(--primary)';
    });
    dropZone.addEventListener('dragleave', function () {
        dropZone.style.borderColor = 'rgba(148, 163, 184, 0.2)';
    });
    dropZone.addEventListener('drop', function (e) {
        e.preventDefault();
        handleFileSelection(e.dataTransfer.files[0]);
    });

    function handleFileSelection(file) {
        if (!file || !file.type.startsWith('image/')) return;
        currentFile = file;
        var reader = new FileReader();
        reader.onload = function (e) {
            imagePreview.src = e.target.result;
            imagePreview.classList.remove('hidden');
            uploadHint.classList.add('hidden');
        };
        reader.readAsDataURL(file);
    }

    stylePresets.forEach(function (item) {
        item.addEventListener('click', function () {
            stylePresets.forEach(function (preset) { preset.classList.remove('active'); });
            item.classList.add('active');
            basePrompt = item.dataset.prompt;
        });
    });

    generateBtn.addEventListener('click', async function () {
        if (!currentFile) {
            showToast('请先上传一张参考图片');
            return;
        }

        var finalPrompt = basePrompt + ', ' + (promptInput.value.trim() || '');
        var type = controlType.value;
        setLoadingState(true);

        var formData = new FormData();
        formData.append('file', currentFile);
        formData.append('prompt', finalPrompt);
        formData.append('control_type', type);

        var candidates = [];
        var o = window.location;
        if (o.protocol === 'http:' && o.hostname === '127.0.0.1' && o.port && o.port !== '63342') {
            candidates.push(o.origin);
        }
        ['8188', '8189', '8190'].forEach(function (port) {
            var url = 'http://127.0.0.1:' + port;
            if (candidates.indexOf(url) === -1) candidates.push(url);
        });

        var FETCH_TIMEOUT_MS = 660000;
        var lastError = '';
        var data = null;
        var backendUrl = candidates[0];

        for (var i = 0; i < candidates.length; i++) {
            var baseUrl = candidates[i];
            try {
                var ctrl = new AbortController();
                var timeoutId = setTimeout(function () { ctrl.abort(); }, FETCH_TIMEOUT_MS);
                var response = await fetch(baseUrl + '/generate', {
                    method: 'POST',
                    body: formData,
                    signal: ctrl.signal
                });
                clearTimeout(timeoutId);

                if (!response.ok) {
                    var contentType = response.headers.get('content-type') || '';
                    lastError = 'HTTP ' + response.status;
                    if (contentType.indexOf('application/json') !== -1) {
                        try {
                            var err = await response.json();
                            var detail = err.detail;
                            lastError = (Array.isArray(detail)
                                ? detail.map(function (item) { return item.msg || item; }).join('; ')
                                : detail) || lastError;
                        } catch (_) {}
                    } else {
                        lastError = '生成失败 ' + response.status + '，请确认后端已启动。';
                    }
                    continue;
                }

                data = await response.json();
                backendUrl = baseUrl;
                break;
            } catch (e) {
                lastError = e.name === 'AbortError'
                    ? '生成超时（约 2.5 分钟），请检查 ComfyUI 是否仍在运行。'
                    : (e.message || '网络错误，请确认后端已启动');
            }
        }

        try {
            if (!data) {
                throw new Error(lastError || '生成失败，请检查后端连接。');
            }

            var displayUrl = data.image_base64
                ? 'data:image/png;base64,' + data.image_base64
                : backendUrl + data.output_url;
            var downloadUrl = data.image_base64
                ? 'data:image/png;base64,' + data.image_base64
                : backendUrl + data.output_url;

            renderResult(displayUrl, downloadUrl, data.score);
        } catch (error) {
            showToast(error.message);
            resetDisplay();
        } finally {
            setLoadingState(false);
        }
    });

    function setLoadingState(isLoading) {
        generateBtn.disabled = isLoading;
        generateBtn.innerHTML = isLoading
            ? '<i class="fas fa-circle-notch fa-spin"></i> 处理中...'
            : '<i class="fas fa-magic"></i> 立即生成头像';

        if (isLoading) {
            resultLoading.classList.remove('hidden');
            resultEmpty.classList.add('hidden');
            resultImg.classList.add('hidden');
            downloadBtn.classList.add('hidden');
            redoBtn.classList.add('hidden');
            scorePanel.classList.add('hidden');
        } else {
            resultLoading.classList.add('hidden');
        }
    }

    function renderResult(displayUrl, downloadUrl, scoreData) {
        resultEmpty.classList.add('hidden');
        resultImg.src = displayUrl;
        resultImg.classList.remove('hidden');
        downloadBtn.classList.remove('hidden');
        redoBtn.classList.remove('hidden');
        renderScore(scoreData);

        downloadBtn.onclick = function () {
            var link = document.createElement('a');
            link.href = downloadUrl;
            link.download = 'AIAvatar_' + Date.now() + '.png';
            link.click();
        };
        redoBtn.onclick = function () { generateBtn.click(); };
    }

    function renderScore(scoreData) {
        if (!scoreData) {
            scorePanel.classList.add('hidden');
            return;
        }

        scoreValue.textContent = scoreData.overall || 0;
        scoreGrade.textContent = scoreData.grade || '-';
        scoreSummary.textContent = scoreData.summary || '暂无评分分析';
        scoreMetrics.innerHTML = '';

        (scoreData.metrics || []).forEach(function (metric) {
            var item = document.createElement('div');
            item.className = 'score-metric';
            item.innerHTML =
                '<span class="score-metric-label">' + metric.label + '</span>' +
                '<strong class="score-metric-value">' + metric.score + '</strong>';
            scoreMetrics.appendChild(item);
        });

        scorePanel.classList.remove('hidden');
    }

    function resetDisplay() {
        resultEmpty.classList.remove('hidden');
        resultImg.classList.add('hidden');
        downloadBtn.classList.add('hidden');
        redoBtn.classList.add('hidden');
        scorePanel.classList.add('hidden');
        scoreMetrics.innerHTML = '';
    }

    function showToast(msg) {
        alert(msg);
    }
});
