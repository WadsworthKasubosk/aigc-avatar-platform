document.addEventListener('DOMContentLoaded', () => {
    // 导航与多视图
    const navLinks = document.querySelectorAll('.nav-link[data-view]');
    const viewSections = document.querySelectorAll('.view-section');
    function switchView(viewId) {
        viewSections.forEach(el => {
            el.classList.toggle('active', el.id === 'view-' + viewId);
        });
        navLinks.forEach(a => {
            a.classList.toggle('active', a.dataset.view === viewId);
        });
        if (viewId === 'gallery') loadGallery();
    }
    function getBackendUrl() {
        const o = window.location;
        if (o.protocol === 'http:' && o.hostname === '127.0.0.1' && o.port && o.port !== '63342') return o.origin;
        return 'http://127.0.0.1:8188';
    }
    navLinks.forEach(a => {
        a.addEventListener('click', (e) => {
            e.preventDefault();
            const view = a.dataset.view;
            if (view) {
                window.location.hash = view === 'home' ? '#home' : view === 'create' ? '#create' : view === 'gallery' ? '#gallery' : '#docs';
                switchView(view);
            }
        });
    });
    const hashToView = { home: 'home', create: 'create', gallery: 'gallery', docs: 'docs' };
    function onHashChange() {
        const hash = (window.location.hash || '#home').slice(1);
        const view = hashToView[hash] || 'home';
        switchView(view);
    }
    window.addEventListener('hashchange', onHashChange);
    onHashChange();

    // 艺术库加载
    function loadGallery() {
        const grid = document.getElementById('gallery-grid');
        const empty = document.getElementById('gallery-empty');
        if (!grid) return;
        const base = getBackendUrl();
        fetch(base + '/api/generated-list')
            .then(r => r.json())
            .then(data => {
                grid.innerHTML = '';
                if (!data.items || data.items.length === 0) {
                    const p = document.createElement('div');
                    p.className = 'gallery-empty';
                    p.textContent = '暂无生成记录，请先在创作中心生成头像。';
                    grid.appendChild(p);
                    return;
                }
                data.items.forEach(item => {
                    const a = document.createElement('a');
                    a.href = base + item.url;
                    a.target = '_blank';
                    a.rel = 'noopener';
                    a.className = 'gallery-item';
                    const img = document.createElement('img');
                    img.src = base + item.url;
                    img.alt = item.name;
                    a.appendChild(img);
                    grid.appendChild(a);
                });
            })
            .catch(() => {
                if (empty) empty.textContent = '加载失败，请确认后端已启动。';
            });
    }

    // 元素获取
    const dropZone = document.getElementById('drop-zone');
    const fileInput = document.getElementById('file-input');
    const imagePreview = document.getElementById('image-preview');
    const uploadHint = document.getElementById('upload-hint');
    const generateBtn = document.getElementById('generate-btn');
    const promptInput = document.getElementById('prompt-input');
    const controlType = document.getElementById('control-type');
    const stylePresets = document.querySelectorAll('.style-item');

    const resultImg = document.getElementById('result-img');
    const resultEmpty = document.getElementById('result-empty');
    const resultLoading = document.getElementById('result-loading');
    const downloadBtn = document.getElementById('download-btn');
    const redoBtn = document.getElementById('redo-btn');

    let currentFile = null;
    let basePrompt = "high quality masterpiece, digital art, portrait";

    // 页面加载时强制默认「简易模式」
    if (controlType) controlType.value = 'simple';

    // --- 1. 上传逻辑升级 ---

    // 点击触发
    dropZone.addEventListener('click', () => fileInput.click());

    // 文件变更
    fileInput.addEventListener('change', (e) => handleFileSelection(e.target.files[0]));

    // 拖拽逻辑
    dropZone.addEventListener('dragover', (e) => {
        e.preventDefault();
        dropZone.style.borderColor = 'var(--primary)';
    });

    dropZone.addEventListener('dragleave', () => {
        dropZone.style.borderColor = 'rgba(148, 163, 184, 0.2)';
    });

    dropZone.addEventListener('drop', (e) => {
        e.preventDefault();
        handleFileSelection(e.dataTransfer.files[0]);
    });

    function handleFileSelection(file) {
        if (!file || !file.type.startsWith('image/')) return;
        currentFile = file;

        const reader = new FileReader();
        reader.onload = (e) => {
            imagePreview.src = e.target.result;
            imagePreview.classList.remove('hidden');
            uploadHint.classList.add('hidden');
        };
        reader.readAsDataURL(file);
    }

    // --- 2. 风格选择逻辑 ---

    stylePresets.forEach(item => {
        item.addEventListener('click', () => {
            stylePresets.forEach(p => p.classList.remove('active'));
            item.classList.add('active');
            basePrompt = item.dataset.prompt;
        });
    });

    // --- 3. 生成逻辑升级 ---

    generateBtn.addEventListener('click', async () => {
        if (!currentFile) {
            showToast('请先上传一张参考图片');
            return;
        }

        // 拼接最终 Prompt
        const finalPrompt = `${basePrompt}, ${promptInput.value.trim()}`;
        const type = controlType.value;

        // UI 切换至加载状态
        setLoadingState(true);

        const formData = new FormData();
        formData.append('file', currentFile);
        formData.append('prompt', finalPrompt);
        formData.append('control_type', type);

        try {
            // 候选后端地址：当前页同源优先，再试 8188、8189、8190（后端端口占用时会自动换端口）
            const o = window.location;
            const candidates = [];
            if (o.protocol === 'http:' && o.hostname === '127.0.0.1' && o.port && o.port !== '63342') {
                candidates.push(o.origin);
            }
            ['8188', '8189', '8190'].forEach(p => {
                const u = `http://127.0.0.1:${p}`;
                if (!candidates.includes(u)) candidates.push(u);
            });

            const FETCH_TIMEOUT_MS = 150000; // 生成约 10–15 秒，留足 150 秒避免一直转圈
            let lastError = '';
            let data = null;
            let backendUrl = candidates[0];
            for (const baseUrl of candidates) {
                try {
                    const ctrl = new AbortController();
                    const timeoutId = setTimeout(() => ctrl.abort(), FETCH_TIMEOUT_MS);
                    const response = await fetch(`${baseUrl}/generate`, {
                        method: 'POST',
                        body: formData,
                        signal: ctrl.signal
                    });
                    clearTimeout(timeoutId);
                    if (!response.ok) {
                        const ct = response.headers.get('content-type') || '';
                        lastError = `HTTP ${response.status}`;
                        if (ct.includes('application/json')) {
                            try {
                                const err = await response.json();
                                const d = err.detail;
                                lastError = (Array.isArray(d) ? d.map(x => x.msg || x).join('; ') : d) || lastError;
                            } catch (_) {}
                        } else {
                            lastError = `生成失败 ${response.status}，请确认后端已启动。可尝试在浏览器打开：${baseUrl}`;
                        }
                        continue;
                    }
                    data = await response.json();
                    backendUrl = baseUrl;
                    break;
                } catch (e) {
                    if (e.name === 'AbortError') {
                        lastError = '生成超时（约 2.5 分钟）。若 ComfyUI 已保存图片到 c:\\ComfySave\\output，请直接打开该文件夹查看；并查看后端终端是否有报错。';
                    } else {
                        lastError = e.message || '网络错误，请确认后端已启动';
                    }
                    continue;
                }
            }

            if (!data) {
                throw new Error(lastError || '生成失败，请检查后端连接。请用终端里显示的后端地址（如 http://127.0.0.1:8189）在浏览器打开本页面。');
            }

            // 优先用 base64 展示，保证任意打开方式都能看到图
            const displayUrl = data.image_base64
                ? `data:image/png;base64,${data.image_base64}`
                : `${backendUrl}${data.output_url}`;
            const downloadUrl = data.image_base64
                ? `data:image/png;base64,${data.image_base64}`
                : `${backendUrl}${data.output_url}`;
            renderResult(displayUrl, downloadUrl, data.output_url);

        } catch (error) {
            console.error(error);
            showToast(error.message);
            resetDisplay();
        } finally {
            setLoadingState(false);
        }
    });

    // --- 4. 辅助函数 ---

    function setLoadingState(isLoading) {
        generateBtn.disabled = isLoading;
        generateBtn.innerHTML = isLoading ?
            '<i class="fas fa-circle-notch fa-spin"></i> 处理中...' :
            '<i class="fas fa-magic"></i> 立即生成头像';

        if (isLoading) {
            resultLoading.classList.remove('hidden');
            resultEmpty.classList.add('hidden');
            resultImg.classList.add('hidden');
            downloadBtn.classList.add('hidden');
            redoBtn.classList.add('hidden');
        } else {
            resultLoading.classList.add('hidden');
        }
    }

    function renderResult(displayUrl, downloadUrl, outputPath) {
        resultEmpty.classList.add('hidden');
        resultImg.src = displayUrl;
        resultImg.classList.remove('hidden');
        downloadBtn.classList.remove('hidden');
        redoBtn.classList.remove('hidden');

        // 设置下载链接（base64 或静态 URL 均可下载）
        downloadBtn.onclick = () => {
            const link = document.createElement('a');
            link.href = downloadUrl;
            link.download = `AIAvatar_${Date.now()}.png`;
            link.click();
        };

        redoBtn.onclick = () => generateBtn.click();
    }

    function resetDisplay() {
        resultEmpty.classList.remove('hidden');
        resultImg.classList.add('hidden');
        downloadBtn.classList.add('hidden');
        redoBtn.classList.add('hidden');
    }

    function showToast(msg) {
        // 简单的通知实现
        alert(msg);
    }
});
