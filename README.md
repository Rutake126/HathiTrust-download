# HathiTrust 图片下载脚本

基于 **DrissionPage** 库开发的自动化下载工具，模拟真实浏览器行为，实现 HathiTrust 图书页面图片的自动化保存。

## 软件界面

![HathiTrust Downloader 软件界面](assets/hathitrust-downloader-ui.png)

## 使用须知

- 本工具仅供学术研究与个人学习使用，请遵守 HathiTrust 的使用条款。
- 下载频率过高可能触发服务器限流，建议合理设置下载间隔。

## 🚀 软件下载

如果您不想配置 Python 环境，可以直接下载编译好的可执行文件：

- **[HathiTrust-Downloader.exe (Windows)]([https://github.com/Rutake126/HathiTrust-download/releases/download/v2.0.2/HathiTrust-Downloader.exe](https://release-assets.githubusercontent.com/github-production-release-asset/1021831924/fb994ac9-53b8-4e35-9821-39c2b20cbf9f?sp=r&sv=2018-11-09&sr=b&spr=https&se=2026-05-22T03%3A30%3A06Z&rscd=attachment%3B+filename%3DHathiTrust-Downloader-v2.0.2.exe&rsct=application%2Foctet-stream&skoid=96c2d410-5711-43a1-aedd-ab1947aa7ab0&sktid=398a6654-997b-47e9-b12b-9515b896b4de&skt=2026-05-22T02%3A29%3A19Z&ske=2026-05-22T03%3A30%3A06Z&sks=b&skv=2018-11-09&sig=CfVygcwq%2FI%2F6QOL9hVO%2BL9Ap6Hup%2Bb8b6YR7aLIJSSE%3D&jwt=eyJ0eXAiOiJKV1QiLCJhbGciOiJIUzI1NiJ9.eyJpc3MiOiJnaXRodWIuY29tIiwiYXVkIjoicmVsZWFzZS1hc3NldHMuZ2l0aHVidXNlcmNvbnRlbnQuY29tIiwia2V5Ijoia2V5MSIsImV4cCI6MTc3OTQxOTc2MiwibmJmIjoxNzc5NDE3OTYyLCJwYXRoIjoicmVsZWFzZWFzc2V0cHJvZHVjdGlvbi5ibG9iLmNvcmUud2luZG93cy5uZXQifQ.eNV91sbtQ23ePwsUdpeb5zx3LGfKVVmXreHiqOFO7pM&response-content-disposition=attachment%3B%20filename%3DHathiTrust-Downloader-v2.0.2.exe&response-content-type=application%2Foctet-stream)**
  - *注：下载后直接运行即可，无需安装 Python。*

## 📝 更新日志

### 2026.08.29

* **[新增]** 设置页一键「网络测试」：无需输入链接即可一键检测 Bing（国内/直连）与 Google（国际/代理）连通性及延迟，并在控制台实时输出检测结果。
* **[新增]** 控制台右键菜单：支持「复制选中内容」「复制全部日志」「全选日志」和「清空控制台」，并打通 `Ctrl+C` 快捷复制。
* **[新增]** 窗口最大化/向下还原：自定义顶栏支持窗口最大化与还原切换，支持双击顶栏缩放与图标状态动态同步。
* **[改进]** 目录双向实时联动：主界面与设置弹窗目录全面双向绑定与实时持久化保存，彻底解决路径丢失或意外重置问题。
* **[改进]** 计时与进度条准确性：新增活跃时钟（`ActiveDurationTracker`），排除熄屏休眠、暂停及重连等待时间；进度条仅在完全下载与生成 PDF 结束时显示 100%。
* **[改进]** 浏览器进程自愈与清理：断点重试或任务结束时自动销毁残留旧浏览器窗口与调试端口占用。
* **[优化]** 打包体积深度瘦身：裁剪无用重型依赖，单文件 EXE 由 21.2MB 极致缩减至 **13.1MB**。
* **[改进]** 重写了界面：优化了布局与交互，大幅提升操作与视觉体验。

### 2026.07.05

* **[新增]** 下载链接输入框支持右键剪切、复制、粘贴和全选。
* **[新增]** 下载浏览器会话先比较网络时间，仅在偏差超过 30 秒时校正，不修改 Windows 系统时间。
* **[安全]** 本地 API 增加 Host、Origin、启动会话和 CSP 防护。
* **[安全]** 严格校验 HathiTrust URL 与 Book ID，阻止输出目录逃逸。
* **[安全]** 网络时间改为多 NTP 节点共识，并限制单页图片最大为 50 MB。

### 2026.05.21

* **[新增]** 下载后合成 PDF 功能：下载完成后可将所有图片自动合并为 PDF 文件。
* **[改进]** UI 界面优化：调整了部分界面布局，提升使用体验。

### 2026.05.18


* **[新增]** 强制解析流程：用户必须先点击「解析」成功提取 Book ID 后才能开始下载；修改链接后需重新解析。
* **[新增]** 保存目录由用户手动选择，不再硬编码默认路径，避免权限问题。
* **[打包]** 输出文件更名为 `HathiTrust-Downloader-v2.0.1.exe`，体积约 15.78 MB。

### 2026.05.13

* **[新增]** 文件存在性检测：下载前若目标文件已存在且为有效 JPEG，自动跳过，避免重复下载。
* **[新增]** 代理可用性预检：开启代理后通过 Google `generate_204` 端点验证代理是否真的工作，失败则中断下载并提示。
* **[新增]** 下载耗时统计：完成总结中显示总耗时（成功/失败/跳过/耗时同行展示）。
* **[新增]** 日志右键菜单：日志区支持「复制选中」与「复制全部日志」。
* **[新增]** 链接输入框右键菜单：支持「剪切/复制/粘贴」。
* **[改进]** 下载成功判定逻辑重写：改为检查文件实际落盘 + JPEG 魔数（`FF D8 FF`）校验，杜绝浏览器触发下载但实际未保存被误判为成功的情况；日志显示文件大小。
* **[改进]** UI 调整：移除「下载链接」「下载设置」「代理」「进度日志」标题前的图标，文字左对齐，更简洁。
* **[修复]** Book ID 含 `/` `:` 等字符时被识别为多层路径的问题，子文件夹命名统一替换为 `_`。
* **[修复]** 暂停状态下点击「重置」会弹出"下载进行中"提示的问题，现在暂停时点重置会先停止下载再重置。

### 2026.07.04

* **[改进]** 前端界面由 `web/` 中的资源构成，并由 `main.py` 启动本地 Web 服务并在内嵌窗口中显示。
* **[改进]** 原 `gui.py` 的核心功能已迁移到 `hathitrust_downloader/`，`main.py` 仅保留程序入口。

### 2026.05.12

* **[新增]** GUI 图形界面版本（`gui.py`），左右分栏布局，Mac 风格设计。
* **[新增]** 智能 URL 解析：粘贴阅读器链接、图像链接或纯 Book ID 均可自动提取书籍标识。
* **[新增]** 下载质量可选 300 PPI / 600 PPI。
* **[新增]** 代理开关：支持开启/关闭代理，可自定义代理地址。
* **[新增]** 暂停/继续功能：下载过程中可随时暂停，点击继续恢复下载。
* **[新增]** 重试机制：失败后自动重试，可配置重试次数与重试间隔。
* **[新增]** 以书籍 ID 自动创建子文件夹，下载页面保存至对应目录。
* **[新增]** 重置按钮：一键恢复所有设置为默认值。
* **[修复]** URL 模板路径错误（`/cgi/imgsrv/imgsrv/image` → `/cgi/imgsrv/image`）。
* **[修复]** 页面上下文丢失导致下载中断的问题，增加自动恢复逻辑。

### 2025.12.24

* **[修复]** 彻底解决了对同一张图片发起 **4 次重复下载请求** 的 Bug。

### 2025.09.07

* **[更新]** 采用模拟浏览器加载图片后，模拟"右键另存为"的逻辑。
* **[bug]** 存在对同张图片发起4次下载请求的bug。

## 功能特性

| 功能 | 说明 |
|------|------|
| URL 智能解析 | 支持阅读器链接、图像链接、纯 Book ID 三种输入方式 |
| 下载质量 | 300 PPI（默认）/ 600 PPI（高质量） |
| 批量下载 | 自定义页码范围，支持 1-10000 |
| 代理支持 | 可开启/关闭，自定义代理地址 |
| 暂停/继续 | 下载过程中随时暂停，恢复后继续 |
| 自动重试 | 失败后按配置次数和间隔自动重试 |
| 自动归档 | 以书籍 ID 创建子文件夹，页面图片保存其中 |
| 实时日志 | 深色终端风格日志，显示下载进度与统计 |

## 使用说明

### 环境准备

```bash
pip install DrissionPage img2pdf pywebview
```

### 图形界面

```bash
python main.py
```

操作流程：
1. 设置代理（可选，默认 `127.0.0.1:7897`）
2. 粘贴 HathiTrust 链接，点击「解析」提取 Book ID
3. 设置页码范围、下载质量、下载间隔
4. 点击「开始下载」

## 支持的链接格式

```
# 阅读器页面链接
https://babel.hathitrust.org/cgi/pt?id=keio.10812543530&seq=2 


```

## 文件结构

```
├── hathitrust_downloader/ # Python 后端模块
├── web/                  # HTML、CSS 与 JavaScript 前端资源
├── assets/               # 图标资源
├── main.py               # 程序兼容入口
├── run_browser.py        # 纯浏览器模式调试入口
├── build_optimized.bat   # 打包脚本
├── HANDOVER.md           # 开发与交接维护文档
├── README.md             # 说明文档
└── LICENSE
```

## 下载目录结构

```
<用户选择的目录>\
└── keio.10812543530\
    ├── seq0001.jpg
    ├── seq0002.jpg
    ├── seq0003.jpg
    └── ...
```
