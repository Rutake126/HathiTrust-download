# HathiTrust Downloader 开发与交接文档 (Handover & Maintenance Guide)

> 本文档用于系统梳理本项目架构、代码结构、核心业务流程、本地调试与打包发布指南，方便后续进行二次开发与功能维护。

---

## 📌 目录
- [1. 项目概述与技术栈](#1-项目概述与技术栈)
- [2. 目录结构说明](#2-目录结构说明)
- [3. 核心架构与各模块职责](#3-核心架构与各模块职责)
- [4. 前后端通信 API 说明](#4-前后端通信-api-说明)
- [5. 关键业务流程与机制](#5-关键业务流程与机制)
- [6. 本地开发与调试方法](#6-本地开发与调试方法)
- [7. 打包构建指南 (PyInstaller)](#7-打包构建指南-pyinstaller)
- [8. 维护与二次开发常见注意点 (踩坑指南)](#8-维护与二次开发常见注意点-踩坑指南)

---

## 1. 项目概述与技术栈

本程序是一款面向 **HathiTrust 数字图书馆** 的全自动图书下载与合并工具。支持单页下载、跳过已下载页、失败自动重试、批量合成单个 PDF 以及无缝网络代理支持。

### 技术栈构成
- **后端内核 (Python 3.10+)**：
  - `DrissionPage`：用于自动化驱动无头/真实 Chromium 浏览器会话，模拟请求并采集页面图片。
  - `http.server.ThreadingHTTPServer`：轻量级本地 RESTful API 服务，前后端通过 JSON 通信。
  - `img2pdf`：高保真将下载的图片合并为 PDF 文档。
  - `pywebview` + `pythonnet`：Windows 平台桌面端无边框 Web 容器宿主。
- **前端界面 (Web 技术栈)**：
  - 原生 HTML5 / CSS3 (Material 3 设计语言、自适应深浅主题、响应式双层布局) / 原生 JavaScript (无框架依赖、高响应度)。
  - 内置中英双语（i18n）动态无刷新切换。

---

## 2. 目录结构说明

```text
HathiTrust-download-main/
├── assets/                     # 静态图标与视觉资源
│   ├── app.ico                 # 应用程序主图标
│   └── hathitrust-downloader-ui.png
├── hathitrust_downloader/      # 后端核心源码模块
│   ├── __init__.py
│   ├── app.py                  # 桌面端主启动器 (初始化 pywebview 容器与窗口事件)
│   ├── browser.py              # DrissionPage 浏览器会话管理、NTP 网络时间校准
│   ├── clipboard.py            # 系统剪贴板交互工具类 (支持 Windows/ctypes/tkinter)
│   ├── config.py               # 全局配置、资源路径解析及安全会话 Token
│   ├── downloader.py           # 核心下载执行引擎与多线程下载状态机
│   ├── errors.py               # 自定义异常定义
│   ├── manifest.py             # 下载元数据与进度记录文件 (manifest.json) 管理
│   ├── parser.py               # HathiTrust 网址/Book ID 正则解析与校验
│   ├── pdf.py                  # 图片转 PDF 合成模块
│   ├── server.py               # 本地 HTTP 服务处理程序 (AppHandler REST API)
│   └── settings.py             # 用户偏好设置持久化 (默认路径、代理、语言等)
├── web/                        # 前端界面资源
│   ├── index.html              # 主界面布局结构与弹窗模态框
│   ├── app.css                 # 样式表 (包含主题变量、控制台高亮、右键菜单)
│   └── app.js                  # 前端交互逻辑、状态轮询、右键菜单与多语言映射
├── build_optimized.bat         # 生产环境一键打包优化脚本 (推荐)
├── build.bat                   # 基础打包脚本
├── main.py                     # 桌面客户端标准启动入口
├── run_browser.py              # 纯浏览器模式调试入口 (脱离 pywebview 调试前端)
├── requirements.txt            # 运行时依赖清单
├── requirements.lock           # 锁定版本清单
└── README.md                   # 用户说明文档与更新日志
```

---

## 3. 核心架构与各模块职责

### 3.1 后端服务 (`hathitrust_downloader/`)
- **`app.py`**：
  - 启动本地后台 HTTP 服务的守护线程；
  - 调用 `webview.create_window` 创建窗口，设置 `frameless=True`（无边框），并注入窗口控制 API（最小化、最大化/还原、关闭）；
  - **重要设定**：`easy_drag=False`，防止全局拦截鼠标划选拖拽，由顶栏 `-webkit-app-region: drag` 单独控制窗口移动。
- **`server.py`**：
  - 实现 `AppHandler`，拦截 `/api/*` 请求；
  - 安全机制：验证 `Origin` / `Host`，防跨站攻击与目录穿越。
- **`downloader.py`**：
  - 运行于独立后台线程的 `DownloadWorker`；
  - 提供 `START` / `PAUSE` / `RESUME` / `RESET` 等状态控制；
  - 负责单页重试、网络延迟控制、图片头字节魔数校验（确保下载的文件为有效 JPEG，防止误判）；
  - 下载完成后触发 `manifest.json` 写入及可选的 PDF 合并任务。
- **`manifest.py`**：
  - 每个书籍下载目录下会生成 `manifest.json`，记录 `downloaded_pages`、`failed_pages` 与总页数；
  - 供前端展示“已下、失败、跳过”指标及“重试失败页”提供目标页清单。
- **`settings.py`**：
  - 配置文件存放在当前用户主目录下（`~/.hathitrust_downloader_settings.json`）；
  - 保存默认下载目录、代理协议/主机/端口/开关、界面主题、语言等偏好。

### 3.2 前端界面 (`web/`)
- **`index.html`**：
  - **顶部**：Window Titlebar（含品牌、状态指示、多语言切换、设置/帮助弹窗按钮、窗口三键）；
  - **上半区 (Top Tier)**：URL 解析栏、下载参数网格（页码范围、格式、画质 DPI、间隔、重试）、保存路径选择、代理开关与开始/重试/暂停/重置控制；
  - **下半区 (Bottom Tier)**：实时状态栏、失败页提示与控制台日志区（支持复制、导出、清空）；
  - **模态框与上下文菜单**：偏好设置弹窗、使用帮助弹窗、URL 右键菜单、控制台右键菜单。
- **`app.js`**：
  - **状态同步**：通过 `startPolling()` 定时向 `/api/state` 轮询当前任务状态、进度及日志；
  - **增量日志渲染 (`renderLogs`)**：新日志产生时增量追加，避免重复刷新造成选区丢失；
  - **全方位复制机制**：支持控制台划选后快捷键 `Ctrl+C`、右键菜单点击复制（通过 `/api/clipboard` 确保在任何 WebView 模式下可靠生效）；
  - **国际化 (`applyLanguage`)**：遍历所有 `[data-zh][data-en]` 属性实现中英文即时切换。

---

## 4. 前后端通信 API 说明

本地服务端默认监听随机空闲端口（由 `find_free_port()` 分配），所有请求均需携带 Header 或 Query 参数中的会话 Session Token。

| 接口路由 | 方法 | 请求体 Payload 示例 | 返回说明 | 功能描述 |
| :--- | :--- | :--- | :--- | :--- |
| `/api/state` | GET | 无 | `{"ok": true, "state": {...}}` | 轮询当前下载状态、进度百分比及完整日志 |
| `/api/start` | POST | `{"url": "...", "page_range": "1-50", "quality": 300, ...}` | `{"ok": true, "message": "..."}` | 校验参数并启动下载任务 |
| `/api/pause` | POST | 无 | `{"ok": true, "paused": true/false}` | 暂停 / 继续当前下载任务 |
| `/api/reset` | POST | 无 | `{"ok": true}` | 停止当前下载并重置任务与进度条 |
| `/api/settings` | GET/POST | `{"proxy_enabled": true, "default_save_dir": "..."}` | `{"ok": true, "settings": {...}}` | 获取或持久化用户设置 |
| `/api/select-folder` | POST | `{"initial_dir": "C:\\..."}` | `{"ok": true, "path": "D:\\..."}` | 调出系统原生文件夹选取窗口 |
| `/api/clipboard` | GET/POST | `{"text": "..."}` (POST时) | `{"ok": true, "text": "..."}` | 跨端读写系统剪贴板 |
| `/api/manifest-summary` | POST | `{"book_id": "...", "save_dir": "..."}` | `{"ok": true, "summary": {...}}` | 获取指定书籍历史下载进度与失败页 |
| `/api/history` | GET | 无 | `{"ok": true, "tasks": [...]}` | 查询本地历史任务列表 |
| `/api/window/minimize` | POST | 无 | `{"ok": true}` | 最小化窗口 |
| `/api/window/maximize` | POST | 无 | `{"ok": true}` | 最大化 / 向下还原窗口 |
| `/api/window/close` | POST | 无 | `{"ok": true}` | 关闭应用程序 |

---

## 5. 关键业务流程与机制

```mermaid
flowchart TD
    A["用户输入 HathiTrust 链接 / Book ID"] --> B["点击「解析」"]
    B --> C{"校验合法性 (parser.py)"}
    C -- 失败 --> D["提示错误：无法识别 Book ID"]
    C -- 成功 --> E["提取 Book ID，读取历史 manifest.json"]
    E --> F["点击「开始下载」"]
    F --> G["启动后台线程 DownloadWorker"]
    G --> H["NTP 时间偏差检测与同步"]
    H --> I["按页码循环抓取 (DrissionPage)"]
    I --> J{"目标图片是否存在且有效？"}
    J -- 已存在且合法 --> K["跳过 (Skip)"]
    J -- 否 --> L["发起网络请求并保存 JPEG"]
    L --> M{"JPEG 校验 (FF D8 FF 魔数)"}
    M -- 失败 --> N["触发重试机制 (最多 N 次)"]
    M -- 成功 --> O["写入 manifest.json，更新进度状态"]
    O --> P{"所有页码下载完毕？"}
    P -- 否 --> I
    P -- 是 --> Q{"是否勾选「自动合成 PDF」？"}
    Q -- 是 --> R["调用 img2pdf 输出合并 PDF"]
    Q -- 否 --> S["完成下载任务"]
    R --> S
```

---

## 6. 本地开发与调试方法

### 6.1 环境准备
建议使用 Python 3.10 或 3.11 虚拟环境：
```bash
# 1. 创建并激活虚拟环境
python -m venv .venv
.venv\Scripts\activate

# 2. 安装必要依赖
pip install -r requirements.txt
pip install pywebview
```

### 6.2 两种调试运行方式
1. **桌面容器模式 (完整体验测试)**：
   ```bash
   python main.py
   ```
   *该模式会启动本地微服务并通过 `pywebview` 呼出无边框桌面程序。*

2. **默认浏览器模式 (前端与样式高效调试)**：
   ```bash
   python run_browser.py
   ```
   *该模式会自动打开 Chrome/Edge 等系统浏览器，支持直接使用 F12 开发者工具实时调试 DOM、CSS 和 JS 脚本。*

---

## 7. 打包构建指南 (PyInstaller)

项目根目录提供了经过裁剪优化的批处理脚本 `build_optimized.bat`。

### 7.1 打包环境配置
```bash
# 建议为打包单独创建 .pack-venv 环境以保持依赖纯净
python -m venv .pack-venv
.pack-venv\Scripts\python.exe -m pip install --upgrade pip
.pack-venv\Scripts\python.exe -m pip install -r requirements.lock pyinstaller==6.21.0
```

### 7.2 一键打包
在项目根目录下直接双击运行或命令行执行：
```cmd
build_optimized.bat
```
- **输出路径**：`dist\HathiTrust-Downloader-v3.0.exe` (体积仅约 **13.1 MB**)
- **打包参数特点**：
  - 单文件封装（`--onefile --windowed`）；
  - 打包内嵌 `web/` 与 `assets/` 静态资源目录；
  - 深度集成 UPX 极致压缩与依赖裁剪，剔除无用重型库（Pillow AVIF 编解码器、pikepdf/qpdf C++底层、tkinter、sqlite3、multiprocessing 等），体积由 21.2MB 缩减至 13.1MB。

---

## 8. 维护与二次开发常见注意点 (踩坑指南)

1. **`pywebview` 的窗口拖拽与文字选择冲突**：
   - 严禁在 `webview.create_window` 中开启 `easy_drag=True`，否则会导致整个页面的文字划选事件被底层系统窗口拖拽钩子拦截；
   - 窗口拖拽必须严格限制在顶栏 `.top-app-bar` 的 CSS 属性 `-webkit-app-region: drag`，并在非拖拽子元素（按钮、开关）上增加 `-webkit-app-region: no-drag`。

2. **日志实时刷新的选区保护**：
   - 在 `web/app.js` 的 `renderLogs` 函数中，必须采用增量追加节点（`existingCount` 比对），不得频繁使用 `innerHTML = ''`，否则会强行清空用户正在鼠标划选的文本。

3. **浏览器实例与孤儿进程自动清理**：
   - 当浏览器发生异常崩溃或执行断点重试时，`cleanup_lingering_browser()` 会自动通过 `psutil` 精确识别并清理挂载在 `BROWSER_PROFILE_DIR` 下的旧浏览器实例，避免旧窗口残留或占用调试端口。

4. **网络代理配置**：
   - 目标站点对非美区 IP 有严格限制（常报 403 Forbidden）。后端在下载前会通过连接目标并测试网络连通性；
   - 代理地址格式统一采用 `host:port`（如 `127.0.0.1:7897`），并在前端支持 HTTP / SOCKS5 协议配置。

5. **多语言词条同步**：
   - 修改 `web/index.html` 中的文案时，记得同步检查元素的 `data-zh` 和 `data-en` 属性，并在 `web/app.js` 的 `i18n.en` 字典中补齐映射。

6. **路径安全校验**：
   - 所有输出路径和书籍 ID 必须经过 `hathitrust_downloader.parser` 的安全过滤，禁止含 `..`、`\`、`/` 或非法字符，防止写入目录逃逸。
