"""
HathiTrust 批量下载工具 - GUI 版本
左右分栏布局：左侧设置面板 + 右侧日志与预览
"""

import customtkinter as ctk
from tkinter import filedialog, messagebox
import threading
import time
import os
import re
import contextlib
from urllib.parse import urlparse, parse_qs, urlencode


# ============================================================
# HathiTrust URL 解析与构造工具
# ============================================================

def parse_hathitrust_url(url: str) -> dict:
    parsed = urlparse(url)
    params = parse_qs(parsed.query)
    return {"book_id": params.get("id", [None])[0]}


def build_download_url(book_id: str, seq: int, size: str = "ppi:300",
                       fmt: str = "image/jpeg", attachment: int = 1) -> str:
    base = "https://babel.hathitrust.org/cgi/imgsrv/image"
    params = {
        "id": book_id,
        "attachment": attachment,
        "format": fmt,
        "size": size,
        "seq": seq,
    }
    return f"{base}?{urlencode(params)}"


def parse_input_to_config(user_input: str) -> dict:
    user_input = user_input.strip()
    if user_input.startswith("http"):
        info = parse_hathitrust_url(user_input)
        if info["book_id"]:
            return info
    if re.match(r'^[\w]+\.[\w]+$', user_input):
        return {"book_id": user_input}
    return {}


# ============================================================
# 主题配置
# ============================================================

ctk.set_appearance_mode("light")
ctk.set_default_color_theme("blue")

COLORS = {
    "bg": "#F5F5F7",
    "card": "#FFFFFF",
    "accent": "#007AFF",
    "accent_hover": "#0056CC",
    "accent_light": "#E8F1FF",
    "success": "#34C759",
    "warning": "#FF9500",
    "error": "#E8291E",
    "text_primary": "#1D1D1F",
    "text_secondary": "#86868B",
    "border": "#E5E5EA",
    "input_bg": "#F2F2F7",
    "progress_bg": "#E5E5EA",
    "log_bg": "#1E1E1E",
    "log_text": "#D4D4D4",
}


# ============================================================
# 自定义下拉菜单 (Material Design 3 风格)
# ============================================================

class StyledDropdown(ctk.CTkFrame):
    """
    白底 + 细灰边 + 大圆角的下拉菜单。
    展开时浮层显示候选项，选中项用淡蓝底 + 蓝色文字高亮。
    箭头在右侧：未展开为 ▼，展开为 ▲；带轻量高度展开动画。
    """

    _ITEM_H = 28      # 每项高度（与触发器高度一致）
    _PAD_Y = 0        # 浮层上下内边距
    _ANIM_STEP_MS = 12  # 动画步长 ms
    _ANIM_STEPS = 6   # 动画步数

    def __init__(self, master, values, variable: ctk.StringVar,
                 width: int = 110, height: int = 30,
                 command=None, justify: str = "center", **kwargs):  # 1. 增加 justify 参数，默认居中
        super().__init__(
            master,
            width=width, height=height,
            corner_radius=6,
            fg_color=COLORS["input_bg"],
            border_color=COLORS["border"],
            border_width=1,
            **kwargs,
        )
        self.pack_propagate(False)

        self._values = list(values)
        self._variable = variable
        self._command = command
        self._width = width        # 保存逻辑宽度，用于浮层定位
        self._popup = None
        self._is_open = False
        self._suppress_until = 0.0
        self._justify = justify  # 保存对齐方式

        # 内部布局：透明容器，留出边框和圆角空间
        inner = ctk.CTkFrame(self, fg_color="transparent")
        inner.pack(fill="both", expand=True, padx=4, pady=3)

        # 箭头容器：放在最右侧，并给右边距留出 4px，确保箭头不贴边
        ARROW_W = 14
        arrow_holder = ctk.CTkFrame(inner, fg_color="transparent", width=ARROW_W)
        arrow_holder.pack(side="right", fill="y", padx=(0, 4))
        arrow_holder.pack_propagate(False)

        # 箭头：Canvas 手画
        self._arrow_canvas = ctk.CTkCanvas(
            arrow_holder,
            width=ARROW_W, height=14,
            bg=COLORS["input_bg"], highlightthickness=0, bd=0,
        )
        self._arrow_canvas.place(relx=0.5, rely=0.5, anchor="center")
        self._draw_chevron(direction="down")

        # 值文字：完美居中或靠右
        # 如果是居中(center)，通过 padx=(18, 0) 来抵消右侧箭头占用的空间，实现视觉上的绝对居中
        text_padx = (18, 0) if justify == "center" else (6, 0)
        self._value_label = ctk.CTkLabel(
            inner, text=variable.get(),
            text_color=COLORS["text_primary"],
            font=ctk.CTkFont(size=12),  # 改为 12 码，与 CTkEntry 的字体大小完全一致
            anchor="center" if justify == "center" else "e",
        )
        self._value_label.pack(side="left", fill="both", expand=True, padx=text_padx)

        # 整个区域（含箭头）都可点击
        for w in (self, inner, arrow_holder, self._value_label, self._arrow_canvas):
            w.bind("<Button-1>", self._on_click)
            w.bind("<Enter>", self._on_enter)
            w.bind("<Leave>", self._on_leave)
            try:
                w.configure(cursor="hand2")
            except Exception:
                pass

        variable.trace_add("write", self._on_var_changed)

    # ------------------------------------------------------------
    # 鼠标交互
    # ------------------------------------------------------------

    def _on_enter(self, _event=None):
        if not self._is_open:
            self.configure(fg_color=COLORS["border"])
            self._arrow_canvas.configure(bg=COLORS["border"])

    def _on_leave(self, _event=None):
        if not self._is_open:
            self.configure(fg_color=COLORS["input_bg"])
            self._arrow_canvas.configure(bg=COLORS["input_bg"])

    def _on_click(self, _event=None):
        if time.time() < self._suppress_until:
            return
        if self._is_open:
            self._close_popup()
        else:
            self._open_popup()

    def _on_var_changed(self, *_args):
        self._value_label.configure(text=self._variable.get())

    def _draw_chevron(self, direction: str = "down"):
        """在 Canvas 上手绘雪佛龙箭头，确保大小与值文字（字号 11）协调。"""
        c = self._arrow_canvas
        c.delete("all")
        # canvas 尺寸为 18x14，雪佛龙跨 10x5
        cx = 9   # 中心 x
        if direction == "down":
            # 像 a.html: 从左上 -> 中下 -> 右上
            c.create_line(cx - 4, 5, cx, 9, cx + 4, 5,
                          fill=COLORS["text_secondary"],
                          width=2, capstyle="round", joinstyle="round")
        else:  # up
            c.create_line(cx - 4, 9, cx, 5, cx + 4, 9,
                          fill=COLORS["text_secondary"],
                          width=2, capstyle="round", joinstyle="round")

    # ------------------------------------------------------------
    # 浮层
    # ------------------------------------------------------------

    def _open_popup(self):
        self.update_idletasks()
        x = self.winfo_rootx()
        y = self.winfo_rooty() + self.winfo_height() + 4
        # 使用构造时指定的逻辑宽度，避免 DPI 缩放导致浮层变宽
        w = self._width
        target_h = len(self._values) * self._ITEM_H + self._PAD_Y * 2

        self._popup = ctk.CTkToplevel(self)
        self._popup.overrideredirect(True)
        # transient 绑定主窗口，让浮层不会跑到其他程序上面
        self._popup.transient(self.winfo_toplevel())
        # 锁定几何，防止子组件撑大
        self._popup.geometry(f"{w}x1+{x}+{y}")
        self._popup.configure(fg_color=COLORS["card"])
        self._popup.pack_propagate(False)

        # 主窗口失焦时自动关闭浮层
        self._focus_out_id = self.winfo_toplevel().bind(
            "<FocusOut>", lambda _e: self._close_popup_safe(), add="+"
        )

        container = ctk.CTkFrame(
            self._popup,
            fg_color=COLORS["card"],
            border_color=COLORS["border"],
            border_width=1,
            corner_radius=6,
        )
        container.pack(fill="both", expand=True, padx=0, pady=0)
        container.pack_propagate(False)

        current = self._variable.get()
        for val in self._values:
            is_selected = (val == current)
            item = ctk.CTkButton(
                container,
                text=val,
                anchor="center",
                width=1,
                height=self._ITEM_H,
                corner_radius=6,
                fg_color=COLORS["accent_light"] if is_selected else COLORS["card"],
                hover_color=COLORS["input_bg"] if not is_selected else COLORS["accent_light"],
                text_color=COLORS["accent"] if is_selected else COLORS["text_primary"],
                font=ctk.CTkFont(size=11, weight="bold" if is_selected else "normal"),
                command=lambda v=val: self._select(v),
            )
            item.pack(fill="x", padx=2, pady=1)

        self._is_open = True
        self._draw_chevron(direction="up")
        self.configure(fg_color=COLORS["input_bg"])  # hover 还原
        self._arrow_canvas.configure(bg=COLORS["input_bg"])

        # 点击外部关闭：监听全局点击
        self._global_click_id = self.winfo_toplevel().bind(
            "<Button-1>", self._on_global_click, add="+"
        )

        # 高度动画
        self._animate_to(w, x, y, target_h, current_h=1)

    def _animate_to(self, w, x, y, target_h, current_h):
        if self._popup is None or not self._popup.winfo_exists():
            return
        if current_h >= target_h:
            self._popup.geometry(f"{w}x{target_h}+{x}+{y}")
            return
        step = max(1, (target_h - 1) // self._ANIM_STEPS)
        new_h = min(current_h + step, target_h)
        self._popup.geometry(f"{w}x{new_h}+{x}+{y}")
        self.after(self._ANIM_STEP_MS,
                   lambda: self._animate_to(w, x, y, target_h, new_h))

    def _on_global_click(self, event):
        # 命中触发器：交由触发器自身的点击处理（不在这里关闭），
        # 同时设置抑制窗口防止"关闭后又被打开"。
        if self._popup is None or not self._popup.winfo_exists():
            return
        # 命中浮层内部：忽略
        try:
            popup_x = self._popup.winfo_rootx()
            popup_y = self._popup.winfo_rooty()
            popup_w = self._popup.winfo_width()
            popup_h = self._popup.winfo_height()
            if (popup_x <= event.x_root < popup_x + popup_w and
                    popup_y <= event.y_root < popup_y + popup_h):
                return
        except Exception:
            pass
        # 命中触发器：先抑制再关闭，避免触发器的 Button-1 再次开启
        try:
            t_x = self.winfo_rootx()
            t_y = self.winfo_rooty()
            t_w = self.winfo_width()
            t_h = self.winfo_height()
            if (t_x <= event.x_root < t_x + t_w and
                    t_y <= event.y_root < t_y + t_h):
                self._suppress_until = time.time() + 0.25
        except Exception:
            pass
        self._close_popup()

    def _close_popup(self):
        if self._popup is not None and self._popup.winfo_exists():
            self._popup.destroy()
        self._popup = None
        self._is_open = False
        self._draw_chevron(direction="down")
        # 解绑全局点击监听
        if hasattr(self, "_global_click_id") and self._global_click_id:
            try:
                self.winfo_toplevel().unbind("<Button-1>", self._global_click_id)
            except Exception:
                pass
            self._global_click_id = None
        # 解绑失焦监听
        if hasattr(self, "_focus_out_id") and self._focus_out_id:
            try:
                self.winfo_toplevel().unbind("<FocusOut>", self._focus_out_id)
            except Exception:
                pass
            self._focus_out_id = None

    def _close_popup_safe(self):
        """延迟关闭，避免在焦点切换到浮层自身子控件时误关"""
        if self._is_open:
            self.after(100, self._close_popup_check)

    def _close_popup_check(self):
        """检查焦点是否真正离开了应用，是则关闭"""
        if not self._is_open:
            return
        try:
            focus = self.focus_get()
            if focus is None:
                self._close_popup()
        except Exception:
            self._close_popup()

    def _select(self, value: str):
        self._variable.set(value)
        if self._command is not None:
            self._command(value)
        self._close_popup()


# ============================================================
# GUI 应用
# ============================================================

class HathiTrustApp(ctk.CTk):
    def __init__(self):
        super().__init__()

        self.title("HathiTrust Downloader")
        self.geometry("1060x560")
        self.minsize(900, 520)
        self.configure(fg_color=COLORS["bg"])

        self.is_downloading = False
        self.should_stop = False
        self.is_paused = False
        self._parsed_book_id = None  # 解析成功后才设置，下载前必须有值

        self._build_ui()

    def _build_ui(self):
        # 顶部标题栏
        self._build_titlebar()

        # 主体：左右分栏
        body = ctk.CTkFrame(self, fg_color="transparent")
        body.pack(fill="both", expand=True, padx=20, pady=(0, 20))
        body.grid_columnconfigure(0, weight=2)
        body.grid_columnconfigure(1, weight=3)
        body.grid_rowconfigure(0, weight=1)

        # 左侧面板
        self._build_left_panel(body)

        # 右侧面板
        self._build_right_panel(body)

    # ============================================================
    # 标题栏
    # ============================================================

    def _build_titlebar(self):
        bar = ctk.CTkFrame(self, fg_color="transparent", height=56)
        bar.pack(fill="x", padx=24, pady=(16, 10))
        bar.pack_propagate(False)

        ctk.CTkLabel(
            bar, text="HathiTrust Downloader",
            font=ctk.CTkFont(size=20, weight="bold"),
            text_color=COLORS["text_primary"]
        ).pack(side="left", anchor="w")

        ctk.CTkLabel(
            bar, text="v2.0.1",
            font=ctk.CTkFont(size=12),
            text_color=COLORS["text_secondary"]
        ).pack(side="left", padx=(10, 0), anchor="w")

    # ============================================================
    # 左侧设置面板
    # ============================================================

    def _build_left_panel(self, parent):
        left = ctk.CTkFrame(parent, fg_color="transparent")
        left.grid(row=0, column=0, sticky="nsew", padx=(0, 10))

        # 链接输入
        self._build_url_section(left)

        # 下载设置
        self._build_download_settings(left)

        # 代理设置
        self._build_proxy_section(left)

        # 操作按钮
        self._build_buttons(left)

    def _build_url_section(self, parent):
        card = self._card(parent, "下载链接")

        self._url_var = ctk.StringVar()
        self._url_var.trace_add("write", self._on_url_changed)

        # 输入框 + 解析按钮同一行
        url_row = ctk.CTkFrame(card, fg_color="transparent")
        url_row.pack(fill="x")

        self.url_entry = ctk.CTkEntry(
            url_row,
            textvariable=self._url_var,
            placeholder_text="粘贴链接或输入 Book ID",
            height=32, corner_radius=6,
            fg_color=COLORS["input_bg"],
            border_color=COLORS["border"], border_width=1,
            font=ctk.CTkFont(size=12)
        )
        self.url_entry.pack(side="left", fill="x", expand=True, padx=(0, 8))

        ctk.CTkButton(
            url_row, text="解析", width=52, height=32,
            corner_radius=6, font=ctk.CTkFont(size=12, weight="bold"),
            fg_color=COLORS["accent"], hover_color=COLORS["accent_hover"],
            command=self._parse_url
        ).pack(side="right")

        # 右键菜单：复制、粘贴、剪切
        self._add_context_menu(self.url_entry)

        # 解析状态标签（紧凑，仅成功时显示）
        self.book_id_label = ctk.CTkLabel(
            card, text="",
            font=ctk.CTkFont(size=10),
            text_color=COLORS["text_secondary"],
            height=14
        )
        self.book_id_label.pack(anchor="w", pady=(2, 0))

    def _build_download_settings(self, parent):
        card = self._card(parent, "下载设置")

        # 页码范围
        row1 = ctk.CTkFrame(card, fg_color="transparent")
        row1.pack(fill="x", pady=(0, 6))

        ctk.CTkLabel(row1, text="页码范围", font=ctk.CTkFont(size=12, weight="bold"),
                     text_color=COLORS["text_primary"]).pack(side="left")

        self.end_entry = ctk.CTkEntry(
            row1, placeholder_text="结束", width=66, height=28,
            corner_radius=6, fg_color=COLORS["input_bg"],
            border_color=COLORS["border"], border_width=1,
            font=ctk.CTkFont(size=12), justify="center"
        )
        self.end_entry.pack(side="right")

        ctk.CTkLabel(row1, text="—", font=ctk.CTkFont(size=13),
                     text_color=COLORS["text_secondary"]).pack(side="right", padx=5)

        self.start_entry = ctk.CTkEntry(
            row1, placeholder_text="起始", width=66, height=28,
            corner_radius=6, fg_color=COLORS["input_bg"],
            border_color=COLORS["border"], border_width=1,
            font=ctk.CTkFont(size=12), justify="center"
        )
        self.start_entry.pack(side="right")

        # 保存格式（放在 PPI 前面，因为选 PDF 时会禁用 PPI）
        row_fmt = ctk.CTkFrame(card, fg_color="transparent")
        row_fmt.pack(fill="x", pady=(0, 6))

        ctk.CTkLabel(row_fmt, text="保存格式", font=ctk.CTkFont(size=12, weight="bold"),
                     text_color=COLORS["text_primary"]).pack(side="left")

        self.format_var = ctk.StringVar(value="JPG")
        self.format_var.trace_add("write", self._on_format_changed)
        StyledDropdown(
            row_fmt, values=["JPG", "PNG", "PDF"],
            variable=self.format_var,
            width=80, height=28,
            justify="center"
        ).pack(side="right")

        # PPI 质量
        self.ppi_row = ctk.CTkFrame(card, fg_color="transparent")
        self.ppi_row.pack(fill="x", pady=(0, 6))

        self.ppi_label = ctk.CTkLabel(self.ppi_row, text="下载质量 (PPI)", font=ctk.CTkFont(size=12, weight="bold"),
                     text_color=COLORS["text_primary"])
        self.ppi_label.pack(side="left")

        self.quality_var = ctk.StringVar(value="300")
        self.ppi_dropdown = StyledDropdown(
            self.ppi_row, values=["300", "600"],
            variable=self.quality_var,
            width=72, height=28,
            justify="center"
        )
        self.ppi_dropdown.pack(side="right")

        # 下载间隔
        row4 = ctk.CTkFrame(card, fg_color="transparent")
        row4.pack(fill="x", pady=(0, 6))

        ctk.CTkLabel(row4, text="下载间隔 (秒)", font=ctk.CTkFont(size=12, weight="bold"),
                     text_color=COLORS["text_primary"]).pack(side="left")

        self.interval_entry = ctk.CTkEntry(
            row4, width=56, height=28,
            corner_radius=6, fg_color=COLORS["input_bg"],
            border_color=COLORS["border"], border_width=1,
            font=ctk.CTkFont(size=12), justify="center"
        )
        self.interval_entry.insert(0, "3")
        self.interval_entry.pack(side="right")

        # 重试设置: 次数 + 间隔
        row5 = ctk.CTkFrame(card, fg_color="transparent")
        row5.pack(fill="x", pady=(0, 6))

        ctk.CTkLabel(row5, text="重试设置 (次/秒)", font=ctk.CTkFont(size=12, weight="bold"),
                     text_color=COLORS["text_primary"]).pack(side="left")

        self.retry_interval_entry = ctk.CTkEntry(
            row5, width=56, height=28,
            corner_radius=6, fg_color=COLORS["input_bg"],
            border_color=COLORS["border"], border_width=1,
            font=ctk.CTkFont(size=12), justify="center"
        )
        self.retry_interval_entry.insert(0, "5")
        self.retry_interval_entry.pack(side="right")

        self.retry_count_entry = ctk.CTkEntry(
            row5, width=56, height=28,
            corner_radius=6, fg_color=COLORS["input_bg"],
            border_color=COLORS["border"], border_width=1,
            font=ctk.CTkFont(size=12), justify="center"
        )
        self.retry_count_entry.insert(0, "3")
        self.retry_count_entry.pack(side="right", padx=(0, 6))

        # 保存目录
        row3 = ctk.CTkFrame(card, fg_color="transparent")
        row3.pack(fill="x", pady=(0, 2))

        ctk.CTkLabel(row3, text="保存目录", font=ctk.CTkFont(size=12, weight="bold"),
                     text_color=COLORS["text_primary"]).pack(side="left")

        # 目录输入框 + 文件夹图标在同一行
        dir_row = ctk.CTkFrame(card, fg_color="transparent")
        dir_row.pack(fill="x")

        self.save_dir_var = ctk.StringVar(value="")
        self.save_dir_entry = ctk.CTkEntry(
            dir_row, textvariable=self.save_dir_var,
            placeholder_text="点击 📁 选择保存目录",
            height=28, corner_radius=6,
            fg_color=COLORS["input_bg"],
            border_color=COLORS["border"], border_width=1,
            font=ctk.CTkFont(size=11)
        )
        self.save_dir_entry.pack(side="left", fill="x", expand=True, padx=(0, 6))

        ctk.CTkButton(
            dir_row, text="📁", width=28, height=28,
            corner_radius=5, fg_color=COLORS["input_bg"],
            hover_color=COLORS["border"],
            text_color=COLORS["text_primary"],
            font=ctk.CTkFont(size=12),
            command=self._browse_folder
        ).pack(side="right")

    def _build_proxy_section(self, parent):
        card = self._card(parent, "代理")

        # 第一行: 标签 + 切换按钮 (右对齐，与"解析"按钮风格一致)
        row1 = ctk.CTkFrame(card, fg_color="transparent")
        row1.pack(fill="x", pady=(0, 6))

        ctk.CTkLabel(row1, text="启用代理", font=ctk.CTkFont(size=12, weight="bold"),
                     text_color=COLORS["text_primary"]).pack(side="left")

        self.proxy_enabled = True
        self.proxy_toggle_btn = ctk.CTkButton(
            row1, text="已开启", width=52, height=26,
            corner_radius=6, font=ctk.CTkFont(size=11, weight="bold"),
            fg_color=COLORS["accent"], hover_color=COLORS["accent_hover"],
            text_color="white",
            command=self._toggle_proxy
        )
        self.proxy_toggle_btn.pack(side="right")

        # 第二行: 代理地址输入框
        self.proxy_entry = ctk.CTkEntry(
            card, placeholder_text="127.0.0.1:7897",
            height=28, corner_radius=6,
            fg_color=COLORS["input_bg"],
            border_color=COLORS["border"], border_width=1,
            font=ctk.CTkFont(size=11)
        )
        self.proxy_entry.insert(0, "127.0.0.1:7897")
        self.proxy_entry.pack(fill="x")

    def _build_buttons(self, parent):
        frame = ctk.CTkFrame(parent, fg_color="transparent")
        frame.pack(fill="x", pady=(4, 0))

        # 开始 + 暂停 + 重置 并排
        btn_row = ctk.CTkFrame(frame, fg_color="transparent")
        btn_row.pack(fill="x")

        self.start_btn = ctk.CTkButton(
            btn_row, text="▶  开始下载", height=38,
            corner_radius=9,
            fg_color=COLORS["accent"],
            hover_color=COLORS["accent_hover"],
            font=ctk.CTkFont(size=13, weight="bold"),
            command=self._start_download
        )
        self.start_btn.pack(side="left", fill="x", expand=True, padx=(0, 6))

        self.pause_btn = ctk.CTkButton(
            btn_row, text="暂停", height=38, width=80,
            corner_radius=9,
            fg_color=COLORS["input_bg"],
            hover_color=COLORS["border"],
            text_color=COLORS["text_primary"],
            font=ctk.CTkFont(size=12),
            border_width=1,
            border_color=COLORS["border"],
            state="disabled",
            command=self._toggle_pause
        )
        self.pause_btn.pack(side="left", padx=(0, 6))

        self.reset_btn = ctk.CTkButton(
            btn_row, text="重置", height=38, width=80,
            corner_radius=9,
            fg_color=COLORS["input_bg"],
            hover_color=COLORS["border"],
            text_color=COLORS["text_primary"],
            font=ctk.CTkFont(size=12),
            border_width=1,
            border_color=COLORS["border"],
            command=self._reset_defaults
        )
        self.reset_btn.pack(side="right")

    # ============================================================
    # 右侧日志面板
    # ============================================================

    def _build_right_panel(self, parent):
        right = ctk.CTkFrame(
            parent, fg_color=COLORS["card"],
            corner_radius=14, border_width=1,
            border_color=COLORS["border"]
        )
        right.grid(row=0, column=1, sticky="nsew", padx=(10, 0))

        # 内部容器
        inner = ctk.CTkFrame(right, fg_color="transparent")
        inner.pack(fill="both", expand=True, padx=16, pady=16)

        # 标题 + 进度
        header = ctk.CTkFrame(inner, fg_color="transparent")
        header.pack(fill="x", pady=(0, 10))

        ctk.CTkLabel(
            header, text="进度日志",
            font=ctk.CTkFont(size=14, weight="bold"),
            text_color=COLORS["text_primary"]
        ).pack(side="left")

        self.progress_label = ctk.CTkLabel(
            header, text="就绪",
            font=ctk.CTkFont(size=11),
            text_color=COLORS["text_secondary"]
        )
        self.progress_label.pack(side="right")

        # 进度条
        self.progress_bar = ctk.CTkProgressBar(
            inner, height=5, corner_radius=3,
            fg_color=COLORS["progress_bg"],
            progress_color=COLORS["accent"]
        )
        self.progress_bar.pack(fill="x", pady=(0, 12))
        self.progress_bar.set(0)

        # URL 模板预览
        self.url_preview_label = ctk.CTkLabel(
            inner, text="URL 模板将在开始下载后显示",
            font=ctk.CTkFont(family="Consolas", size=10),
            text_color=COLORS["text_secondary"],
            wraplength=450, justify="left"
        )
        self.url_preview_label.pack(anchor="w", pady=(0, 8))

        # 日志区域 (深色终端风格)
        self.log_text = ctk.CTkTextbox(
            inner, corner_radius=10,
            fg_color=COLORS["log_bg"],
            border_color="#333333",
            border_width=1,
            font=ctk.CTkFont(family="Consolas", size=11),
            text_color=COLORS["log_text"]
        )
        self.log_text.pack(fill="both", expand=True)

        # 日志右键菜单：复制全部 / 复制选中
        self._add_log_context_menu(self.log_text)

        # 统计栏
        stats = ctk.CTkFrame(inner, fg_color="transparent", height=28)
        stats.pack(fill="x", pady=(8, 0))

        self.stats_label = ctk.CTkLabel(
            stats, text="已下载: 0  |  失败: 0  |  跳过: 0",
            font=ctk.CTkFont(size=11),
            text_color=COLORS["text_secondary"]
        )
        self.stats_label.pack(side="left")

        self.clear_btn = ctk.CTkButton(
            stats, text="清空日志", height=26, width=80,
            corner_radius=6,
            fg_color=COLORS["input_bg"],
            hover_color=COLORS["border"],
            text_color=COLORS["text_primary"],
            font=ctk.CTkFont(size=11),
            command=self._clear_log
        )
        self.clear_btn.pack(side="right")

    # ============================================================
    # 辅助方法
    # ============================================================

    def _card(self, parent, title: str) -> ctk.CTkFrame:
        card = ctk.CTkFrame(
            parent, fg_color=COLORS["card"],
            corner_radius=12, border_width=1,
            border_color=COLORS["border"]
        )
        card.pack(fill="x", pady=(0, 8))

        inner = ctk.CTkFrame(card, fg_color="transparent")
        inner.pack(fill="both", expand=True, padx=12, pady=10)

        ctk.CTkLabel(
            inner, text=title,
            font=ctk.CTkFont(size=12, weight="bold"),
            text_color=COLORS["text_primary"]
        ).pack(anchor="w", pady=(0, 6))

        return inner

    def _add_context_menu(self, entry_widget):
        """为输入框添加右键菜单（复制、粘贴、剪切）"""
        import tkinter as tk

        menu = tk.Menu(self, tearoff=0)
        menu.add_command(label="剪切", command=lambda: self._ctx_cut(entry_widget))
        menu.add_command(label="复制", command=lambda: self._ctx_copy(entry_widget))
        menu.add_command(label="粘贴", command=lambda: self._ctx_paste(entry_widget))

        def show_menu(event):
            menu.tk_popup(event.x_root, event.y_root)

        # 绑定到内部的 tkinter Entry 组件
        entry_widget.bind("<Button-3>", show_menu)

    def _ctx_cut(self, entry_widget):
        try:
            if entry_widget.selection_get():
                self.clipboard_clear()
                self.clipboard_append(entry_widget.selection_get())
                entry_widget.delete("sel.first", "sel.last")
        except Exception:
            pass

    def _ctx_copy(self, entry_widget):
        try:
            if entry_widget.selection_get():
                self.clipboard_clear()
                self.clipboard_append(entry_widget.selection_get())
        except Exception:
            pass

    def _ctx_paste(self, entry_widget):
        try:
            text = self.clipboard_get()
            try:
                entry_widget.delete("sel.first", "sel.last")
            except Exception:
                pass
            entry_widget.insert("insert", text)
        except Exception:
            pass

    def _format_elapsed(self, seconds: float) -> str:
        """将秒数格式化为可读的时间字符串"""
        seconds = int(seconds)
        if seconds < 60:
            return f"{seconds}秒"
        elif seconds < 3600:
            m, s = divmod(seconds, 60)
            return f"{m}分{s}秒"
        else:
            h, remainder = divmod(seconds, 3600)
            m, s = divmod(remainder, 60)
            return f"{h}时{m}分{s}秒"

    def _test_proxy(self, proxy: str, timeout: float = 5.0):

        import urllib.request
        import urllib.error
        import socket

        proxy_url = f"http://{proxy}"
        proxy_handler = urllib.request.ProxyHandler({
            "http": proxy_url,
            "https": proxy_url,
        })
        opener = urllib.request.build_opener(proxy_handler)

        target = "https://www.google.com/generate_204"
        start = time.time()
        try:
            req = urllib.request.Request(target, headers={"User-Agent": "Mozilla/5.0"})
            with opener.open(req, timeout=timeout) as resp:
                elapsed_ms = int((time.time() - start) * 1000)
                if resp.status == 204:
                    return True, f"延迟 {elapsed_ms}ms"
                return False, f"目标返回状态码 {resp.status}"
        except urllib.error.URLError as e:
            reason = getattr(e, "reason", e)
            return False, f"连接失败: {reason}"
        except socket.timeout:
            return False, f"超时 (>{timeout}s)"
        except Exception as e:
            return False, f"{type(e).__name__}: {e}"

    def _find_browser(self) -> str:
        """返回 Chrome/Edge 路径；Chrome 优先，Edge 兜底。"""
        candidates = (
            r"C:\Program Files\Google\Chrome\Application\chrome.exe",
            r"C:\Program Files (x86)\Google\Chrome\Application\chrome.exe",
            os.path.expandvars(r"%LOCALAPPDATA%\Google\Chrome\Application\chrome.exe"),
            r"C:\Program Files\Microsoft\Edge\Application\msedge.exe",
            os.path.expandvars(r"%LOCALAPPDATA%\Microsoft\Edge\Application\msedge.exe"),
        )
        for path in candidates:
            if os.path.isfile(path):
                return path
        try:
            import winreg
            keys = (r"SOFTWARE\Microsoft\Windows\CurrentVersion\App Paths\chrome.exe",
                    r"SOFTWARE\Microsoft\Windows\CurrentVersion\App Paths\msedge.exe")
            for hive in (winreg.HKEY_CURRENT_USER, winreg.HKEY_LOCAL_MACHINE):
                for key in keys:
                    with contextlib.suppress(OSError):
                        with winreg.OpenKey(hive, key) as k:
                            path = winreg.QueryValueEx(k, "")[0]
                            if os.path.isfile(path):
                                return path
        except ImportError:
            pass
        return ""

    def _add_log_context_menu(self, textbox):
        """为日志文本框添加右键菜单（复制选中、复制全部）"""
        import tkinter as tk

        menu = tk.Menu(self, tearoff=0)
        menu.add_command(label="复制选中", command=lambda: self._log_copy_selection(textbox))
        menu.add_command(label="复制全部日志", command=lambda: self._log_copy_all(textbox))

        def show_menu(event):
            menu.tk_popup(event.x_root, event.y_root)

        textbox.bind("<Button-3>", show_menu)

    def _log_copy_selection(self, textbox):
        try:
            text = textbox.get("sel.first", "sel.last")
            if text:
                self.clipboard_clear()
                self.clipboard_append(text)
        except Exception:
            pass

    def _log_copy_all(self, textbox):
        text = textbox.get("1.0", "end").strip()
        if text:
            self.clipboard_clear()
            self.clipboard_append(text)

    def _toggle_proxy(self):
        self.proxy_enabled = not self.proxy_enabled
        if self.proxy_enabled:
            self.proxy_toggle_btn.configure(
                text="已开启",
                fg_color=COLORS["accent"],
                hover_color=COLORS["accent_hover"],
                text_color="white"
            )
            self.proxy_entry.configure(state="normal")
        else:
            self.proxy_toggle_btn.configure(
                text="已关闭",
                fg_color=COLORS["input_bg"],
                hover_color=COLORS["border"],
                text_color=COLORS["text_secondary"]
            )
            self.proxy_entry.configure(state="disabled")

    def _browse_folder(self):
        folder = filedialog.askdirectory()
        if folder:
            self.save_dir_var.set(folder)

    def _on_url_changed(self, *_args):
        """URL 输入框内容变化时，清除已解析状态，强制用户重新点击解析"""
        self._parsed_book_id = None
        self.book_id_label.configure(text="", text_color=COLORS["text_secondary"])

    def _on_format_changed(self, *_args):
        """保存格式变化时的回调（PDF 模式下仍然下载 JPG 再转换，PPI 始终有效）"""
        pass

    def _parse_url(self):
        user_input = self.url_entry.get().strip()
        if not user_input:
            self._parsed_book_id = None
            self.book_id_label.configure(text="", text_color=COLORS["text_secondary"])
            messagebox.showwarning("提示", "请先输入链接或 Book ID")
            return
        config = parse_input_to_config(user_input)
        if config and config.get("book_id"):
            self._parsed_book_id = config["book_id"]
            self.book_id_label.configure(
                text=f"✅ {config['book_id']}", text_color=COLORS["success"])
        else:
            self._parsed_book_id = None
            self.book_id_label.configure(text="", text_color=COLORS["text_secondary"])
            messagebox.showerror("解析失败", "无法从输入中提取 Book ID，请检查链接格式")

    def _clear_log(self):
        self.log_text.delete("1.0", "end")
        self.stats_label.configure(text="已下载: 0  |  失败: 0  |  跳过: 0")
        self.progress_bar.set(0)
        self.progress_label.configure(text="就绪")

    def _log(self, message: str):
        self.after(0, lambda: self._append_log(message))

    def _append_log(self, message: str):
        self.log_text.insert("end", message + "\n")
        self.log_text.see("end")

    def _update_progress(self, value: float):
        self.after(0, lambda: self.progress_bar.set(value))

    def _update_progress_label(self, text: str):
        self.after(0, lambda: self.progress_label.configure(text=text))

    def _update_stats(self, downloaded: int, failed: int, skipped: int):
        self.after(0, lambda: self.stats_label.configure(
            text=f"已下载: {downloaded}  |  失败: {failed}  |  跳过: {skipped}"))

    def _update_url_preview(self, text: str):
        self.after(0, lambda: self.url_preview_label.configure(text=text))

    # ============================================================
    # 输入验证
    # ============================================================

    def _validate_inputs(self) -> dict | None:
        # 必须先点击「解析」按钮成功提取 Book ID
        if not self._parsed_book_id:
            messagebox.showerror("错误", "请先点击「解析」按钮提取 Book ID")
            return None

        start_text = self.start_entry.get().strip()
        end_text = self.end_entry.get().strip()
        if not start_text or not end_text:
            messagebox.showerror("错误", "请输入起始和结束页码")
            return None

        try:
            start_seq = int(start_text.replace(",", ""))
            end_seq = int(end_text.replace(",", ""))
        except ValueError:
            messagebox.showerror("错误", "页码必须为数字")
            return None

        if start_seq > end_seq:
            messagebox.showerror("错误", "起始页码不能大于结束页码")
            return None

        ppi = self.quality_var.get()
        size = f"ppi:{ppi}"

        # 保存格式：pdf 模式下仍以 JPG 下载图片，最后转换为 PDF
        save_format = self.format_var.get().lower()  # jpg / png / pdf
        if save_format == "pdf":
            request_fmt = "image/jpeg"
        else:
            fmt_map = {"jpg": "image/jpeg", "png": "image/png"}
            request_fmt = fmt_map.get(save_format, "image/jpeg")

        proxy = None
        if self.proxy_enabled:
            proxy = self.proxy_entry.get().strip() or "127.0.0.1:7897"

        save_dir = self.save_dir_var.get().strip()
        if not save_dir:
            messagebox.showerror("错误", "请选择保存目录")
            return None

        try:
            interval = float(self.interval_entry.get().strip() or "3")
        except ValueError:
            interval = 3.0

        try:
            retry_count = int(self.retry_count_entry.get().strip() or "3")
        except ValueError:
            retry_count = 3

        try:
            retry_interval = float(self.retry_interval_entry.get().strip() or "5")
        except ValueError:
            retry_interval = 5.0

        return {
            "book_id": self._parsed_book_id,
            "start_seq": start_seq,
            "end_seq": end_seq,
            "size": size,
            "proxy": proxy,
            "save_dir": save_dir,
            "interval": interval,
            "retry_count": retry_count,
            "retry_interval": retry_interval,
            "save_format": save_format,
            "request_fmt": request_fmt,
        }

    # ============================================================
    # 下载逻辑
    # ============================================================

    def _start_download(self):
        params = self._validate_inputs()
        if not params:
            return

        self.is_downloading = True
        self.should_stop = False
        self.is_paused = False
        self.start_btn.configure(state="disabled")
        self.pause_btn.configure(state="normal", text="暂停",
                                 fg_color=COLORS["input_bg"],
                                 hover_color=COLORS["border"],
                                 text_color=COLORS["text_primary"])
        self.log_text.delete("1.0", "end")
        self.progress_bar.set(0)

        thread = threading.Thread(target=self._download_worker, args=(params,), daemon=True)
        thread.start()

    def _toggle_pause(self):
        """暂停/继续切换 - 类似音乐播放键"""
        self.is_paused = not self.is_paused
        if self.is_paused:
            self.pause_btn.configure(
                text="继续",
                fg_color=COLORS["accent"],
                hover_color=COLORS["accent_hover"],
                text_color="#FFFFFF"
            )
            self._update_progress_label("已暂停")
            self._log("已暂停")
        else:
            self.pause_btn.configure(
                text="暂停",
                fg_color=COLORS["input_bg"],
                hover_color=COLORS["border"],
                text_color=COLORS["text_primary"]
            )
            self._log("继续下载")

    def _reset_defaults(self):
        """恢复所有设置为默认值"""
        # 正在下载且未暂停时，提示用户先暂停或等待完成
        if self.is_downloading and not self.is_paused:
            messagebox.showwarning("提示", "下载进行中，请先暂停后再重置")
            return

        # 暂停状态下点击重置，先停止下载线程
        if self.is_downloading and self.is_paused:
            self.should_stop = True
            self.is_paused = False  # 解除暂停让线程能跳出等待循环并退出
            self._log("⏹ 用户重置，已停止下载")

        # 链接相关
        self.url_entry.delete(0, "end")
        self._parsed_book_id = None
        self.book_id_label.configure(text="", text_color=COLORS["text_secondary"])

        # 下载设置
        self.start_entry.delete(0, "end")
        self.end_entry.delete(0, "end")
        self.quality_var.set("300")
        self.format_var.set("JPG")
        self.interval_entry.delete(0, "end")
        self.interval_entry.insert(0, "3")
        self.retry_count_entry.delete(0, "end")
        self.retry_count_entry.insert(0, "3")
        self.retry_interval_entry.delete(0, "end")
        self.retry_interval_entry.insert(0, "5")
        self.save_dir_var.set("")

        # 代理
        if not self.proxy_enabled:
            self._toggle_proxy()
        self.proxy_entry.configure(state="normal")
        self.proxy_entry.delete(0, "end")
        self.proxy_entry.insert(0, "127.0.0.1:7897")

        # 日志与进度
        self._clear_log()
        self.url_preview_label.configure(
            text="URL 模板将在开始下载后显示",
            text_color=COLORS["text_secondary"]
        )

    def _download_image_via_browser(self, page, url: str, filepath: str,
                                    timeout: float = 60.0, save_format: str = "jpg"):
        """
        通过浏览器会话读取图片字节，再由 Python 写入文件。

        这不是触发 Chrome 下载，不受下载栏/自动下载策略影响。
        返回 (success, message, size_bytes)。
        """
        import base64

        tmp_path = filepath + ".part"
        js = """
        const url = arguments[0];
        return (async () => {
            try {
                const r = await fetch(url, {credentials: 'include', cache: 'no-store'});
                if (!r.ok) return {ok: false, msg: 'HTTP ' + r.status};
                const blob = await r.blob();
                const dataUrl = await new Promise((resolve, reject) => {
                    const reader = new FileReader();
                    reader.onload = () => resolve(reader.result);
                    reader.onerror = () => reject(reader.error || new Error('FileReader failed'));
                    reader.readAsDataURL(blob);
                });
                return {
                    ok: true,
                    type: blob.type || '',
                    size: blob.size || 0,
                    data: String(dataUrl).split(',', 2)[1] || ''
                };
            } catch (e) {
                return {ok: false, msg: e && e.message ? e.message : String(e)};
            }
        })();
        """

        try:
            result = page.run_js(js, url, timeout=timeout)
            if not isinstance(result, dict) or not result.get("ok"):
                return False, (result or {}).get("msg", "浏览器未返回图片数据"), 0

            data = base64.b64decode(result.get("data") or "", validate=True)
            if not data:
                return False, "浏览器返回空数据", 0

            # 根据格式验证数据头
            if save_format == "jpg" and data[:3] != b'\xff\xd8\xff':
                return False, f"非 JPEG 数据 ({len(data)} 字节, {result.get('type')})", 0
            elif save_format == "png" and data[:8] != b'\x89PNG\r\n\x1a\n':
                return False, f"非 PNG 数据 ({len(data)} 字节, {result.get('type')})", 0

            with open(tmp_path, "wb") as f:
                f.write(data)
            os.replace(tmp_path, filepath)
            return True, "ok", len(data)

        except Exception as e:
            return False, f"{type(e).__name__}: {e}", 0
        finally:
            if os.path.exists(tmp_path):
                with contextlib.suppress(OSError):
                    os.remove(tmp_path)

    def _images_to_pdf(self, folder: str, start_seq: int, end_seq: int, output_path: str):
        """将文件夹中的 JPG 图片按页码顺序合并为一个 PDF 文件"""
        import img2pdf

        image_files = []
        for seq in range(start_seq, end_seq + 1):
            img_path = os.path.join(folder, f"seq{seq:04d}.jpg")
            if os.path.exists(img_path) and os.path.getsize(img_path) > 0:
                image_files.append(img_path)

        if not image_files:
            raise RuntimeError("没有可转换的有效图片文件")

        with open(output_path, "wb") as f:
            f.write(img2pdf.convert(image_files))

        # 转换成功后删除源图片文件
        for img_path in image_files:
            with contextlib.suppress(OSError):
                os.remove(img_path)

    def _download_worker(self, params: dict):
        downloaded = 0
        failed = 0
        skipped = 0
        start_time = time.time()

        try:
            book_id = params["book_id"]
            start_seq = params["start_seq"]
            end_seq = params["end_seq"]
            size = params["size"]
            proxy = params["proxy"]
            save_dir = params["save_dir"]
            interval = params["interval"]
            retry_interval = params["retry_interval"]
            retry_count = params["retry_count"]
            save_format = params["save_format"]
            request_fmt = params["request_fmt"]
            total = end_seq - start_seq + 1

            # 显示 URL 模板
            template_url = build_download_url(book_id, seq=1, size=size, fmt=request_fmt, attachment=0)
            self._update_url_preview(f"模板: {template_url.replace('seq=1', 'seq=%PAGE%')}")

            # 以书籍 ID 命名子文件夹（替换 Windows 不允许的字符）
            safe_book_id = re.sub(r'[\\/:*?"<>|]', '_', book_id)
            book_folder = os.path.join(save_dir, safe_book_id)

            # 检查路径是否被同名文件占用
            if os.path.exists(book_folder) and not os.path.isdir(book_folder):
                self._log(f"❌ 路径已被同名文件占用: {book_folder}")
                self._log("   请删除该文件或更换保存目录")
                self._update_progress_label("路径冲突")
                return

            try:
                os.makedirs(book_folder, exist_ok=True)
            except PermissionError:
                self._log(f"❌ 无权限创建目录: {book_folder}")
                self._log("   请检查目录是否可写，或更换保存目录")
                self._update_progress_label("权限不足")
                return
            except OSError as e:
                self._log(f"❌ 创建目录失败: {e}")
                self._update_progress_label("目录创建失败")
                return

            self._log(f"📖 Book ID: {book_id}")
            self._log(f"📁 保存至: {book_folder}")
            self._log(f"📄 范围: {start_seq} → {end_seq} (共 {total} 页)")
            self._log(f"🖼 格式: {save_format.upper()}  |  质量: {size}")
            self._log(f"🌐 代理: {proxy or '直连'}")
            self._log(f"⏱ 下载间隔: {interval}s  |  重试: {retry_count} 次 × {retry_interval}s")
            self._log("─" * 36)

            # 启用代理时，先测试代理是否可用
            if proxy:
                self._update_progress_label("测试代理连接...")
                self._log("🔍 正在测试代理连接...")
                ok, msg = self._test_proxy(proxy)
                if not ok:
                    self._log(f"❌ 代理测试失败: {msg}")
                    self._log("   请检查代理是否启动，或关闭代理使用直连")
                    self._update_progress_label("代理不可用")
                    return
                self._log(f"✅ 代理可用 ({msg})")

            self._update_progress_label("准备下载...")

            self._update_progress_label("启动浏览器...")

            page = None

            def ensure_browser_page():
                nonlocal page
                if page is not None:
                    # 验证现有 page 是否还活着
                    try:
                        page.url  # 简单属性访问测试连接
                        return page
                    except Exception:
                        # 浏览器已死，关闭并重建
                        try:
                            page.quit()
                        except Exception:
                            pass
                        page = None

                from DrissionPage import ChromiumPage, ChromiumOptions

                browser_path = self._find_browser()
                if not browser_path:
                    raise RuntimeError("未找到 Chrome 或 Edge 浏览器")
                self._log(f"🌐 启动浏览器: {browser_path}")

                # 使用独立的用户数据目录和端口，避免与用户正在使用的浏览器冲突
                import tempfile
                user_data_dir = os.path.join(tempfile.gettempdir(), "HathiTrust_browser_profile")
                os.makedirs(user_data_dir, exist_ok=True)

                options = ChromiumOptions()
                options.set_browser_path(browser_path)
                options.set_argument(f'--user-data-dir={user_data_dir}')
                options.set_local_port(19222)  # 固定调试端口，避免与默认 Chrome 冲突
                if proxy:
                    options.set_argument(f'--proxy-server=http://{proxy}')
                options.headless(False)
                options.set_pref("download.default_directory", book_folder)
                options.set_pref("download.prompt_for_download", False)

                page = ChromiumPage(options)

                # 访问 HathiTrust 首页建立同源上下文和 Cookie
                self._log("  ⏳ 正在初始化浏览器会话...")
                try:
                    page.get("https://babel.hathitrust.org/")
                    page.wait.doc_loaded(timeout=15)
                except Exception:
                    time.sleep(3)

                self._log("  ✓ 浏览器会话就绪")
                return page

            # 启动浏览器
            page = ensure_browser_page()

            for i, seq in enumerate(range(start_seq, end_seq + 1)):
                # 暂停检测 - 循环等待直到恢复或停止
                while self.is_paused and not self.should_stop:
                    time.sleep(0.3)

                if self.should_stop:
                    self._log("\n⏹ 用户停止")
                    break

                url = build_download_url(book_id, seq, size=size, fmt=request_fmt, attachment=0)
                # PDF 模式下先下载为 JPG，最后统一转换
                file_ext = "jpg" if save_format == "pdf" else save_format
                filename = f"seq{seq:04d}.{file_ext}"
                filepath = os.path.join(book_folder, filename)

                progress = (i + 1) / total
                self._update_progress(progress)
                self._update_progress_label(f"{i + 1}/{total} — {filename}")

                # 检查文件是否已存在且有效，若是则跳过
                if os.path.exists(filepath):
                    try:
                        existing_size = os.path.getsize(filepath)
                        if existing_size > 0:
                            with open(filepath, 'rb') as f:
                                header = f.read(8)
                            # 根据实际文件格式验证文件头
                            valid = False
                            if file_ext == "jpg" and header[:3] == b'\xff\xd8\xff':
                                valid = True
                            elif file_ext == "png" and header[:8] == b'\x89PNG\r\n\x1a\n':
                                valid = True
                            if valid:
                                self._log(f"  ⏭ {filename} 已存在 ({existing_size // 1024} KB)，跳过")
                                skipped += 1
                                self._update_stats(downloaded, failed, skipped)
                                time.sleep(0.1)
                                continue
                    except Exception:
                        pass  # 文件损坏或读取失败，重新下载

                success = False
                last_error = ""

                for attempt in range(retry_count + 1):
                    if self.should_stop:
                        break

                    # 删除旧文件（如果之前重试残留）
                    if os.path.exists(filepath):
                        try:
                            os.remove(filepath)
                        except Exception:
                            pass

                    try:
                        page = ensure_browser_page()
                        browser_ok, browser_msg, browser_size = self._download_image_via_browser(
                            page=page,
                            url=url,
                            filepath=filepath,
                            timeout=max(45.0, retry_interval + 30.0),
                            save_format=file_ext,
                        )
                    except Exception as ex:
                        last_error = f"上下文丢失: {ex}"
                        self._log(f"  ↻ 页面上下文丢失，恢复中...")
                        # 关闭死掉的浏览器，下次 ensure_browser_page 会重建
                        if page is not None:
                            try:
                                page.quit()
                            except Exception:
                                pass
                            page = None
                        if attempt < retry_count:
                            time.sleep(retry_interval)
                        continue

                    if browser_ok:
                        if attempt == 0:
                            self._log(f"  ✓ {filename} ({browser_size // 1024} KB)")
                        else:
                            self._log(f"  ✓ {filename} ({browser_size // 1024} KB, 第 {attempt + 1} 次成功)")
                        downloaded += 1
                        success = True
                        break
                    else:
                        last_error = browser_msg
                        if attempt < retry_count:
                            self._log(f"  ↻ {filename} 第 {attempt + 1} 次失败: {last_error}，{retry_interval}s 后重试")
                            time.sleep(retry_interval)

                if not success and not self.should_stop:
                    self._log(f"  ❌ {filename} 重试 {retry_count} 次后仍失败 ({last_error})")
                    failed += 1

                self._update_stats(downloaded, failed, skipped)
                # 间隔已经隐含在等待文件出现的过程中，仅短暂喘息
                time.sleep(0.5)

            if page is not None:
                page.quit()

            # PDF 模式：将下载的 JPG 图片转换为一个完整的 PDF
            if save_format == "pdf" and not self.should_stop:
                # 只有存在真正失败的页面时才跳过合成
                if failed > 0:
                    self._log(f"\n⚠ 存在 {failed} 页下载失败，不进行 PDF 合成")
                    self._log("   图片文件已保留在文件夹中，请检查后手动处理")
                elif downloaded > 0 or skipped > 0:
                    self._update_progress_label("生成 PDF...")
                    self._log("📑 正在将图片转换为 PDF...")
                    try:
                        merged_path = os.path.join(book_folder, f"{safe_book_id}.pdf")
                        self._images_to_pdf(book_folder, start_seq, end_seq, merged_path)
                        merged_size = os.path.getsize(merged_path)
                        self._log(f"✅ 已生成: {os.path.basename(merged_path)} ({merged_size // 1024} KB)")
                    except Exception as e:
                        self._log(f"⚠ PDF 生成失败: {e}")
                        self._log("   图片文件仍保留在文件夹中")

            elapsed = time.time() - start_time
            elapsed_str = self._format_elapsed(elapsed)

            if not self.should_stop:
                self._log(f"\n{'═' * 36}")
                self._log(f"✅ 完成! 成功 {downloaded}, 失败 {failed}, 跳过 {skipped}, 耗时 {elapsed_str}")
                self._update_progress_label("下载完成")
                self._update_progress(1.0)
            else:
                self._log(f"\n耗时 {elapsed_str}")
                self._update_progress_label("已停止")

        except Exception as e:
            self._log(f"\n❌ 错误: {str(e)}")
            self._update_progress_label("出错了")
        finally:
            self.is_downloading = False
            self.is_paused = False
            self.after(0, lambda: self.start_btn.configure(state="normal"))
            self.after(0, lambda: self.pause_btn.configure(
                state="disabled", text="暂停",
                fg_color=COLORS["input_bg"],
                hover_color=COLORS["border"],
                text_color=COLORS["text_primary"]))


# ============================================================
# 启动
# ============================================================

if __name__ == "__main__":
    app = HathiTrustApp()
    app.mainloop()
