let pollTimer = null;
        let lastLogText = '';
        let appSettings = null;
        let latestManifestSummary = {exists: false, failed_pages: [], failed_count: 0};
        let lastManifestQueryKey = '';
        let saveHomeSettingsTimer = null;
        const i18n = {
            en: {
                '首页': 'Home',
                '设置': 'Settings',
                '日志': 'Logs',
                '帮助': 'Help',
                '下载链接': 'Download Link',
                '下载设置': 'Download Settings',
                '页码范围': 'Page Range',
                '保存格式': 'Format',
                '下载质量': 'Quality',
                '下载间隔 (秒)': 'Interval (s)',
                '重试设置': 'Retry',
                '保存目录': 'Save Folder',
                '下载记录': 'Download Records',
                '已下载': 'Downloaded',
                '失败': 'Failed',
                '已跳过': 'Skipped',
                '暂无失败页': 'No failed pages',
                '缺少 Book ID': 'Missing Book ID',
                '未找到下载记录': 'No download record',
                '启用代理': 'Use Proxy',
                '合成 PDF': 'Merge PDF',
                '开始下载': 'Start',
                '重试失败页': 'Retry Failed',
                '暂停': 'Pause',
                '继续': 'Resume',
                '重置': 'Reset',
                '当前任务状态': 'Current Task',
                '等待输入 HathiTrust 链接或 Book ID': 'Waiting for HathiTrust link or Book ID',
                '总体进度': 'Progress',
                '实时输出': 'Live Output',
                '清空': 'Clear',
                '清空全部': 'Clear All',
                '程序就绪，等待任务。': 'Ready for a task.',
                '通用设置': 'General',
                '界面主题': 'Theme',
                '浅色模式': 'Light',
                '深色模式': 'Dark',
                '跟随系统': 'System',
                '界面语言': 'Language',
                '下载': 'Download',
                '默认下载目录': 'Default Download Folder',
                '下载完成后自动打开': 'Open folder after download',
                '文件保存完成后立即弹出文件夹': 'Open the output folder when files are saved',
                '网络与代理': 'Network & Proxy',
                '代理类型': 'Proxy Type',
                '代理地址 : 端口': 'Proxy Host : Port',
                '产品帮助': 'Help',
                '常见问题': 'FAQ',
                '快速上手': 'Quick Start',
                '开源软件': 'Open Source',
                '更新于 2026-07-04': 'Updated 2026-07-04',
                '请输入 HathiTrust 书籍 URL...': 'Enter HathiTrust book URL...',
                '解析': 'Parse',
                '就绪': 'Ready',
                '下载中': 'Downloading',
                '已暂停': 'Paused',
                '正在停止': 'Stopping',
                '已停止': 'Stopped',
                '出错了': 'Error',
                '测试代理': 'Testing Proxy',
                '启动浏览器': 'Starting Browser',
                '生成 PDF': 'Generating PDF',
                '下载完成': 'Completed',
                '系统日志': 'System Logs',
                '偏好设置': 'Preferences',
                '仪表盘': 'Dashboard'
            },
            'zh-CN': {}
        };

        function translateText(text) {
            const language = appSettings?.language || document.getElementById('setting-language')?.value || 'zh-CN';
            if (language === 'zh-CN') return text;
            return i18n.en[text] || text;
        }

        function applyLanguage() {
            const language = appSettings?.language || document.getElementById('setting-language')?.value || 'zh-CN';
            const zhByEn = Object.fromEntries(Object.entries(i18n.en).map(([zh, en]) => [en, zh]));
            const walker = document.createTreeWalker(document.body, NodeFilter.SHOW_TEXT, {
                acceptNode(node) {
                    if (!node.nodeValue.trim()) return NodeFilter.FILTER_REJECT;
                    if (node.parentElement && ['SCRIPT', 'STYLE'].includes(node.parentElement.tagName)) return NodeFilter.FILTER_REJECT;
                    return NodeFilter.FILTER_ACCEPT;
                }
            });
            const nodes = [];
            while (walker.nextNode()) nodes.push(walker.currentNode);
            nodes.forEach(node => {
                const raw = node.nodeValue;
                const trimmed = raw.trim();
                const zhKey = zhByEn[trimmed] || trimmed;
                const next = language === 'zh-CN' ? zhKey : (i18n.en[zhKey] || zhKey);
                if (next !== trimmed) node.nodeValue = raw.replace(trimmed, next);
            });
            const urlInput = document.getElementById('input-url');
            if (urlInput) urlInput.placeholder = language === 'zh-CN' ? '请输入 HathiTrust 书籍 URL...' : i18n.en['请输入 HathiTrust 书籍 URL...'];
            document.querySelectorAll('#url-context-menu [data-zh]').forEach(item => {
                item.textContent = language === 'zh-CN' ? item.dataset.zh : item.dataset.en;
            });
            renderManifestSummary(latestManifestSummary);
        }

        function switchView(viewName) {
            document.querySelectorAll('.view-panel').forEach(p => p.classList.remove('active'));
            const target = document.getElementById('view-' + viewName);
            if (target) target.classList.add('active');

            document.querySelectorAll('.nav-item').forEach(item => {
                item.classList.remove('bg-surface-container-highest', 'text-primary', 'font-semibold');
                item.classList.add('text-on-surface-variant', 'font-medium');
            });
            const sideNav = document.getElementById('nav-' + viewName);
            if (sideNav) {
                sideNav.classList.add('bg-surface-container-highest', 'text-primary', 'font-semibold');
                sideNav.classList.remove('text-on-surface-variant', 'font-medium');
            }

            const title = document.getElementById('view-title');
            if (title) {
                const titles = {home: '仪表盘', logs: '系统日志', settings: '偏好设置', help: '产品帮助'};
                title.textContent = translateText(titles[viewName] || '仪表盘');
            }
        }

        async function api(path, body = null) {
            const headers = {'X-App-Token': window.__APP_TOKEN__ || ''};
            const options = body === null ? {headers} : {
                method: 'POST',
                headers: {...headers, 'Content-Type': 'application/json'},
                body: JSON.stringify(body)
            };
            const response = await fetch(path, options);
            const data = await response.json();
            if (!data.ok) {
                const error = new Error(data.error || '请求失败');
                error.code = data.code || 'UNKNOWN_ERROR';
                throw error;
            }
            return data;
        }

        function setupUrlContextMenu() {
            const input = document.getElementById('input-url');
            const menu = document.getElementById('url-context-menu');
            if (!input || !menu) return;

            const hideMenu = () => { menu.hidden = true; };
            const selectedText = () => input.value.slice(input.selectionStart || 0, input.selectionEnd || 0);
            const replaceSelection = text => {
                const start = input.selectionStart ?? input.value.length;
                const end = input.selectionEnd ?? input.value.length;
                input.setRangeText(text, start, end, 'end');
                input.dispatchEvent(new Event('input', {bubbles: true}));
                input.focus();
            };

            input.addEventListener('contextmenu', event => {
                event.preventDefault();
                const hasSelection = selectedText().length > 0;
                menu.querySelector('[data-command="cut"]').disabled = !hasSelection;
                menu.querySelector('[data-command="copy"]').disabled = !hasSelection;
                menu.hidden = false;
                const maxLeft = Math.max(8, window.innerWidth - menu.offsetWidth - 8);
                const maxTop = Math.max(8, window.innerHeight - menu.offsetHeight - 8);
                menu.style.left = `${Math.min(event.clientX, maxLeft)}px`;
                menu.style.top = `${Math.min(event.clientY, maxTop)}px`;
            });

            menu.addEventListener('mousedown', event => event.preventDefault());
            menu.addEventListener('click', async event => {
                const button = event.target.closest('button[data-command]');
                if (!button || button.disabled) return;
                const command = button.dataset.command;
                try {
                    if (command === 'copy' || command === 'cut') {
                        const text = selectedText();
                        await api('/api/clipboard', {text});
                        if (command === 'cut') replaceSelection('');
                    } else if (command === 'paste') {
                        const result = await api('/api/clipboard');
                        replaceSelection(result.text || '');
                    } else if (command === 'select-all') {
                        input.focus();
                        input.select();
                    }
                } catch (error) {
                    alert(error.message || String(error));
                } finally {
                    hideMenu();
                }
            });

            document.addEventListener('mousedown', event => {
                if (!menu.contains(event.target)) hideMenu();
            });
            document.addEventListener('keydown', event => {
                if (event.key === 'Escape') hideMenu();
            });
            window.addEventListener('blur', hideMenu);
            window.addEventListener('resize', hideMenu);
            document.addEventListener('scroll', hideMenu, true);
        }

        function splitProxy(proxy) {
            const value = String(proxy || '127.0.0.1:7897');
            const idx = value.lastIndexOf(':');
            if (idx <= 0) return {host: value, port: ''};
            return {host: value.slice(0, idx), port: value.slice(idx + 1)};
        }

        function joinProxy() {
            const host = document.getElementById('setting-proxy-host').value.trim() || '127.0.0.1';
            const port = document.getElementById('setting-proxy-port').value.trim() || '7897';
            return `${host}:${port}`;
        }

        function applyTheme(theme = 'light') {
            const selected = ['light', 'dark', 'system'].includes(theme) ? theme : 'light';
            const prefersDark = window.matchMedia && window.matchMedia('(prefers-color-scheme: dark)').matches;
            const useDark = selected === 'dark' || (selected === 'system' && prefersDark);
            document.documentElement.classList.toggle('theme-dark', useDark);
            document.documentElement.classList.toggle('theme-light', !useDark);
            document.documentElement.dataset.theme = selected;
        }

        async function loadSettings() {
            const data = await api('/api/bootstrap');
            appSettings = data.settings;
            document.getElementById('setting-language').value = appSettings.language || 'zh-CN';
            document.getElementById('setting-theme').value = appSettings.theme || 'light';
            document.getElementById('setting-default-path').value = appSettings.default_save_dir || 'C:\\Downloads\\HathiTrust';
            document.getElementById('input-path').value = appSettings.default_save_dir || document.getElementById('input-path').value;
            document.getElementById('input-range').value = appSettings.page_range || '1-500';
            document.getElementById('input-format').value = appSettings.save_format || 'pdf';
            document.getElementById('input-quality').value = appSettings.quality || '300';
            document.getElementById('input-interval').value = String(appSettings.interval ?? 3);
            document.getElementById('input-retry-count').value = String(appSettings.retry_count ?? 3);
            document.getElementById('input-retry-interval').value = String(appSettings.retry_interval ?? 5);
            document.getElementById('input-merge-pdf').checked = !!appSettings.merge_pdf && (appSettings.save_format || 'pdf') === 'pdf';
            document.getElementById('setting-auto-open').checked = !!appSettings.auto_open_folder;
            document.getElementById('setting-proxy-enabled').checked = !!appSettings.proxy_enabled;
            document.getElementById('input-proxy-enabled').checked = !!appSettings.proxy_enabled;
            document.getElementById('setting-proxy-type').value = appSettings.proxy_type || 'HTTP';
            const proxy = splitProxy(appSettings.proxy);
            document.getElementById('setting-proxy-host').value = proxy.host;
            document.getElementById('setting-proxy-port').value = proxy.port;
            document.getElementById('input-proxy').value = appSettings.proxy || '127.0.0.1:7897';
            syncProxyControls();
            syncMergePdfControl();
            applyTheme(appSettings.theme);
            applyLanguage();
        }

        async function saveSettings(partial = {}) {
            const payload = {
                language: document.getElementById('setting-language').value,
                theme: document.getElementById('setting-theme').value,
                default_save_dir: document.getElementById('setting-default-path').value.trim(),
                auto_open_folder: document.getElementById('setting-auto-open').checked,
                proxy_enabled: document.getElementById('setting-proxy-enabled').checked,
                proxy_type: document.getElementById('setting-proxy-type').value,
                proxy: joinProxy(),
                page_range: document.getElementById('input-range').value.trim(),
                save_format: document.getElementById('input-format').value,
                quality: document.getElementById('input-quality').value,
                interval: Number(document.getElementById('input-interval').value || 3),
                retry_count: Number(document.getElementById('input-retry-count').value || 3),
                retry_interval: Number(document.getElementById('input-retry-interval').value || 5),
                merge_pdf: document.getElementById('input-merge-pdf').checked,
                ...partial
            };
            const data = await api('/api/settings', payload);
            appSettings = data.settings;
            document.getElementById('setting-language').value = appSettings.language || 'zh-CN';
            document.getElementById('setting-theme').value = appSettings.theme || 'light';
            document.getElementById('input-proxy-enabled').checked = !!appSettings.proxy_enabled;
            document.getElementById('setting-proxy-enabled').checked = !!appSettings.proxy_enabled;
            document.getElementById('input-proxy').value = appSettings.proxy;
            document.getElementById('input-path').value = appSettings.default_save_dir || document.getElementById('input-path').value;
            document.getElementById('input-merge-pdf').checked = !!appSettings.merge_pdf && (appSettings.save_format || 'pdf') === 'pdf';
            syncProxyControls();
            syncMergePdfControl();
            applyTheme(appSettings.theme);
            applyLanguage();
            return appSettings;
        }

        function scheduleHomeSettingsSave() {
            if (saveHomeSettingsTimer) clearTimeout(saveHomeSettingsTimer);
            saveHomeSettingsTimer = setTimeout(() => {
                saveSettings().catch(error => addLog(error.message, 'error'));
            }, 350);
        }

        function formPayload() {
            return {
                url: document.getElementById('input-url').value.trim(),
                range: document.getElementById('input-range').value.trim(),
                format: document.getElementById('input-format').value,
                quality: document.getElementById('input-quality').value,
                interval: Number(document.getElementById('input-interval').value || 3),
                retry_count: Number(document.getElementById('input-retry-count').value || 3),
                retry_interval: Number(document.getElementById('input-retry-interval').value || 5),
                save_dir: document.getElementById('input-path').value.trim(),
                proxy_enabled: document.getElementById('input-proxy-enabled').checked,
                proxy: document.getElementById('input-proxy').value.trim(),
                proxy_type: document.getElementById('setting-proxy-type')?.value || 'HTTP',
                merge_pdf: document.getElementById('input-merge-pdf').checked,
                auto_open_folder: document.getElementById('setting-auto-open')?.checked || false
            };
        }

        async function parseBook() {
            try {
                const input = document.getElementById('input-url').value.trim();
                if (!input) throw new Error('请先输入 HathiTrust 链接或 Book ID');
                const data = await api('/api/parse', {input});
                renderState(data.state);
                await refreshManifestSummary(data.book_id);
                addLog(`已解析：${data.book_id}`, 'process');
            } catch (error) {
                addLog(error.message, 'error');
                alert(error.message);
            }
        }

        async function startDownload(retryFailedOnly = false) {
            try {
                const payload = formPayload();
                if (!payload.url) throw new Error('请先输入 HathiTrust 链接或 Book ID');
                if (retryFailedOnly) {
                    const summary = await refreshManifestSummary();
                    if (!summary.exists) throw new Error(summary.message || '未找到下载记录，无法重试失败页');
                    if (!summary.failed_count) throw new Error('下载记录中没有失败页，无需重试');
                    const preview = summary.failed_pages.slice(0, 20).join(', ');
                    const suffix = summary.failed_count > 20 ? ` 等 ${summary.failed_count} 页` : '';
                    if (!confirm(`将重试 ${summary.failed_count} 个失败页：${preview}${suffix}\n是否继续？`)) return;
                }
                payload.retry_failed_only = !!retryFailedOnly;
                await api('/api/start', payload);
                switchView('home');
                startPolling();
            } catch (error) {
                addLog(error.message, 'error');
                alert(error.message);
            }
        }

        async function pauseDownload() {
            try {
                const data = await api('/api/pause', {});
                renderState(data.state);
            } catch (error) {
                addLog(error.message, 'error');
            }
        }

        async function handleReset() {
            try {
                const current = await api('/api/state');
                if (current.state?.is_downloading) {
                    await api('/api/stop', {});
                } else {
                    document.getElementById('input-url').value = '';
                    document.getElementById('input-range').value = appSettings?.page_range || '1-500';
                    await api('/api/clear-state', {});
                }
                await refreshState();
                switchView('home');
                document.getElementById('input-url').focus();
            } catch (error) {
                addLog(error.message, 'error');
            }
        }

        async function clearLogs() {
            try {
                const data = await api('/api/clear-logs', {});
                renderState(data.state);
            } catch (error) {
                addLog(error.message, 'error');
            }
        }

        async function exportLogs() {
            try {
                const data = await api('/api/export-logs', {});
                if (data.path) {
                    alert(`日志已导出到：\n${data.path}`);
                }
            } catch (error) {
                addLog(error.message, 'error');
                alert(error.message);
            }
        }

        async function chooseFolder(scope) {
            try {
                const initial = scope === 'settings'
                    ? document.getElementById('setting-default-path').value
                    : document.getElementById('input-path').value;
                const data = await api('/api/select-folder', {initial_dir: initial});
                if (!data.path) return;
                if (scope === 'settings') {
                    document.getElementById('setting-default-path').value = data.path;
                    document.getElementById('input-path').value = data.path;
                    await saveSettings({default_save_dir: data.path});
                } else {
                    document.getElementById('input-path').value = data.path;
                }
                await refreshManifestSummary();
            } catch (error) {
                addLog(error.message, 'error');
                alert(error.message);
            }
        }

        function currentBookId() {
            const statusText = document.getElementById('status-url').textContent || '';
            const input = document.getElementById('input-url').value.trim();
            return input || statusText;
        }

        function renderManifestSummary(summary) {
            latestManifestSummary = summary || {exists: false, failed_pages: [], failed_count: 0};
            const target = document.getElementById('failed-pages-summary');
            const retryBtn = document.getElementById('retry-failed-btn');
            if (!target) return;
            if (!latestManifestSummary.exists) {
                target.textContent = translateText(latestManifestSummary.message || '暂无失败页');
                if (retryBtn) retryBtn.disabled = true;
                return;
            }
            if (!latestManifestSummary.failed_count) {
                target.textContent = translateText('暂无失败页');
                if (retryBtn) retryBtn.disabled = true;
                return;
            }
            const shown = latestManifestSummary.failed_pages.slice(0, 20).join(', ');
            const suffix = latestManifestSummary.failed_count > 20 ? ` 等 ${latestManifestSummary.failed_count} 页` : '';
            target.textContent = (appSettings?.language === 'en') ? `Failed pages: ${shown}${suffix}` : `失败页：${shown}${suffix}`;
            if (retryBtn) retryBtn.disabled = false;
        }

        async function refreshManifestSummary(bookId = '') {
            try {
                const payload = {
                    book_id: bookId || document.getElementById('input-url').value.trim(),
                    save_dir: document.getElementById('input-path').value.trim()
                };
                const data = await api('/api/manifest-summary', payload);
                renderManifestSummary(data.summary);
                return data.summary;
            } catch (error) {
                const message = /failed to fetch|networkerror/i.test(error.message || '') ? '暂无失败页' : error.message;
                renderManifestSummary({exists: false, failed_pages: [], failed_count: 0, message});
                return latestManifestSummary;
            }
        }

        function addLog(message, type = 'info') {
            const state = {
                logs: [message],
                status: type === 'error' ? '出错了' : document.getElementById('status-badge').textContent,
                progress: Number(document.getElementById('progress-text').textContent.replace('%', '')) / 100 || 0,
                downloaded: document.getElementById('stat-downloaded').textContent,
                failed: document.getElementById('stat-failed').textContent,
                skipped: document.getElementById('stat-skipped').textContent
            };
            renderLogs(state.logs);
        }

        function renderState(state) {
            if (!state) return;
            const pct = Math.round((state.progress || 0) * 100);
            document.getElementById('progress-bar').style.width = pct + '%';
            document.getElementById('progress-text').textContent = pct + '%';
            document.getElementById('stat-downloaded').textContent = state.downloaded || 0;
            document.getElementById('stat-failed').textContent = state.failed || 0;
            document.getElementById('stat-skipped').textContent = state.skipped || 0;
            document.getElementById('status-badge').textContent = translateText(state.status || '就绪');
            document.getElementById('status-url').textContent = state.current_url || state.output_folder || translateText('等待输入 HathiTrust 链接或 Book ID');
            document.getElementById('input-path').value = state.save_dir || document.getElementById('input-path').value;

            const startBtn = document.getElementById('start-btn');
            startBtn.disabled = !!state.is_downloading;
            startBtn.classList.toggle('opacity-50', !!state.is_downloading);
            const retryFailedBtn = document.getElementById('retry-failed-btn');
            if (retryFailedBtn) {
                retryFailedBtn.disabled = !!state.is_downloading || !(latestManifestSummary && latestManifestSummary.failed_count);
                retryFailedBtn.classList.toggle('opacity-50', !!state.is_downloading);
            }
            const pauseBtn = document.getElementById('pause-btn');
            if (pauseBtn) {
                pauseBtn.disabled = !state.is_downloading;
                pauseBtn.classList.toggle('opacity-50', !state.is_downloading);
            }
            document.getElementById('pause-label').textContent = translateText(state.is_paused ? '继续' : '暂停');

            const badge = document.getElementById('status-badge');
            badge.classList.toggle('bg-primary', !!state.is_downloading && !state.is_paused);
            badge.classList.toggle('text-on-primary', !!state.is_downloading && !state.is_paused);
            badge.classList.toggle('bg-secondary-container', !state.is_downloading || !!state.is_paused);
            badge.classList.toggle('text-primary', !state.is_downloading || !!state.is_paused);

            renderLogs(state.logs || []);
            refreshManifestSummary();
            if (!state.is_downloading && pollTimer) {
                clearInterval(pollTimer);
                pollTimer = null;
            }
        }

        function renderLogs(logs) {
            const joined = logs.join('\n');
            if (joined === lastLogText) return;
            lastLogText = joined;
            const containers = [
                document.getElementById('mini-log-container'),
                document.getElementById('full-log-container')
            ];
            containers.forEach(container => {
                if (!container) return;
                container.innerHTML = '';
                if (!logs.length) {
                    container.innerHTML = `<p class="text-on-surface-variant/60">${appSettings?.language === 'en' ? 'No logs' : '暂无日志'}</p>`;
                    return;
                }
                logs.forEach(message => {
                    const entry = document.createElement('p');
                    const isError = String(message).includes('错误') || String(message).includes('失败');
                    entry.className = 'mb-1 ' + (isError ? 'text-error font-medium' : 'text-on-surface-variant/70');
                    entry.textContent = message;
                    container.appendChild(entry);
                });
                container.scrollTop = container.scrollHeight;
            });
        }

        async function refreshState() {
            try {
                const data = await api('/api/state');
                renderState(data.state);
            } catch (error) {
                console.error(error);
            }
        }

        function startPolling() {
            if (pollTimer) clearInterval(pollTimer);
            pollTimer = setInterval(refreshState, 1000);
            refreshState();
        }

        function syncMergePdfControl() {
            const isPdf = document.getElementById('input-format').value === 'pdf';
            const toggle = document.getElementById('input-merge-pdf');
            const control = document.getElementById('merge-pdf-control');
            toggle.disabled = !isPdf;
            if (!isPdf) toggle.checked = false;
            if (control) control.classList.toggle('is-disabled', !isPdf);
        }

        function syncProxyControls() {
            const enabled = document.getElementById('setting-proxy-enabled').checked;
            document.getElementById('input-proxy-enabled').checked = enabled;
            ['setting-proxy-type', 'setting-proxy-host', 'setting-proxy-port'].forEach(id => {
                const el = document.getElementById(id);
                if (!el) return;
                el.disabled = !enabled;
                el.classList.toggle('opacity-50', !enabled);
            });
        }

        document.getElementById('input-format').addEventListener('change', () => {
            syncMergePdfControl();
            scheduleHomeSettingsSave();
        });
        ['input-range', 'input-quality', 'input-interval', 'input-retry-count', 'input-retry-interval', 'input-merge-pdf'].forEach(id => {
            document.getElementById(id).addEventListener('change', scheduleHomeSettingsSave);
        });
        ['setting-language', 'setting-theme', 'setting-auto-open', 'setting-proxy-enabled', 'setting-proxy-type'].forEach(id => {
            document.getElementById(id).addEventListener('change', () => {
                if (id === 'setting-proxy-enabled') syncProxyControls();
                if (id === 'setting-theme') applyTheme(document.getElementById('setting-theme').value);
                saveSettings().catch(error => alert(error.message));
            });
        });
        ['setting-default-path', 'setting-proxy-host', 'setting-proxy-port'].forEach(id => {
            document.getElementById(id).addEventListener('change', () => saveSettings().catch(error => alert(error.message)));
        });
        document.getElementById('input-proxy-enabled').addEventListener('change', () => {
            document.getElementById('setting-proxy-enabled').checked = document.getElementById('input-proxy-enabled').checked;
            syncProxyControls();
            saveSettings({proxy_enabled: document.getElementById('input-proxy-enabled').checked}).catch(error => alert(error.message));
        });
        if (window.matchMedia) {
            window.matchMedia('(prefers-color-scheme: dark)').addEventListener('change', () => {
                if ((appSettings?.theme || 'light') === 'system') applyTheme('system');
            });
        }

        function hydrateIcons() {
            const icons = {
                home: '<path d="M3 10.5 12 3l9 7.5"/><path d="M5 10v10h5v-6h4v6h5V10"/>',
                settings: '<circle cx="12" cy="12" r="3"/><path d="M19.4 15a1.8 1.8 0 0 0 .36 2l.05.05a2 2 0 1 1-2.83 2.83l-.05-.05a1.8 1.8 0 0 0-2-.36 1.8 1.8 0 0 0-1 1.64V21a2 2 0 1 1-4 0v-.09a1.8 1.8 0 0 0-1-1.64 1.8 1.8 0 0 0-2 .36l-.05.05a2 2 0 1 1-2.83-2.83l.05-.05a1.8 1.8 0 0 0 .36-2 1.8 1.8 0 0 0-1.64-1H3a2 2 0 1 1 0-4h.09a1.8 1.8 0 0 0 1.64-1 1.8 1.8 0 0 0-.36-2l-.05-.05a2 2 0 1 1 2.83-2.83l.05.05a1.8 1.8 0 0 0 2 .36H9.3a1.8 1.8 0 0 0 1-1.64V3a2 2 0 1 1 4 0v.09a1.8 1.8 0 0 0 1 1.64 1.8 1.8 0 0 0 2-.36l.05-.05a2 2 0 1 1 2.83 2.83l-.05.05a1.8 1.8 0 0 0-.36 2V9.3a1.8 1.8 0 0 0 1.64 1H21a2 2 0 1 1 0 4h-.09a1.8 1.8 0 0 0-1.51.7Z"/>',
                list_alt: '<path d="M8 6h13"/><path d="M8 12h13"/><path d="M8 18h13"/><path d="M3 6h.01"/><path d="M3 12h.01"/><path d="M3 18h.01"/>',
                help_outline: '<circle cx="12" cy="12" r="10"/><path d="M9.1 9a3 3 0 1 1 5.8 1c-.7 1.2-2.1 1.5-2.7 2.5"/><path d="M12 17h.01"/>',
                link: '<path d="M10 13a5 5 0 0 0 7.1 0l2-2a5 5 0 0 0-7.1-7.1l-1.1 1.1"/><path d="M14 11a5 5 0 0 0-7.1 0l-2 2A5 5 0 0 0 12 20.1l1.1-1.1"/>',
                folder_open: '<path d="M3 7h6l2 2h10v9a2 2 0 0 1-2 2H5a2 2 0 0 1-2-2Z"/><path d="M3 17 5 9h16l-2 8Z"/>',
                play_arrow: '<path d="m8 5 11 7-11 7Z"/>',
                replay: '<path d="M3 12a9 9 0 1 0 3-6.7"/><path d="M3 4v6h6"/>',
                pause: '<path d="M8 5v14"/><path d="M16 5v14"/>',
                refresh: '<path d="M21 12a9 9 0 0 1-15.3 6.4"/><path d="M3 12A9 9 0 0 1 18.3 5.6"/><path d="M18 3v5h-5"/><path d="M6 21v-5h5"/>',
                delete: '<path d="M3 6h18"/><path d="M8 6V4h8v2"/><path d="M19 6l-1 14H6L5 6"/><path d="M10 11v6"/><path d="M14 11v6"/>',
                terminal: '<path d="m4 17 6-6-6-6"/><path d="M12 19h8"/>',
                help: '<circle cx="12" cy="12" r="10"/><path d="M9.1 9a3 3 0 1 1 5.8 1c-.7 1.2-2.1 1.5-2.7 2.5"/><path d="M12 17h.01"/>',
                rocket_launch: '<path d="M4.5 16.5c-1 1-1.5 2.5-1.5 4.5 2 0 3.5-.5 4.5-1.5"/><path d="M9 15 5 19"/><path d="M14 4c3-1 5-1 6-1-0 1 0 3-1 6-1 3-3 6-6 8l-6-6c2-3 5-5 8-7Z"/><circle cx="15" cy="9" r="1"/>'
            };
            document.querySelectorAll('.material-symbols-outlined').forEach(el => {
                const name = el.textContent.trim();
                const path = icons[name];
                if (path) el.innerHTML = `<svg viewBox="0 0 24 24" aria-hidden="true">${path}</svg>`;
            });
        }

        document.querySelectorAll('button, .nav-item').forEach(el => {
            el.addEventListener('mousedown', () => { el.style.transform = 'scale(0.96)'; });
            el.addEventListener('mouseup', () => { el.style.transform = ''; });
            el.addEventListener('mouseleave', () => { el.style.transform = ''; });
        });

        hydrateIcons();
        setupUrlContextMenu();
        loadSettings().catch(error => addLog(error.message, 'error')).finally(() => {
            refreshState();
            refreshManifestSummary();
        });
        syncMergePdfControl();
