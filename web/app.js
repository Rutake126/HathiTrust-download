let pollTimer = null;
let lastLogText = '';
let appSettings = null;
let latestManifestSummary = {exists: false, failed_pages: [], failed_count: 0};
let saveHomeSettingsTimer = null;

const i18n = {
  en: {
    '首页': 'Home',
    '设置': 'Settings',
    '日志': 'Logs',
    '帮助': 'Help',
    '任务参数': 'Task Parameters',
    '页码范围': 'Page Range',
    '保存格式': 'Format',
    '下载质量': 'Quality',
    '下载间隔': 'Interval',
    '重试次数': 'Retry Count',
    '重试间隔': 'Retry Delay',
    '保存目录': 'Save Folder',
    '浏览': 'Browse',
    '启用网络代理': 'Enable Proxy',
    '自动合成 PDF': 'Merge PDF',
    '下载完成后自动合并': 'Combine into single PDF',
    '下载完成后自动将图片合并为单个 PDF': 'Combine page images into single PDF',
    '开始下载': 'Start Download',
    '重试失败': 'Retry Failed',
    '暂停': 'Pause',
    '继续': 'Resume',
    '重置': 'Reset',
    '当前任务': 'Current Task',
    '等待输入 HathiTrust 链接或 Book ID': 'Waiting for HathiTrust link or Book ID',
    '总体进度': 'Overall Progress',
    '实时监控与日志': 'Live Monitor & Logs',
    '已下载': 'Downloaded',
    '失败页': 'Failed',
    '已跳过': 'Skipped',
    '暂无失败页': 'No failed pages',
    '下载记录': 'Recent Records',
    '暂无历史记录': 'No history records',
    '控制台': 'Console',
    '控制台输出': 'Console Output',
    '复制': 'Copy',
    '导出': 'Export',
    '清空': 'Clear',
    '程序就绪，等待任务。': 'Ready for a task.',
    '偏好与网络设置': 'Preferences & Network',
    '界面语言': 'Language',
    '界面主题': 'Theme',
    '默认下载目录': 'Default Download Folder',
    '下载完成后打开目录': 'Open Folder When Done',
    '下载完成后自动打开文件所在文件夹': 'Show saved files in explorer after completion',
    '下载完成后自动打开': 'Open Folder When Done',
    '任务完成后在系统文件管理器中弹出保存目录': 'Show saved files in explorer after completion',
    '启用网络代理': 'Enable Proxy',
    '通过代理服务器发送网络请求': 'Route requests through proxy',
    '代理总开关': 'Global Proxy',
    '控制是否通过代理服务器请求图书页面': 'Route requests through proxy',
    '代理协议': 'Proxy Protocol',
    '代理地址与端口': 'Proxy Host & Port',
    '主机与端口': 'Host : Port',
    '保存': 'Save',
    '确定': 'OK',
    '完成': 'Done',
    '使用帮助': 'Help & Guide',
    '使用步骤': 'Usage Steps',
    '报错处理：403 Forbidden': 'Troubleshooting: 403 Forbidden',
    '关于': 'About',
    '常见问题': 'FAQ',
    '使用帮助与常见问题': 'Help & FAQ',
    '我知道了': 'Got it',
    '粘贴': 'Paste',
    '解析': 'Parse',
    '就绪': 'Ready',
    '下载中': 'Downloading',
    '已暂停': 'Paused',
    '正在停止': 'Stopping',
    '已停止': 'Stopped',
    '出错了': 'Error',
    '生成 PDF': 'Generating PDF',
    '下载完成': 'Completed',
    '网络连通性测试': 'Network Test',
    '测试 Bing (直连) 与 Google (代理/国际) 访问情况': 'Test Bing and Google reachability',
    '测试网络': 'Test Network',
    '测试中...': 'Testing...',
    '测试通过': 'Passed',
    '测试完成': 'Finished',
    '测试失败': 'Failed'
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
  
  // Elements with data-zh and data-en
  document.querySelectorAll('[data-zh][data-en]').forEach(el => {
    const isHtml = el.dataset.zh.includes('<br>');
    if (isHtml) {
      el.innerHTML = language === 'zh-CN' ? el.dataset.zh : el.dataset.en;
    } else {
      el.textContent = language === 'zh-CN' ? el.dataset.zh : el.dataset.en;
    }
  });

  const urlInput = document.getElementById('input-url');
  if (urlInput) {
    urlInput.placeholder = language === 'zh-CN' 
      ? '请输入 HathiTrust 书籍网址或 Book ID...' 
      : 'Enter HathiTrust book URL or Book ID...';
  }

  document.querySelectorAll('#url-context-menu [data-zh], #console-context-menu [data-zh]').forEach(item => {
    item.textContent = language === 'zh-CN' ? item.dataset.zh : item.dataset.en;
  });

  renderManifestSummary(latestManifestSummary);
  loadTaskList();
}

function toggleQuickLanguage() {
  const currentLang = appSettings?.language || 'zh-CN';
  const newLang = currentLang === 'zh-CN' ? 'en' : 'zh-CN';
  document.getElementById('setting-language').value = newLang;
  saveSettings({ language: newLang });
}

function toggleQuickTheme() {
  const currentTheme = document.documentElement.classList.contains('theme-dark') ? 'dark' : 'light';
  const newTheme = currentTheme === 'dark' ? 'light' : 'dark';
  document.getElementById('setting-theme').value = newTheme;
  applyTheme(newTheme);
  saveSettings({ theme: newTheme });
}

function applyTheme(theme = 'light') {
  const selected = ['light', 'dark', 'system'].includes(theme) ? theme : 'light';
  const prefersDark = window.matchMedia && window.matchMedia('(prefers-color-scheme: dark)').matches;
  const useDark = selected === 'dark' || (selected === 'system' && prefersDark);
  document.documentElement.classList.toggle('theme-dark', useDark);
  document.documentElement.classList.toggle('theme-light', !useDark);
  document.documentElement.dataset.theme = selected;
}

function openDialog(name) {
  const dialog = document.getElementById(`dialog-${name}`);
  if (dialog) {
    dialog.classList.add('is-open');
  }
}

function closeDialog(name) {
  const dialog = document.getElementById(`dialog-${name}`);
  if (dialog) {
    dialog.classList.remove('is-open');
  }
}

// Dialog backdrop click listener
document.addEventListener('click', (e) => {
  if (e.target.classList.contains('md-dialog-backdrop')) {
    e.target.classList.remove('is-open');
  }
});

// Escape key to close open dialogs
document.addEventListener('keydown', (e) => {
  if (e.key === 'Escape') {
    document.querySelectorAll('.md-dialog-backdrop.is-open').forEach(d => d.classList.remove('is-open'));
  }
});

async function api(path, body = null) {
  const headers = {'X-App-Token': window.__APP_TOKEN__ || ''};
  const options = body === null ? {headers} : {
    method: 'POST',
    headers: {...headers, 'Content-Type': 'application/json'},
    body: JSON.stringify(body)
  };
  const response = await fetch(path, options);
  if (!response.ok) {
    let msg = `HTTP ${response.status}`;
    try {
      const errorJson = await response.json();
      msg = errorJson.error || msg;
    } catch (_) {}
    const err = new Error(msg);
    err.status = response.status;
    throw err;
  }
  const data = await response.json();
  if (!data.ok) {
    const error = new Error(data.error || '请求失败');
    error.code = data.code || 'UNKNOWN_ERROR';
    throw error;
  }
  return data;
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

async function loadSettings() {
  try {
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
    loadTaskList();
  } catch (error) {
    console.error('Failed to load bootstrap settings', error);
  }
}

async function saveSettings(partial = {}) {
  const settingPath = (document.getElementById('setting-default-path')?.value || '').trim();
  const homePath = (document.getElementById('input-path')?.value || '').trim();
  const activeSaveDir = partial.default_save_dir || homePath || settingPath;

  const payload = {
    language: document.getElementById('setting-language').value,
    theme: document.getElementById('setting-theme').value,
    default_save_dir: activeSaveDir,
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
  if (appSettings.default_save_dir) {
    document.getElementById('setting-default-path').value = appSettings.default_save_dir;
    document.getElementById('input-path').value = appSettings.default_save_dir;
  }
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

async function quickPasteUrl() {
  try {
    const input = document.getElementById('input-url');
    const result = await api('/api/clipboard');
    if (result.text) {
      input.value = result.text.trim();
      input.focus();
      await parseBook();
    } else {
      input.focus();
    }
  } catch (error) {
    document.getElementById('input-url').focus();
  }
}

async function parseBook() {
  try {
    const input = document.getElementById('input-url').value.trim();
    if (!input) throw new Error(translateText('请先输入 HathiTrust 链接或 Book ID'));
    const parseBtn = document.getElementById('parse-btn');
    parseBtn.disabled = true;
    const data = await api('/api/parse', {input});
    renderState(data.state);
    await refreshManifestSummary(data.book_id);
    addLog(`已解析图书: ${data.book_id}`, 'process');
  } catch (error) {
    addLog(error.message, 'error');
    alert(error.message);
  } finally {
    document.getElementById('parse-btn').disabled = false;
  }
}

async function startDownload(retryFailedOnly = false) {
  try {
    const payload = formPayload();
    if (!payload.url) throw new Error(translateText('请先输入 HathiTrust 链接或 Book ID'));
    if (retryFailedOnly) {
      const summary = await refreshManifestSummary();
      if (!summary.exists) throw new Error(summary.message || translateText('未找到下载记录，无法重试失败页'));
      if (!summary.failed_count) throw new Error(translateText('下载记录中没有失败页，无需重试'));
      const preview = summary.failed_pages.slice(0, 20).join(', ');
      const suffix = summary.failed_count > 20 ? ` 等 ${summary.failed_count} 页` : '';
      if (!confirm(`将重试 ${summary.failed_count} 个失败页：${preview}${suffix}\n是否继续？`)) return;
    }
    payload.retry_failed_only = !!retryFailedOnly;
    await api('/api/start', payload);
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

async function copyConsoleLogs() {
  try {
    const container = document.getElementById('full-log-container');
    const text = container.innerText || container.textContent || '';
    if (!text.trim()) return;
    await api('/api/clipboard', { text });
    addLog('日志已复制到剪贴板', 'process');
  } catch (error) {
    addLog('复制失败: ' + error.message, 'error');
  }
}

async function chooseFolder(scope) {
  try {
    const initial = scope === 'settings'
      ? document.getElementById('setting-default-path').value
      : document.getElementById('input-path').value;
    const data = await api('/api/select-folder', {initial_dir: initial});
    if (!data.path) return;
    document.getElementById('setting-default-path').value = data.path;
    document.getElementById('input-path').value = data.path;
    await saveSettings({default_save_dir: data.path});
    await refreshManifestSummary();
    loadTaskList();
  } catch (error) {
    addLog(error.message, 'error');
    alert(error.message);
  }
}

async function testNetworkConnection() {
  const btn = document.getElementById('test-network-btn');
  const btnText = document.getElementById('test-network-btn-text');
  if (btn) btn.disabled = true;
  if (btnText) btnText.textContent = translateText('测试中...');

  const proxyEnabled = document.getElementById('setting-proxy-enabled')?.checked ?? false;
  const proxyType = document.getElementById('setting-proxy-type')?.value || 'HTTP';
  const proxy = joinProxy();

  try {
    const data = await api('/api/test-network', {
      proxy_enabled: proxyEnabled,
      proxy: proxy,
      proxy_type: proxyType
    });
    if (data.ok && data.result) {
      const res = data.result;
      const bingOk = res.bing?.ok;
      const googleOk = res.google?.ok;
      if (btnText) {
        btnText.textContent = (bingOk && googleOk) ? translateText('测试通过') : translateText('测试完成');
      }
    }
  } catch (error) {
    addLog('网络测试请求失败: ' + error.message, 'error');
    if (btnText) btnText.textContent = translateText('测试失败');
  } finally {
    setTimeout(() => {
      if (btn) btn.disabled = false;
      if (btnText) btnText.textContent = translateText('测试网络');
    }, 2500);
  }
}

async function loadTaskList() {
  const container = document.getElementById('history-task-list');
  if (!container) return;
  try {
    const saveDir = document.getElementById('input-path')?.value.trim() || appSettings?.default_save_dir || '';
    const data = await api(`/api/tasks?save_dir=${encodeURIComponent(saveDir)}`);
    const tasks = data.tasks || [];
    if (!tasks.length) {
      container.innerHTML = `<div class="empty-history-text">${translateText('暂无历史记录')}</div>`;
      return;
    }
    container.innerHTML = '';
    tasks.forEach(task => {
      const item = document.createElement('div');
      item.className = 'history-item';
      item.title = `${task.book_id} (${task.updated_at || ''})`;
      
      const meta = document.createElement('div');
      meta.className = 'history-item-meta';
      
      const title = document.createElement('span');
      title.className = 'history-item-title';
      title.textContent = task.book_id;
      
      const sub = document.createElement('span');
      sub.className = 'history-item-sub';
      sub.textContent = (task.updated_at || '').slice(0, 16);
      
      meta.appendChild(title);
      meta.appendChild(sub);
      
      const stats = document.createElement('div');
      stats.className = 'history-item-stats';
      
      const dlBadge = document.createElement('span');
      dlBadge.className = 'history-badge badge-success';
      dlBadge.textContent = `${translateText('已下载')} ${task.downloaded || 0}`;
      stats.appendChild(dlBadge);
      
      if (task.failed > 0) {
        const failBadge = document.createElement('span');
        failBadge.className = 'history-badge badge-error';
        failBadge.textContent = `${translateText('失败页')} ${task.failed}`;
        stats.appendChild(failBadge);
      }
      
      item.appendChild(meta);
      item.appendChild(stats);
      
      item.addEventListener('click', async () => {
        const inputUrl = document.getElementById('input-url');
        if (inputUrl) {
          inputUrl.value = task.book_id;
          inputUrl.focus();
        }
        await parseBook();
      });
      
      container.appendChild(item);
    });
  } catch (error) {
    console.error('Failed to load task list', error);
  }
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
    const targetBookId = (bookId || document.getElementById('input-url')?.value || '').trim();
    if (!targetBookId) {
      renderManifestSummary({exists: false, failed_pages: [], failed_count: 0, message: '暂无失败页'});
      return latestManifestSummary;
    }
    const payload = {
      book_id: targetBookId,
      save_dir: (document.getElementById('input-path')?.value || '').trim()
    };
    const data = await api('/api/manifest-summary', payload);
    renderManifestSummary(data.summary);
    return data.summary;
  } catch (error) {
    renderManifestSummary({exists: false, failed_pages: [], failed_count: 0, message: '暂无失败页'});
    return latestManifestSummary;
  }
}

function addLog(message, type = 'info') {
  const container = document.getElementById('full-log-container');
  if (!container) return;
  const entry = document.createElement('div');
  entry.className = 'log-line ' + (type === 'error' ? 'is-error' : (type === 'process' ? 'is-process' : ''));
  entry.textContent = message;
  container.appendChild(entry);
  container.scrollTop = container.scrollHeight;
}

function renderState(state) {
  if (!state) return;
  const isCompleted = state.status === '下载完成';
  let pct = Math.floor((state.progress || 0) * 100);
  if (isCompleted) {
    pct = 100;
  } else {
    pct = Math.min(99, Math.max(0, pct));
  }
  const progressBar = document.getElementById('progress-bar');
  const progressText = document.getElementById('progress-text');
  if (progressBar) progressBar.style.width = pct + '%';
  if (progressText) progressText.textContent = pct + '%';
  
  document.getElementById('stat-downloaded').textContent = state.downloaded || 0;
  document.getElementById('stat-failed').textContent = state.failed || 0;
  document.getElementById('stat-skipped').textContent = state.skipped || 0;
  
  const statusBadge = document.getElementById('status-badge');
  const topStatusChip = document.getElementById('top-status-chip');
  const currentStatus = state.status || '就绪';
  if (statusBadge) statusBadge.textContent = translateText(currentStatus);
  if (topStatusChip) {
    topStatusChip.classList.toggle('is-active', !!state.is_downloading && !state.is_paused);
  }
  
  document.getElementById('status-url').textContent = state.current_url || state.output_folder || translateText('等待输入 HathiTrust 链接或 Book ID');
  if (state.is_downloading && state.save_dir) {
    document.getElementById('input-path').value = state.save_dir;
  }

  const startBtn = document.getElementById('start-btn');
  if (startBtn) startBtn.disabled = !!state.is_downloading;
  
  const retryFailedBtn = document.getElementById('retry-failed-btn');
  if (retryFailedBtn) {
    retryFailedBtn.disabled = !!state.is_downloading || !(latestManifestSummary && latestManifestSummary.failed_count);
  }
  
  const pauseBtn = document.getElementById('pause-btn');
  if (pauseBtn) {
    pauseBtn.disabled = !state.is_downloading;
  }
  const pauseLabel = document.getElementById('pause-label');
  if (pauseLabel) {
    pauseLabel.textContent = translateText(state.is_paused ? '继续' : '暂停');
  }

  renderLogs(state.logs || []);
  refreshManifestSummary();
  
  if (!state.is_downloading && pollTimer) {
    clearInterval(pollTimer);
    pollTimer = null;
    loadTaskList();
  }
}

function createLogLineElement(message) {
  const entry = document.createElement('div');
  const isError = String(message).includes('错误') || String(message).includes('失败');
  const isProcess = String(message).includes('开始') || String(message).includes('成功') || String(message).includes('合并');
  entry.className = 'log-line ' + (isError ? 'is-error' : (isProcess ? 'is-process' : ''));
  entry.textContent = message;
  return entry;
}

function renderLogs(logs) {
  const container = document.getElementById('full-log-container');
  if (!container) return;

  const joined = logs.join('\n');
  if (joined === lastLogText) return;
  lastLogText = joined;

  if (!logs.length) {
    container.innerHTML = `<div class="log-line text-muted">${translateText('程序就绪，等待任务。')}</div>`;
    return;
  }

  const hasPlaceholder = container.querySelector('.text-muted');
  if (hasPlaceholder) {
    container.innerHTML = '';
  }

  const existingEntries = container.querySelectorAll('.log-line');
  const existingCount = hasPlaceholder ? 0 : existingEntries.length;

  const selection = window.getSelection();
  const hasSelection = selection && selection.toString().length > 0 && container.contains(selection.anchorNode);
  const isNearBottom = container.scrollHeight - container.scrollTop - container.clientHeight < 50;

  if (existingCount > 0 && logs.length >= existingCount && logs.slice(0, existingCount).join('\n') === Array.from(existingEntries).map(e => e.textContent).join('\n')) {
    if (logs.length > existingCount) {
      const fragment = document.createDocumentFragment();
      for (let i = existingCount; i < logs.length; i++) {
        fragment.appendChild(createLogLineElement(logs[i]));
      }
      container.appendChild(fragment);
    }
  } else {
    container.innerHTML = '';
    const fragment = document.createDocumentFragment();
    logs.forEach(message => {
      fragment.appendChild(createLogLineElement(message));
    });
    container.appendChild(fragment);
  }

  if (isNearBottom && !hasSelection) {
    container.scrollTop = container.scrollHeight;
  }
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
  if (toggle) {
    toggle.disabled = !isPdf;
    if (!isPdf) toggle.checked = false;
  }
  if (control) control.style.opacity = isPdf ? '1' : '0.5';
}

function syncProxyControls() {
  const enabled = document.getElementById('setting-proxy-enabled').checked;
  document.getElementById('input-proxy-enabled').checked = enabled;
  const proxyVal = joinProxy();
  const desc = document.getElementById('proxy-status-desc');
  if (desc) {
    desc.textContent = enabled ? `${proxyVal}` : '未启用';
  }
  ['setting-proxy-type', 'setting-proxy-host', 'setting-proxy-port'].forEach(id => {
    const el = document.getElementById(id);
    if (!el) return;
    el.disabled = !enabled;
    el.style.opacity = enabled ? '1' : '0.5';
  });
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
}

function setupConsoleContextMenu() {
  const container = document.getElementById('full-log-container');
  const menu = document.getElementById('console-context-menu');
  if (!container || !menu) return;

  let cachedSelectedText = '';
  const hideMenu = () => { menu.hidden = true; };

  container.addEventListener('contextmenu', event => {
    event.preventDefault();
    const selection = window.getSelection();
    cachedSelectedText = selection ? selection.toString() : '';
    const copySelectionBtn = menu.querySelector('[data-command="copy-selection"]');
    if (copySelectionBtn) {
      copySelectionBtn.disabled = !cachedSelectedText.trim();
    }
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
      if (command === 'copy-selection') {
        const text = window.getSelection()?.toString() || cachedSelectedText || '';
        if (text) {
          await api('/api/clipboard', { text });
          if (navigator.clipboard && navigator.clipboard.writeText) {
            await navigator.clipboard.writeText(text).catch(() => {});
          }
          addLog('已复制选中文本到剪贴板', 'process');
        }
      } else if (command === 'copy-all') {
        await copyConsoleLogs();
      } else if (command === 'select-all-logs') {
        const selection = window.getSelection();
        const range = document.createRange();
        range.selectNodeContents(container);
        selection.removeAllRanges();
        selection.addRange(range);
      } else if (command === 'clear-logs') {
        clearLogs();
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
}

function setupClipboardCopyHelper() {
  document.addEventListener('copy', async () => {
    const selection = window.getSelection()?.toString();
    if (selection) {
      try {
        await api('/api/clipboard', { text: selection });
      } catch (_) {}
    }
  });
}

function updateMaximizeButton(isMaximized) {
  const btn = document.querySelector('.win-max');
  if (!btn) return;
  if (isMaximized) {
    btn.title = '向下还原';
    btn.setAttribute('aria-label', '向下还原');
    btn.innerHTML = `<svg viewBox="0 0 10 10"><path d="M3.5 3.5V1.5h5v5H7" fill="none" stroke="currentColor" stroke-width="1.1"/><rect x="1.5" y="3.5" width="5" height="5" fill="none" stroke="currentColor" stroke-width="1.1"/></svg>`;
  } else {
    btn.title = '最大化';
    btn.setAttribute('aria-label', '最大化');
    btn.innerHTML = `<svg viewBox="0 0 10 10"><rect x="1.5" y="1.5" width="7" height="7" fill="none" stroke="currentColor" stroke-width="1.1"/></svg>`;
  }
}
window.updateMaximizeButton = updateMaximizeButton;

async function windowAction(action) {
  if (window.pywebview && window.pywebview.api && typeof window.pywebview.api[action] === 'function') {
    try {
      await window.pywebview.api[action]();
      return;
    } catch (e) {
      console.warn('pywebview api error, falling back to http', e);
    }
  }
  try {
    await api(`/api/window/${action}`, {});
  } catch (error) {
    console.error('Window action error:', error);
  }
}

// Initialize on DOM load
window.addEventListener('DOMContentLoaded', () => {
  const topAppBar = document.querySelector('.top-app-bar');
  if (topAppBar) {
    topAppBar.addEventListener('dblclick', (e) => {
      if (e.target.closest('button, input, select, textarea, a, .window-controls, .top-bar-actions')) {
        return;
      }
      windowAction('maximize');
    });
  }
  document.getElementById('input-format')?.addEventListener('change', () => {
    syncMergePdfControl();
    scheduleHomeSettingsSave();
  });

  ['input-range', 'input-quality', 'input-interval', 'input-retry-count', 'input-retry-interval', 'input-merge-pdf'].forEach(id => {
    document.getElementById(id)?.addEventListener('change', scheduleHomeSettingsSave);
  });

  ['setting-language', 'setting-theme', 'setting-auto-open', 'setting-proxy-enabled', 'setting-proxy-type'].forEach(id => {
    document.getElementById(id)?.addEventListener('change', () => {
      if (id === 'setting-proxy-enabled') syncProxyControls();
      if (id === 'setting-theme') applyTheme(document.getElementById('setting-theme').value);
      saveSettings().catch(error => alert(error.message));
    });
  });

  ['input-path', 'setting-default-path'].forEach(id => {
    document.getElementById(id)?.addEventListener('change', () => {
      const val = (document.getElementById(id)?.value || '').trim();
      if (val) {
        document.getElementById('input-path').value = val;
        document.getElementById('setting-default-path').value = val;
        saveSettings({default_save_dir: val}).catch(error => alert(error.message));
        refreshManifestSummary();
        loadTaskList();
      }
    });
  });

  ['setting-proxy-host', 'setting-proxy-port'].forEach(id => {
    document.getElementById(id)?.addEventListener('change', () => saveSettings().catch(error => alert(error.message)));
  });

  document.getElementById('input-proxy-enabled')?.addEventListener('change', () => {
    document.getElementById('setting-proxy-enabled').checked = document.getElementById('input-proxy-enabled').checked;
    syncProxyControls();
    saveSettings({proxy_enabled: document.getElementById('input-proxy-enabled').checked}).catch(error => alert(error.message));
  });

  // Enter key on input-url triggers parse
  document.getElementById('input-url')?.addEventListener('keydown', (e) => {
    if (e.key === 'Enter') {
      e.preventDefault();
      parseBook();
    }
  });

  if (window.matchMedia) {
    window.matchMedia('(prefers-color-scheme: dark)').addEventListener('change', () => {
      if ((appSettings?.theme || 'light') === 'system') applyTheme('system');
    });
  }

  setupUrlContextMenu();
  setupConsoleContextMenu();
  setupClipboardCopyHelper();
  loadSettings().catch(error => addLog(error.message, 'error')).finally(() => {
    refreshState();
    refreshManifestSummary();
    loadTaskList();
  });
  syncMergePdfControl();
});
