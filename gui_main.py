"""
GUI Main - Match-3 Game Bot Interface
Giao diện GUI với đầy đủ chức năng cấu hình và điều khiển bot
"""

import tkinter as tk
from tkinter import ttk, messagebox, scrolledtext
import cv2
import numpy as np
from PIL import Image, ImageTk, ImageGrab
import yaml
import threading
import time
from pathlib import Path
import mss
import keyboard

from capture import ScreenCapture
from board_reader_color import BoardReaderColor
from logic import MatchThreeLogic
from evaluator import MoveEvaluator
from controller import MouseController
from turn_detector import TurnDetector
from game_state_manager import GameStateManager
from ui_detector import UIDetector


class RegionSelector:
    """Lớp để chọn vùng trên màn hình"""
    
    def __init__(self, callback, title="Chọn vùng"):
        self.callback = callback
        self.title = title
        self.start_x = None
        self.start_y = None
        self.end_x = None
        self.end_y = None
        self.selecting = False
        
    def select_region(self):
        """Tạo overlay để chọn vùng"""
        # Chụp toàn bộ màn hình
        with mss.mss() as sct:
            monitor = sct.monitors[0]  # Toàn bộ màn hình
            screenshot = sct.grab(monitor)
            img = Image.frombytes('RGB', screenshot.size, screenshot.rgb)
        
        # Tạo window overlay
        self.overlay = tk.Toplevel()
        self.overlay.title(self.title)
        self.overlay.attributes('-fullscreen', True)
        self.overlay.attributes('-alpha', 0.3)
        self.overlay.attributes('-topmost', True)
        
        # Canvas để vẽ
        self.canvas = tk.Canvas(self.overlay, cursor="cross", bg='black')
        self.canvas.pack(fill=tk.BOTH, expand=True)
        
        # Hiển thị hướng dẫn
        instruction = f"{self.title}\nKéo chuột để chọn vùng\nNhấn SPACE hoặc ENTER để xác nhận\nNhấn ESC để hủy"
        self.canvas.create_text(
            self.overlay.winfo_screenwidth() // 2, 50,
            text=instruction, fill='yellow', font=('Arial', 16, 'bold')
        )
        
        # Bind events
        self.canvas.bind('<ButtonPress-1>', self.on_mouse_down)
        self.canvas.bind('<B1-Motion>', self.on_mouse_drag)
        self.canvas.bind('<ButtonRelease-1>', self.on_mouse_up)
        self.overlay.bind('<space>', lambda e: self.confirm_selection())
        self.overlay.bind('<Return>', lambda e: self.confirm_selection())
        self.overlay.bind('<Escape>', lambda e: self.cancel_selection())
        
        self.rect = None
        self.text_label = None
        
    def on_mouse_down(self, event):
        self.start_x = event.x
        self.start_y = event.y
        self.selecting = True
        
    def on_mouse_drag(self, event):
        if self.selecting:
            # Xóa rectangle cũ
            if self.rect:
                self.canvas.delete(self.rect)
            if self.text_label:
                self.canvas.delete(self.text_label)
            
            # Vẽ rectangle mới
            self.end_x = event.x
            self.end_y = event.y
            self.rect = self.canvas.create_rectangle(
                self.start_x, self.start_y, self.end_x, self.end_y,
                outline='red', width=3
            )
            
            # Hiển thị kích thước
            width = abs(self.end_x - self.start_x)
            height = abs(self.end_y - self.start_y)
            text = f"{width} x {height}"
            self.text_label = self.canvas.create_text(
                (self.start_x + self.end_x) // 2,
                (self.start_y + self.end_y) // 2,
                text=text, fill='yellow', font=('Arial', 14, 'bold')
            )
    
    def on_mouse_up(self, event):
        self.end_x = event.x
        self.end_y = event.y
        self.selecting = False
        
    def confirm_selection(self):
        if self.start_x is not None and self.end_x is not None:
            # Đảm bảo tọa độ đúng (top-left, bottom-right)
            left = min(self.start_x, self.end_x)
            top = min(self.start_y, self.end_y)
            right = max(self.start_x, self.end_x)
            bottom = max(self.start_y, self.end_y)
            
            region = {
                'left': left,
                'top': top,
                'width': right - left,
                'height': bottom - top
            }
            
            self.overlay.destroy()
            self.callback(region)
        else:
            messagebox.showwarning("Cảnh báo", "Chưa chọn vùng!")
    
    def cancel_selection(self):
        self.overlay.destroy()


class PointSelector:
    """Lớp để chọn điểm trên màn hình"""
    
    def __init__(self, callback, title="Chọn vị trí"):
        self.callback = callback
        self.title = title
        
    def select_point(self):
        """Tạo overlay để chọn điểm"""
        # Chụp toàn bộ màn hình
        with mss.mss() as sct:
            monitor = sct.monitors[0]
            screenshot = sct.grab(monitor)
            img = Image.frombytes('RGB', screenshot.size, screenshot.rgb)
        
        # Tạo window overlay
        self.overlay = tk.Toplevel()
        self.overlay.title(self.title)
        self.overlay.attributes('-fullscreen', True)
        self.overlay.attributes('-alpha', 0.3)
        self.overlay.attributes('-topmost', True)
        
        # Canvas
        self.canvas = tk.Canvas(self.overlay, cursor="crosshair", bg='black')
        self.canvas.pack(fill=tk.BOTH, expand=True)
        
        # Hiển thị hướng dẫn
        instruction = f"{self.title}\nClick chuột để chọn vị trí\nNhấn SPACE hoặc ENTER để xác nhận\nNhấn ESC để hủy"
        self.canvas.create_text(
            self.overlay.winfo_screenwidth() // 2, 50,
            text=instruction, fill='yellow', font=('Arial', 16, 'bold')
        )
        
        # Bind events
        self.canvas.bind('<Button-1>', self.on_click)
        self.overlay.bind('<space>', lambda e: self.confirm_selection())
        self.overlay.bind('<Return>', lambda e: self.confirm_selection())
        self.overlay.bind('<Escape>', lambda e: self.cancel_selection())
        
        self.marker = None
        self.x = None
        self.y = None
        
    def on_click(self, event):
        self.x = event.x
        self.y = event.y
        
        # Xóa marker cũ
        if self.marker:
            self.canvas.delete(self.marker)
        
        # Vẽ marker mới
        size = 20
        self.marker = self.canvas.create_oval(
            self.x - size, self.y - size,
            self.x + size, self.y + size,
            outline='red', width=3
        )
        
        # Vẽ crosshair
        self.canvas.create_line(self.x - size*2, self.y, self.x + size*2, self.y, fill='red', width=2)
        self.canvas.create_line(self.x, self.y - size*2, self.x, self.y + size*2, fill='red', width=2)
        
        # Hiển thị tọa độ
        self.canvas.create_text(self.x, self.y - size*3, text=f"({self.x}, {self.y})", fill='yellow', font=('Arial', 12, 'bold'))
        
    def confirm_selection(self):
        if self.x is not None and self.y is not None:
            point = {'x': self.x, 'y': self.y}
            self.overlay.destroy()
            self.callback(point)
        else:
            messagebox.showwarning("Cảnh báo", "Chưa chọn vị trí!")
    
    def cancel_selection(self):
        self.overlay.destroy()


class GameBotGUI:
    """Giao diện chính của Game Bot"""

    # Thứ tự vòng lặp hệ pet cố định cho chế độ Đánh Tháp Tinh Anh
    TOWER_ELEMENT_ORDER = ['hoa', 'kim', 'tho', 'thuy', 'moc']
    TOWER_ELEMENT_LABELS = {'hoa': 'Hỏa', 'kim': 'Kim', 'tho': 'Thổ', 'thuy': 'Thủy', 'moc': 'Mộc'}
    VN_TO_ELEMENT_KEY = {v: k for k, v in TOWER_ELEMENT_LABELS.items()}
    TOWER_REGION_LABELS = {
        'tower_chonpet': 'Chọn Pet',
        'tower_hehoa': 'Hệ Hỏa',
        'tower_hekim': 'Hệ Kim',
        'tower_hetho': 'Hệ Thổ',
        'tower_hethuy': 'Hệ Thủy',
        'tower_hemoc': 'Hệ Mộc',
        'tower_chonpetitem': 'Pet Trong Danh Sách',
        'tower_batdau': 'Bắt Đầu (Tháp)',
        'tower_nhan': 'Nhận (Tháp)',
    }

    def __init__(self, root):
        self.root = root
        self.root.title("Match-3 Game Bot - Control Panel")
        self.root.geometry("1400x900")
        
        # Load config
        self.config_path = "config.yaml"
        self.config = self.load_config()
        
        # Bot components
        self.bot_thread = None
        self.bot_running = False
        self.bot_paused = False

        # Trạng thái chế độ Đánh Tháp Tinh Anh - khôi phục từ config nếu đã lưu trước đó
        tower_mode_cfg = self.config.get('tower_mode', {})
        self.tower_mode_active = bool(tower_mode_cfg.get('active', False))
        self.tower_start_element_key = tower_mode_cfg.get('start_element', 'hoa')
        if self.tower_start_element_key not in self.TOWER_ELEMENT_ORDER:
            self.tower_start_element_key = 'hoa'

        # Setup UI
        self.setup_ui()
        
        # Setup keyboard shortcuts
        keyboard.on_press_key('space', self.toggle_pause)
        
        self.log("Khởi động GUI thành công!")
        self.log("Nhấn SPACE để tạm dừng/tiếp tục bot")
        
        # Log cấu hình đã lưu
        if 'screen' in self.config:
            screen = self.config['screen']
            self.log(f"✓ Đã tải vùng Board: {screen.get('width', 0)}x{screen.get('height', 0)} tại ({screen.get('left', 0)}, {screen.get('top', 0)})")
        
        # Log button regions (click random)
        if 'button_regions' in self.config:
            button_regions = self.config['button_regions']
            if 'nhan' in button_regions:
                nhan = button_regions['nhan']
                self.log(f"✓ Vùng Nút Nhận: {nhan.get('width', 0)}x{nhan.get('height', 0)} tại ({nhan.get('left', 0)}, {nhan.get('top', 0)})")
            if 'chien' in button_regions:
                chien = button_regions['chien']
                self.log(f"✓ Vùng Nút Chiến: {chien.get('width', 0)}x{chien.get('height', 0)} tại ({chien.get('left', 0)}, {chien.get('top', 0)})")
            if 'batdau' in button_regions:
                batdau = button_regions['batdau']
                self.log(f"✓ Vùng Nút Bắt Đầu: {batdau.get('width', 0)}x{batdau.get('height', 0)} tại ({batdau.get('left', 0)}, {batdau.get('top', 0)})")
            if 'the_bai' in button_regions:
                the_bai = button_regions['the_bai']
                self.log(f"✓ Vùng Thẻ Bài: {the_bai.get('width', 0)}x{the_bai.get('height', 0)} tại ({the_bai.get('left', 0)}, {the_bai.get('top', 0)})")
        else:
            self.log("⚠️ Chưa config button_regions - Bấm nút 'Chọn Vùng Nút' để set")
        
        if 'button_positions' in self.config:
            buttons = self.config['button_positions']
            if 'chien' in buttons:
                self.log(f"✓ Đã tải nút Chiến tại: ({buttons['chien'].get('x', 0)}, {buttons['chien'].get('y', 0)})")
            if 'batdau' in buttons:
                self.log(f"✓ Đã tải nút Bắt Đầu tại: ({buttons['batdau'].get('x', 0)}, {buttons['batdau'].get('y', 0)})")
            if 'nhan' in buttons:
                self.log(f"✓ Đã tải nút Nhận tại: ({buttons['nhan'].get('x', 0)}, {buttons['nhan'].get('y', 0)})")
            if 'the_bai' in buttons:
                self.log(f"✓ Đã tải Thẻ Bài tại: ({buttons['the_bai'].get('x', 0)}, {buttons['the_bai'].get('y', 0)})")
        
    def load_config(self):
        """Load configuration"""
        try:
            with open(self.config_path, 'r', encoding='utf-8') as f:
                config = yaml.safe_load(f)
                return config if config else {}
        except:
            return {}
    
    def save_config(self):
        """Save configuration"""
        with open(self.config_path, 'w', encoding='utf-8') as f:
            yaml.dump(self.config, f, allow_unicode=True, default_flow_style=False)
        self.log("Đã lưu cấu hình vào config.yaml")
    
    def setup_ui(self):
        """Thiết lập giao diện"""
        # Main container
        main_frame = ttk.Frame(self.root, padding="10")
        main_frame.grid(row=0, column=0, sticky=(tk.W, tk.E, tk.N, tk.S))
        
        self.root.columnconfigure(0, weight=1)
        self.root.rowconfigure(0, weight=1)
        main_frame.columnconfigure(0, weight=1)
        main_frame.rowconfigure(3, weight=1)
        
        # ===== PHẦN 1: CHỌN VÙNG =====
        region_frame = ttk.LabelFrame(main_frame, text="1. Chọn Vùng Chụp", padding="10")
        region_frame.grid(row=0, column=0, sticky=(tk.W, tk.E), pady=5)
        
        ttk.Button(region_frame, text="Chọn Vùng Board", command=self.select_board_region, width=20).grid(row=0, column=0, padx=5, pady=3)
        ttk.Button(region_frame, text="Chọn Vùng Game", command=self.select_game_region, width=20).grid(row=0, column=1, padx=5, pady=3)
        ttk.Button(region_frame, text="Chọn Vùng Timer", command=self.select_timer_region, width=20).grid(row=0, column=2, padx=5, pady=3)
        ttk.Button(region_frame, text="Chọn Vùng Quét Nút Nhận", command=self.select_scan_region, width=20).grid(row=0, column=3, padx=5, pady=3)
        
        # ===== PHẦN 2: CHỌN VÙNG NÚT (REGION) =====
        button_frame = ttk.LabelFrame(main_frame, text="2. Chọn Vùng Nút (để Click Random)", padding="10")
        button_frame.grid(row=1, column=0, sticky=(tk.W, tk.E), pady=5)
        
        ttk.Button(button_frame, text="Vùng Nút Chiến", command=self.select_chien_region, width=20).grid(row=0, column=0, padx=5, pady=3)
        ttk.Button(button_frame, text="Vùng Nút Bắt Đầu", command=self.select_batdau_region, width=20).grid(row=0, column=1, padx=5, pady=3)
        ttk.Button(button_frame, text="Vùng Nút Nhận", command=self.select_nhan_region, width=20).grid(row=0, column=2, padx=5, pady=3)
        ttk.Button(button_frame, text="Vùng Thẻ Bài", command=self.select_thebai_region, width=20).grid(row=0, column=3, padx=5, pady=3)
        
        # ===== PHẦN 3: TEST & PREVIEW =====
        test_frame = ttk.LabelFrame(main_frame, text="3. Kiểm Tra & Xem Trước", padding="10")
        test_frame.grid(row=2, column=0, sticky=(tk.W, tk.E, tk.N, tk.S), pady=5)
        test_frame.columnconfigure(0, weight=1)
        test_frame.columnconfigure(1, weight=1)
        
        # Test Board
        board_test_frame = ttk.Frame(test_frame)
        board_test_frame.grid(row=0, column=0, sticky=(tk.W, tk.E, tk.N, tk.S), padx=5)
        
        ttk.Label(board_test_frame, text="Test Board Recognition", font=('Arial', 10, 'bold')).pack()
        ttk.Button(board_test_frame, text="Test Board", command=self.test_board).pack(pady=5)
        
        # Canvas cho board test
        board_canvas_frame = ttk.Frame(board_test_frame)
        board_canvas_frame.pack(fill=tk.BOTH, expand=True)
        
        ttk.Label(board_canvas_frame, text="Ảnh Gốc").grid(row=0, column=0)
        ttk.Label(board_canvas_frame, text="Kết Quả").grid(row=0, column=1)
        
        self.board_original_canvas = tk.Label(board_canvas_frame, bg='gray', width=30, height=20)
        self.board_original_canvas.grid(row=1, column=0, padx=2)
        
        self.board_result_canvas = tk.Label(board_canvas_frame, bg='gray', width=30, height=20)
        self.board_result_canvas.grid(row=1, column=1, padx=2)
        
        # Test Timer
        timer_test_frame = ttk.Frame(test_frame)
        timer_test_frame.grid(row=0, column=1, sticky=(tk.W, tk.E, tk.N, tk.S), padx=5)
        
        ttk.Label(timer_test_frame, text="Test Timer Detection", font=('Arial', 10, 'bold')).pack()
        ttk.Button(timer_test_frame, text="Test Timer", command=self.test_timer).pack(pady=5)
        
        # Canvas cho timer test
        timer_canvas_frame = ttk.Frame(timer_test_frame)
        timer_canvas_frame.pack(fill=tk.BOTH, expand=True)
        
        ttk.Label(timer_canvas_frame, text="Ảnh Gốc").grid(row=0, column=0)
        ttk.Label(timer_canvas_frame, text="Kết Quả").grid(row=0, column=1)
        
        self.timer_original_canvas = tk.Label(timer_canvas_frame, bg='gray', width=30, height=20)
        self.timer_original_canvas.grid(row=1, column=0, padx=2)
        
        self.timer_result_canvas = tk.Label(timer_canvas_frame, bg='gray', width=30, height=20)
        self.timer_result_canvas.grid(row=1, column=1, padx=2)
        
        # ===== PHẦN 4: ĐIỀU KHIỂN =====
        control_frame = ttk.LabelFrame(main_frame, text="4. Điều Khiển Bot", padding="10")
        control_frame.grid(row=3, column=0, sticky=(tk.W, tk.E), pady=5)
        
        self.start_button = ttk.Button(control_frame, text="▶ BẮT ĐẦU", command=self.start_bot, width=25)
        self.start_button.grid(row=0, column=0, padx=10, pady=5)
        
        self.stop_button = ttk.Button(control_frame, text="⬛ DỪNG HẲN", command=self.stop_bot, width=25, state=tk.DISABLED)
        self.stop_button.grid(row=0, column=1, padx=10, pady=5)
        
        self.status_label = ttk.Label(control_frame, text="Trạng thái: Chưa chạy", font=('Arial', 12, 'bold'))
        self.status_label.grid(row=0, column=2, padx=20)

        # ===== PHẦN 6: ĐÁNH THÁP TINH ANH =====
        tower_frame = ttk.LabelFrame(main_frame, text="6. Đánh Tháp Tinh Anh", padding="10")
        tower_frame.grid(row=4, column=0, sticky=(tk.W, tk.E), pady=5)

        ttk.Label(tower_frame, text="Vùng các nút (kéo chuột để chọn, giống Phần 2):").grid(
            row=0, column=0, columnspan=5, sticky=tk.W, pady=(0, 3)
        )

        ttk.Button(tower_frame, text="Vùng Chọn Pet", width=18,
                   command=lambda: self.select_tower_region('tower_chonpet')).grid(row=1, column=0, padx=3, pady=3)
        ttk.Button(tower_frame, text="Vùng Hệ Hỏa", width=18,
                   command=lambda: self.select_tower_region('tower_hehoa')).grid(row=1, column=1, padx=3, pady=3)
        ttk.Button(tower_frame, text="Vùng Hệ Kim", width=18,
                   command=lambda: self.select_tower_region('tower_hekim')).grid(row=1, column=2, padx=3, pady=3)
        ttk.Button(tower_frame, text="Vùng Hệ Thổ", width=18,
                   command=lambda: self.select_tower_region('tower_hetho')).grid(row=1, column=3, padx=3, pady=3)
        ttk.Button(tower_frame, text="Vùng Hệ Thủy", width=18,
                   command=lambda: self.select_tower_region('tower_hethuy')).grid(row=1, column=4, padx=3, pady=3)

        ttk.Button(tower_frame, text="Vùng Hệ Mộc", width=18,
                   command=lambda: self.select_tower_region('tower_hemoc')).grid(row=2, column=0, padx=3, pady=3)
        ttk.Button(tower_frame, text="Vùng Pet Trong DS", width=18,
                   command=lambda: self.select_tower_region('tower_chonpetitem')).grid(row=2, column=1, padx=3, pady=3)
        ttk.Button(tower_frame, text="Vùng Bắt Đầu (Tháp)", width=18,
                   command=lambda: self.select_tower_region('tower_batdau')).grid(row=2, column=2, padx=3, pady=3)
        ttk.Button(tower_frame, text="Vùng Nhận (Tháp)", width=18,
                   command=lambda: self.select_tower_region('tower_nhan')).grid(row=2, column=3, padx=3, pady=3)

        ttk.Label(tower_frame, text="Bắt đầu từ hệ:").grid(row=3, column=0, sticky=tk.E, pady=(10, 3))
        # Khôi phục hệ bắt đầu đã lưu lần trước (mặc định Hỏa nếu chưa từng lưu)
        self.tower_start_element = tk.StringVar(value=self.TOWER_ELEMENT_LABELS[self.tower_start_element_key])
        tower_element_combo = ttk.Combobox(
            tower_frame, textvariable=self.tower_start_element,
            values=["Hỏa", "Kim", "Thổ", "Thủy", "Mộc"], state="readonly", width=10
        )
        tower_element_combo.grid(row=3, column=1, sticky=tk.W, pady=(10, 3))
        tower_element_combo.bind('<<ComboboxSelected>>', self.on_tower_start_element_changed)

        # Khôi phục label/trạng thái nút chuyển chế độ theo config đã lưu
        mode_button_text = "↩ Quay Lại Chế Độ Thường" if self.tower_mode_active else "🗼 Chuyển Sang Chế Độ Đánh Tháp Tinh Anh"
        mode_status_text = "Chế độ: Đánh Tháp Tinh Anh" if self.tower_mode_active else "Chế độ: Thường"

        self.tower_mode_button = ttk.Button(
            tower_frame, text=mode_button_text, width=42,
            command=self.toggle_tower_mode
        )
        self.tower_mode_button.grid(row=3, column=2, columnspan=2, padx=10, pady=(10, 3))

        self.tower_status_label = ttk.Label(tower_frame, text=mode_status_text, font=('Arial', 10, 'bold'))
        self.tower_status_label.grid(row=3, column=4, padx=10, pady=(10, 3))

        # Nút Bắt Đầu/Dừng riêng ngay trong khung Tháp (đồng bộ với nút ở Mục 4)
        tower_control_frame = ttk.Frame(tower_frame)
        tower_control_frame.grid(row=4, column=0, columnspan=5, pady=(10, 0))

        self.tower_start_button = ttk.Button(
            tower_control_frame, text="▶ BẮT ĐẦU (Tháp)", command=self.start_bot, width=25
        )
        self.tower_start_button.grid(row=0, column=0, padx=10, pady=5)

        self.tower_stop_button = ttk.Button(
            tower_control_frame, text="⬛ DỪNG HẲN (Tháp)", command=self.stop_bot, width=25, state=tk.DISABLED
        )
        self.tower_stop_button.grid(row=0, column=1, padx=10, pady=5)

        # ===== PHẦN 5: LOG =====
        log_frame = ttk.LabelFrame(main_frame, text="5. Lịch Sử Hoạt Động", padding="5")
        log_frame.grid(row=5, column=0, sticky=(tk.W, tk.E, tk.N, tk.S), pady=5)
        main_frame.rowconfigure(5, weight=1)
        
        self.log_text = scrolledtext.ScrolledText(log_frame, height=10, wrap=tk.WORD, font=('Consolas', 9))
        self.log_text.pack(fill=tk.BOTH, expand=True)
        
        # Clear log button
        ttk.Button(log_frame, text="Xóa Log", command=self.clear_log).pack(pady=2)
    
    # ===== CHỌN VÙNG =====
    def select_board_region(self):
        self.log("Đang chọn vùng Board...")
        selector = RegionSelector(self.on_board_region_selected, "Chọn Vùng Board")
        selector.select_region()
    
    def on_board_region_selected(self, region):
        if 'screen' not in self.config:
            self.config['screen'] = {}
        self.config['screen'].update(region)
        self.save_config()
        self.log(f"✓ Đã chọn vùng Board: {region['width']}x{region['height']} tại ({region['left']}, {region['top']})")
    
    def select_game_region(self):
        self.log("Đang chọn vùng Game...")
        selector = RegionSelector(self.on_game_region_selected, "Chọn Vùng Game (toàn bộ)")
        selector.select_region()
    
    def on_game_region_selected(self, region):
        if 'game_region' not in self.config:
            self.config['game_region'] = {}
        self.config['game_region'].update(region)
        self.save_config()
        self.log(f"✓ Đã chọn vùng Game: {region['width']}x{region['height']} tại ({region['left']}, {region['top']})")
    
    def select_timer_region(self):
        self.log("Đang chọn vùng Timer...")
        selector = RegionSelector(self.on_timer_region_selected, "Chọn Vùng Timer")
        selector.select_region()
    
    def on_timer_region_selected(self, region):
        if 'timer_region' not in self.config:
            self.config['timer_region'] = {}
        self.config['timer_region'].update(region)
        self.save_config()
        self.log(f"✓ Đã chọn vùng Timer: {region['width']}x{region['height']} tại ({region['left']}, {region['top']})")
    
    def select_scan_region(self):
        self.log("Đang chọn vùng quét nút Nhận...")
        selector = RegionSelector(self.on_scan_region_selected, "Chọn Vùng Quét Nút Nhận")
        selector.select_region()
    
    def on_scan_region_selected(self, region):
        if 'button_regions' not in self.config:
            self.config['button_regions'] = {}
        if 'nhan' not in self.config['button_regions']:
            self.config['button_regions']['nhan'] = {}
        self.config['button_regions']['nhan'].update(region)
        self.save_config()
        self.log(f"✓ Đã chọn vùng quét nút Nhận: {region['width']}x{region['height']} tại ({region['left']}, {region['top']})")
    
    # ===== CHỌN VÙNG NÚT (REGIONS) - MỚI =====
    def select_chien_region(self):
        self.log("Đang chọn vùng nút Chiến (kéo để tạo hình chữ nhật)...")
        selector = RegionSelector(self.on_chien_region_selected, "Chọn Vùng Nút Chiến")
        selector.select_region()
    
    def on_chien_region_selected(self, region):
        if 'button_regions' not in self.config:
            self.config['button_regions'] = {}
        if 'chien' not in self.config['button_regions']:
            self.config['button_regions']['chien'] = {}
        self.config['button_regions']['chien'].update(region)
        self.save_config()
        self.log(f"✓ Đã chọn vùng nút Chiến: {region['width']}x{region['height']} tại ({region['left']}, {region['top']})")
    
    def select_batdau_region(self):
        self.log("Đang chọn vùng nút Bắt Đầu (kéo để tạo hình chữ nhật)...")
        selector = RegionSelector(self.on_batdau_region_selected, "Chọn Vùng Nút Bắt Đầu")
        selector.select_region()
    
    def on_batdau_region_selected(self, region):
        if 'button_regions' not in self.config:
            self.config['button_regions'] = {}
        if 'batdau' not in self.config['button_regions']:
            self.config['button_regions']['batdau'] = {}
        self.config['button_regions']['batdau'].update(region)
        self.save_config()
        self.log(f"✓ Đã chọn vùng nút Bắt Đầu: {region['width']}x{region['height']} tại ({region['left']}, {region['top']})")
    
    def select_nhan_region(self):
        self.log("Đang chọn vùng nút Nhận (kéo để tạo hình chữ nhật)...")
        selector = RegionSelector(self.on_nhan_region_selected, "Chọn Vùng Nút Nhận")
        selector.select_region()
    
    def on_nhan_region_selected(self, region):
        if 'button_regions' not in self.config:
            self.config['button_regions'] = {}
        if 'nhan' not in self.config['button_regions']:
            self.config['button_regions']['nhan'] = {}
        self.config['button_regions']['nhan'].update(region)
        self.save_config()
        self.log(f"✓ Đã chọn vùng nút Nhận: {region['width']}x{region['height']} tại ({region['left']}, {region['top']})")
    
    def select_thebai_region(self):
        self.log("Đang chọn vùng nút Thẻ Bài (kéo để tạo hình chữ nhật)...")
        selector = RegionSelector(self.on_thebai_region_selected, "Chọn Vùng Thẻ Bài")
        selector.select_region()
    
    def on_thebai_region_selected(self, region):
        if 'button_regions' not in self.config:
            self.config['button_regions'] = {}
        if 'the_bai' not in self.config['button_regions']:
            self.config['button_regions']['the_bai'] = {}
        self.config['button_regions']['the_bai'].update(region)
        self.save_config()
        self.log(f"✓ Đã chọn vùng nút Thẻ Bài: {region['width']}x{region['height']} tại ({region['left']}, {region['top']})")

    # ===== CHỌN VÙNG NÚT - ĐÁNH THÁP TINH ANH =====
    def select_tower_region(self, key):
        """Chọn vùng cho 1 trong 9 nút của chế độ Đánh Tháp Tinh Anh (key = tower_*)"""
        label = self.TOWER_REGION_LABELS[key]
        self.log(f"Đang chọn vùng nút {label} (kéo để tạo hình chữ nhật)...")
        selector = RegionSelector(
            lambda region: self.on_tower_region_selected(key, region),
            f"Chọn Vùng Nút {label}"
        )
        selector.select_region()

    def on_tower_region_selected(self, key, region):
        if 'button_regions' not in self.config:
            self.config['button_regions'] = {}
        self.config['button_regions'][key] = dict(region)
        self.save_config()
        label = self.TOWER_REGION_LABELS[key]
        self.log(f"✓ Đã chọn vùng nút {label}: {region['width']}x{region['height']} tại ({region['left']}, {region['top']})")

    # ===== CHỌN VỊ TRÍ NÚT (CŨ - CÓ THỂ XÓA SAU) =====
    def select_chien_button(self):
        self.log("Đang chọn vị trí nút Chiến...")
        selector = PointSelector(self.on_chien_selected, "Chọn Vị Trí Nút Chiến")
        selector.select_point()
    
    def on_chien_selected(self, point):
        if 'button_positions' not in self.config:
            self.config['button_positions'] = {}
        if 'chien' not in self.config['button_positions']:
            self.config['button_positions']['chien'] = {}
        self.config['button_positions']['chien'].update(point)
        self.save_config()
        self.log(f"✓ Đã chọn nút Chiến tại: ({point['x']}, {point['y']})")
    
    def select_batdau_button(self):
        self.log("Đang chọn vị trí nút Bắt Đầu...")
        selector = PointSelector(self.on_batdau_selected, "Chọn Vị Trí Nút Bắt Đầu")
        selector.select_point()
    
    def on_batdau_selected(self, point):
        if 'button_positions' not in self.config:
            self.config['button_positions'] = {}
        if 'batdau' not in self.config['button_positions']:
            self.config['button_positions']['batdau'] = {}
        self.config['button_positions']['batdau'].update(point)
        self.save_config()
        self.log(f"✓ Đã chọn nút Bắt Đầu tại: ({point['x']}, {point['y']})")
    
    def select_nhan_button(self):
        self.log("Đang chọn vị trí nút Nhận...")
        selector = PointSelector(self.on_nhan_selected, "Chọn Vị Trí Nút Nhận")
        selector.select_point()
    
    def on_nhan_selected(self, point):
        if 'button_positions' not in self.config:
            self.config['button_positions'] = {}
        if 'nhan' not in self.config['button_positions']:
            self.config['button_positions']['nhan'] = {}
        self.config['button_positions']['nhan'].update(point)
        self.save_config()
        self.log(f"✓ Đã chọn nút Nhận tại: ({point['x']}, {point['y']})")
    
    def select_thebai_button(self):
        self.log("Đang chọn vị trí Thẻ Bài...")
        selector = PointSelector(self.on_thebai_selected, "Chọn Vị Trí Thẻ Bài")
        selector.select_point()
    
    def on_thebai_selected(self, point):
        if 'button_positions' not in self.config:
            self.config['button_positions'] = {}
        if 'the_bai' not in self.config['button_positions']:
            self.config['button_positions']['the_bai'] = {}
        self.config['button_positions']['the_bai'].update(point)
        self.save_config()
        self.log(f"✓ Đã chọn Thẻ Bài tại: ({point['x']}, {point['y']})")
    
    # ===== TEST FUNCTIONS =====
    def test_board(self):
        """Test board recognition"""
        self.log("Đang test nhận dạng Board...")
        
        try:
            # Validate config
            if 'screen' not in self.config:
                self.log("❌ Chưa cấu hình vùng Board!")
                messagebox.showwarning("Cảnh báo", "Chưa cấu hình vùng Board!")
                return
            
            if 'board' not in self.config:
                self.log("❌ Chưa cấu hình kích thước Board (rows, cols)!")
                messagebox.showwarning("Cảnh báo", "Chưa cấu hình kích thước Board trong config.yaml!")
                return
            
            screen = self.config['screen']
            board_config = self.config['board']
            
            # Capture board
            capture = ScreenCapture(
                top=screen['top'],
                left=screen['left'],
                width=screen['width'],
                height=screen['height']
            )
            board_img = capture.capture_board()
            
            if board_img is None:
                self.log("❌ Không thể chụp Board!")
                return
            
            # Hiển thị ảnh gốc
            self.display_image(board_img, self.board_original_canvas)
            
            # Nhận dạng board
            reader = BoardReaderColor(
                rows=board_config['rows'],
                cols=board_config['cols'],
                debug=self.config.get('debug', {}).get('verbose', False)
            )
            board = reader.read_board(board_img)
            
            # Vẽ kết quả
            result_img = self.draw_board_result(board_img.copy(), board)
            self.display_image(result_img, self.board_result_canvas)
            
            # Log kết quả
            if board:
                self.log(f"✓ Nhận dạng thành công {len(board)}x{len(board[0])} ô")
                for i, row in enumerate(board):
                    self.log(f"  Hàng {i}: {row}")
            else:
                self.log("❌ Không nhận dạng được Board!")
                
        except Exception as e:
            self.log(f"❌ Lỗi test board: {str(e)}")
            import traceback
            self.log(traceback.format_exc())
    
    def test_timer(self):
        """Test timer detection"""
        self.log("Đang test phát hiện Timer...")
        
        try:
            # Validate config
            if 'timer_region' not in self.config:
                self.log("❌ Chưa cấu hình vùng Timer!")
                messagebox.showwarning("Cảnh báo", "Chưa cấu hình vùng Timer!")
                return
            
            # Capture timer region
            with mss.mss() as sct:
                region = self.config['timer_region']
                monitor = {
                    'left': region['left'],
                    'top': region['top'],
                    'width': region['width'],
                    'height': region['height']
                }
                screenshot = sct.grab(monitor)
                timer_img = np.array(screenshot)
                timer_img = cv2.cvtColor(timer_img, cv2.COLOR_BGRA2BGR)
            
            # Hiển thị ảnh gốc
            self.display_image(timer_img, self.timer_original_canvas)
            
            # Phát hiện timer - sử dụng TurnDetector
            # Tạo một your_turn_region giả (không dùng trong test này)
            dummy_region = {'top': 0, 'left': 0, 'width': 100, 'height': 50}
            turn_detector = TurnDetector(
                your_turn_region=dummy_region,
                timer_region=self.config['timer_region'],
                tesseract_cmd=self.config.get('game_automation', {}).get('tesseract_path')
            )
            
            # Capture full screen cho timer detector
            with mss.mss() as sct:
                full_monitor = sct.monitors[1]  # Primary monitor
                full_screenshot = sct.grab(full_monitor)
                full_img = np.array(full_screenshot)
                full_img = cv2.cvtColor(full_img, cv2.COLOR_BGRA2BGR)
            
            has_timer = turn_detector.has_timer_digit(full_img)
            
            # Vẽ kết quả
            result_img = timer_img.copy()
            color = (0, 255, 0) if has_timer else (0, 0, 255)
            text = "CÓ TIMER" if has_timer else "KHÔNG CÓ TIMER"
            cv2.putText(result_img, text, (10, 30), cv2.FONT_HERSHEY_SIMPLEX, 1, color, 2)
            
            self.display_image(result_img, self.timer_result_canvas)
            
            # Log kết quả
            if has_timer:
                self.log("✓ Phát hiện có Timer!")
            else:
                self.log("✓ Không có Timer")
                
        except Exception as e:
            self.log(f"❌ Lỗi test timer: {str(e)}")
            import traceback
            self.log(traceback.format_exc())
    
    def draw_board_result(self, img, board):
        """Vẽ kết quả nhận dạng board lên ảnh"""
        if not board:
            return img
        
        rows = len(board)
        cols = len(board[0]) if rows > 0 else 0
        
        cell_height = img.shape[0] // rows if rows > 0 else 0
        cell_width = img.shape[1] // cols if cols > 0 else 0
        
        # Gem type abbreviations for display
        gem_abbrev = {
            'BLUE_LIGHTNING': 'BL',
            'GREEN_HEART': 'GH',
            'ORANGE_SUN': 'OS',
            'PURPLE_MOON': 'PM',
            'RED_FIRE': 'RF',
            'YELLOW_STAR': 'YS',
            'RED_HEART': 'RH',
            'GRAY_YINYANG': 'GY'
        }
        
        for i in range(rows):
            for j in range(cols):
                gem_type = board[i][j]
                
                # Vẽ viền ô
                x1 = j * cell_width
                y1 = i * cell_height
                x2 = x1 + cell_width
                y2 = y1 + cell_height
                
                cv2.rectangle(img, (x1, y1), (x2, y2), (0, 255, 0), 2)
                
                # Vẽ text gem type (viết tắt)
                if gem_type:
                    display_text = gem_abbrev.get(gem_type, gem_type[:2] if gem_type else '?')
                    # Tính toán font size dựa trên cell size
                    font_scale = min(cell_width, cell_height) / 80.0
                    font_scale = max(0.3, min(font_scale, 0.8))  # Limit between 0.3 and 0.8
                    
                    cv2.putText(img, display_text, (x1 + 5, y1 + int(cell_height * 0.6)),
                               cv2.FONT_HERSHEY_SIMPLEX, font_scale, (255, 255, 0), 2)
        
        return img
    
    def display_image(self, img, canvas):
        """Hiển thị ảnh OpenCV trên canvas Tkinter"""
        # Resize để vừa canvas
        max_width = 300
        max_height = 300
        
        h, w = img.shape[:2]
        scale = min(max_width / w, max_height / h)
        new_w = int(w * scale)
        new_h = int(h * scale)
        
        img_resized = cv2.resize(img, (new_w, new_h))
        
        # Convert BGR to RGB
        img_rgb = cv2.cvtColor(img_resized, cv2.COLOR_BGR2RGB)
        
        # Convert to PIL Image
        img_pil = Image.fromarray(img_rgb)
        
        # Convert to PhotoImage
        img_tk = ImageTk.PhotoImage(img_pil)
        
        # Update canvas
        canvas.configure(image=img_tk)
        canvas.image = img_tk  # Keep a reference
    
    # ===== BOT CONTROL =====
    def start_bot(self):
        """Bắt đầu bot"""
        if self.bot_running:
            self.log("⚠ Bot đang chạy!")
            return
        
        # Reload config để lấy giá trị mới nhất
        self.config = self.load_config()
        
        # Validate config
        if 'screen' not in self.config:
            messagebox.showerror("Lỗi", "Chưa cấu hình vùng Board!")
            return
        
        if 'board' not in self.config:
            messagebox.showerror("Lỗi", "Chưa cấu hình kích thước Board trong config.yaml!")
            return
        
        self.bot_running = True
        self.bot_paused = False
        self._set_control_buttons_state(running=True)
        self.update_status("Đang chạy...")

        self.log("="*50)
        mode_label = "ĐÁNH THÁP TINH ANH" if self.tower_mode_active else "THƯỜNG"
        self.log(f"▶ BẮT ĐẦU BOT - Chế độ: {mode_label}")
        self.log("="*50)

        # Chạy bot trong thread riêng (chọn hàm theo chế độ hiện tại)
        target = self.run_bot_tower if self.tower_mode_active else self.run_bot
        self.bot_thread = threading.Thread(target=target, daemon=True)
        self.bot_thread.start()

    def stop_bot(self):
        """Dừng bot"""
        self.bot_running = False
        self.bot_paused = False
        self._set_control_buttons_state(running=False)
        self.update_status("Đã dừng")

        self.log("="*50)
        self.log("⬛ DỪNG BOT")
        self.log("="*50)

    def _set_control_buttons_state(self, running: bool):
        """Đồng bộ trạng thái nút Start/Stop giữa Mục 4 và khung Đánh Tháp Tinh Anh"""
        start_state = tk.DISABLED if running else tk.NORMAL
        stop_state = tk.NORMAL if running else tk.DISABLED
        self.start_button.config(state=start_state)
        self.stop_button.config(state=stop_state)
        self.tower_start_button.config(state=start_state)
        self.tower_stop_button.config(state=stop_state)

    def toggle_pause(self, event=None):
        """Tạm dừng/tiếp tục bot"""
        if not self.bot_running:
            return
        
        self.bot_paused = not self.bot_paused
        
        if self.bot_paused:
            self.update_status("Tạm dừng... (nhấn SPACE để tiếp tục)")
            self.log("⏸ TẠM DỪNG (nhấn SPACE để tiếp tục)")
        else:
            self.update_status("Đang chạy...")
            self.log("▶ TIẾP TỤC")

    def toggle_tower_mode(self):
        """Chuyển đổi giữa chế độ Thường và Đánh Tháp Tinh Anh"""
        if self.bot_running:
            messagebox.showwarning("Cảnh báo", "Dừng bot trước khi đổi chế độ!")
            return

        self.tower_mode_active = not self.tower_mode_active

        # Lưu lại chế độ vào config.yaml để mở app lần sau vẫn giữ nguyên
        if 'tower_mode' not in self.config:
            self.config['tower_mode'] = {}
        self.config['tower_mode']['active'] = self.tower_mode_active
        self.save_config()

        if self.tower_mode_active:
            self.tower_mode_button.config(text="↩ Quay Lại Chế Độ Thường")
            self.tower_status_label.config(text="Chế độ: Đánh Tháp Tinh Anh")
            self.log("🗼 Đã chuyển sang chế độ ĐÁNH THÁP TINH ANH")
        else:
            self.tower_mode_button.config(text="🗼 Chuyển Sang Chế Độ Đánh Tháp Tinh Anh")
            self.tower_status_label.config(text="Chế độ: Thường")
            self.log("↩ Đã quay lại chế độ THƯỜNG")

    def on_tower_start_element_changed(self, event=None):
        """Lưu lại hệ bắt đầu đã chọn vào config.yaml để mở app lần sau vẫn giữ nguyên"""
        element_key = self.VN_TO_ELEMENT_KEY.get(self.tower_start_element.get(), 'hoa')
        self.tower_start_element_key = element_key

        if 'tower_mode' not in self.config:
            self.config['tower_mode'] = {}
        self.config['tower_mode']['start_element'] = element_key
        self.save_config()
        self.log(f"✓ Đã lưu hệ bắt đầu: {self.tower_start_element.get()}")

    def run_bot(self):
        """Bot main loop"""
        try:
            # Validate config
            if 'screen' not in self.config:
                self.log("❌ Chưa cấu hình vùng Board!")
                return
            
            if 'board' not in self.config:
                self.log("❌ Chưa cấu hình kích thước Board!")
                return

            components = self._init_bot_components()
            turn_detector = components['turn_detector']
            state_manager = components['state_manager']
            game_window_region = components['game_window_region']

            move_count = 0

            while self.bot_running:
                # Check pause
                while self.bot_paused and self.bot_running:
                    time.sleep(0.1)
                
                if not self.bot_running:
                    break
                
                try:
                    # ============================================================
                    # BƯỚC 1: KIỂM TRA TIMER (nếu turn detection được bật)
                    # ============================================================
                    if turn_detector:
                        # Capture toàn bộ game window để kiểm tra timer
                        game_capture = ScreenCapture(
                            top=game_window_region['top'],
                            left=game_window_region['left'],
                            width=game_window_region['width'],
                            height=game_window_region['height']
                        )
                        game_img = game_capture.capture_board()
                        
                        # Phát hiện giá trị timer
                        has_timer = turn_detector.has_timer_digit(game_img)
                        
                        # --------------------------------------------------------
                        # TRƯỜNG HỢP 1: KHÔNG CÓ TIMER
                        # --------------------------------------------------------
                        if not has_timer:
                            self.log("⏸ Không phát hiện timer - Kiểm tra nút Nhận...")
                            
                            # Kiểm tra xem có config button_regions không
                            button_regions = self.config.get('button_regions', {})
                            
                            if not button_regions.get('nhan'):
                                self.log("  ⚠️ Chưa config vùng nút Nhận. Chờ...")
                                time.sleep(2)
                                continue
                            
                            if not button_regions.get('chien') or not button_regions.get('batdau'):
                                self.log("  ⚠️ Chưa config đủ vùng nút Chiến/Bắt Đầu. Chờ...")
                                time.sleep(2)
                                continue
                            
                            # Dùng OCR để tìm chữ "nhận" trong vùng nút Nhận
                            nhan_region = button_regions['nhan']
                            nhan_detected = self._ocr_detect_keyword_in_region(
                                nhan_region, ['nhận', 'nhan', 'nhân']
                            )

                            if nhan_detected:
                                # ===============================================
                                # CÓ NÚT "NHẬN" → Nhấn chuỗi 3 nút bằng button_regions
                                # ===============================================
                                self.log("🎁 Phát hiện nút 'Nhận' - Bắt đầu chuỗi auto-click")
                                
                                # 1. Nhấn "Nhận" - click random trong vùng
                                self.log(f"  1️⃣ Click ngẫu nhiên trong vùng 'Nhận'")
                                state_manager.click_button_by_region('nhan')
                                time.sleep(1.5)
                                
                                # 2. Nhấn "Chiến" - click random trong vùng
                                self.log(f"  2️⃣ Click ngẫu nhiên trong vùng 'Chiến'")
                                state_manager.click_button_by_region('chien')
                                time.sleep(1.0)
                                
                                # 3. Nhấn "Bắt đầu" - click random trong vùng
                                self.log(f"  3️⃣ Click ngẫu nhiên trong vùng 'Bắt đầu'")
                                state_manager.click_button_by_region('batdau')
                                
                                self.log("✅ Hoàn thành chuỗi 3 nút → Tiếp tục màn chơi mới")
                                time.sleep(1.5)
                                continue
                            else:
                                # ===============================================
                                # KHÔNG CÓ NÚT "NHẬN" → Chờ lượt chơi
                                # ===============================================
                                self.log("  → Không có nút 'Nhận' - Chờ đến lượt chơi")
                                time.sleep(2)
                                continue
                        else:
                            # --------------------------------------------------------
                            # TRƯỜNG HỢP 2: CÓ TIMER → ĐẾN LƯỢT CHƠI!
                            # --------------------------------------------------------
                            self.log("✓ Phát hiện Timer → Đến lượt chơi!")
                            
                            # Click nút thẻ bài (nếu đã config region)
                            button_regions = self.config.get('button_regions', {})
                            if button_regions.get('the_bai'):
                                the_bai_region = button_regions['the_bai']
                                self.log(f"🃏 Click ngẫu nhiên trong vùng Thẻ Bài")
                                state_manager.click_button_by_region('the_bai')
                                time.sleep(0.2)
                            else:
                                self.log("⚠️ Chưa config vùng nút Thẻ Bài - Bỏ qua")
                    
                    # ============================================================
                    # BƯỚC 2: ĐÁNH GEMS (Capture, tính toán và thực hiện nước đi)
                    # ============================================================
                    _, move_count = self._play_match3_turn(components, move_count)

                except Exception as e:
                    self.log(f"❌ Lỗi: {str(e)}")
                    time.sleep(1)
        
        except Exception as e:
            self.log(f"❌ Lỗi nghiêm trọng: {str(e)}")
            import traceback
            self.log(traceback.format_exc())
        finally:
            self.bot_running = False
            self.root.after(0, lambda: self._set_control_buttons_state(running=False))
            self.root.after(0, lambda: self.update_status("Đã dừng"))

    def _init_bot_components(self):
        """
        Khởi tạo các thành phần dùng chung cho vòng lặp bot.
        Dùng chung cho cả chế độ Thường (run_bot) và Đánh Tháp Tinh Anh (run_bot_tower).
        """
        screen_config = self.config['screen']
        board_config = self.config['board']

        self.log("Đang khởi tạo các thành phần...")

        # Screen capture
        capture = ScreenCapture(
            top=screen_config['top'],
            left=screen_config['left'],
            width=screen_config['width'],
            height=screen_config['height']
        )

        # Board reader
        reader = BoardReaderColor(
            rows=board_config['rows'],
            cols=board_config['cols'],
            debug=self.config.get('debug', {}).get('verbose', False)
        )

        # Game logic
        logic = MatchThreeLogic(
            rows=board_config['rows'],
            cols=board_config['cols']
        )

        # Move evaluator
        evaluator = MoveEvaluator(
            scoring_rules=self.config.get('scoring', {})
        )

        # Mouse controller
        cell_width = screen_config['width'] // board_config['cols']
        cell_height = screen_config['height'] // board_config['rows']

        mouse_config = self.config.get('mouse', {})
        controller = MouseController(
            board_top=screen_config['top'],
            board_left=screen_config['left'],
            cell_width=cell_width,
            cell_height=cell_height,
            drag_duration=mouse_config.get('drag_duration', 0.3),
            random_delay_min=mouse_config.get('random_delay_min', 0.5),
            random_delay_max=mouse_config.get('random_delay_max', 1.5)
        )

        # Turn detector (optional)
        turn_detector = None
        if 'timer_region' in self.config:
            dummy_region = {'top': 0, 'left': 0, 'width': 100, 'height': 50}
            turn_detector = TurnDetector(
                your_turn_region=dummy_region,
                timer_region=self.config['timer_region'],
                tesseract_cmd=self.config.get('game_automation', {}).get('tesseract_path')
            )
            self.log("✓ Turn detector đã khởi tạo")

        # Game state manager
        game_window_region = self.config.get('game_region', screen_config)
        state_manager = GameStateManager(self.config, game_window_region, screen_config)
        self.log("✓ Game state manager đã khởi tạo")

        # UI detector (optional)
        ui_detector = None
        if 'button_regions' in self.config:
            ui_detector = UIDetector(self.config)
            self.log("✓ UI detector đã khởi tạo")

        self.log("✓ Tất cả thành phần đã sẵn sàng")

        return {
            'capture': capture,
            'reader': reader,
            'logic': logic,
            'evaluator': evaluator,
            'controller': controller,
            'turn_detector': turn_detector,
            'state_manager': state_manager,
            'ui_detector': ui_detector,
            'game_window_region': game_window_region,
        }

    def _play_match3_turn(self, components, move_count):
        """
        Chụp board, tính nước đi tốt nhất và thực hiện (logic đánh boss dùng chung).

        Returns:
            (executed, move_count) - executed=True nếu đã thực hiện 1 nước đi
        """
        capture = components['capture']
        reader = components['reader']
        logic = components['logic']
        evaluator = components['evaluator']
        controller = components['controller']

        # Capture board (multiple scans for better accuracy)
        num_scans = 2  # Quét 2 lần để tăng độ chính xác
        all_boards = []

        for scan_num in range(num_scans):
            board_img = capture.capture_board()
            if board_img is None:
                continue

            board = reader.read_board(board_img)
            if board:
                all_boards.append(board)

            if scan_num < num_scans - 1:
                time.sleep(0.05)  # Delay nhỏ giữa các lần quét

        # Check if we got at least one valid reading
        if not all_boards:
            self.log("❌ Không thể chụp màn hình")
            time.sleep(1)
            return False, move_count

        # Merge results if multiple scans
        if len(all_boards) > 1:
            board = self._merge_board_scans(all_boards)
        else:
            board = all_boards[0]

        # Validate board
        if not board:
            self.log("❌ Không đọc được board")
            time.sleep(1)
            return False, move_count

        # Find moves
        moves = logic.find_valid_moves(board)
        if not moves:
            self.log("❌ Không tìm thấy nước đi")
            time.sleep(2)
            return False, move_count

        # Evaluate and select best move
        best_move, score = evaluator.get_best_move(
            moves,
            board,
            logic,
            max_time=self.config.get('calculation', {}).get('max_calculation_time', 3.0)
        )
        if not best_move:
            self.log("❌ Không có nước đi tốt")
            return False, move_count

        move_count += 1
        self.log(f"🎮 Nước {move_count}: ({best_move.from_pos.row},{best_move.from_pos.col}) → ({best_move.to_pos.row},{best_move.to_pos.col}) | Điểm: {score}")

        # Execute move
        controller.execute_move(best_move)

        # Wait for animation
        time.sleep(self.config.get('game_automation', {}).get('after_click_delay', 1.5))

        return True, move_count

    def _ocr_detect_keyword_in_region(self, region, keywords):
        """
        Chụp 1 vùng màn hình và OCR dò xem có chứa 1 trong các từ khoá không
        (không phân biệt hoa/thường). Dùng để phát hiện nút "Nhận" xuất hiện.
        """
        with mss.mss() as sct:
            region_monitor = {
                'top': region['top'],
                'left': region['left'],
                'width': region['width'],
                'height': region['height']
            }
            screenshot = sct.grab(region_monitor)
            region_img = np.array(screenshot)
            region_img = cv2.cvtColor(region_img, cv2.COLOR_BGRA2BGR)

        import pytesseract
        tesseract_cmd = self.config.get('game_automation', {}).get('tesseract_path')
        if tesseract_cmd:
            pytesseract.pytesseract.tesseract_cmd = tesseract_cmd

        # Preprocess image - thử nhiều phương pháp threshold
        gray = cv2.cvtColor(region_img, cv2.COLOR_BGR2GRAY)
        _, thresh1 = cv2.threshold(gray, 0, 255, cv2.THRESH_BINARY + cv2.THRESH_OTSU)
        thresh2 = cv2.adaptiveThreshold(gray, 255, cv2.ADAPTIVE_THRESH_GAUSSIAN_C,
                                         cv2.THRESH_BINARY, 11, 2)
        _, thresh3 = cv2.threshold(gray, 180, 255, cv2.THRESH_BINARY)

        text1 = pytesseract.image_to_string(thresh1, lang='vie', config='--psm 6').lower()
        text2 = pytesseract.image_to_string(thresh2, lang='vie', config='--psm 6').lower()
        text3 = pytesseract.image_to_string(thresh3, lang='vie', config='--psm 6').lower()

        combined_text = text1 + ' ' + text2 + ' ' + text3
        return any(keyword in combined_text for keyword in keywords)

    def run_bot_tower(self):
        """
        Bot main loop - Chế độ Đánh Tháp Tinh Anh.

        Luồng lặp vô hạn theo hệ (Hỏa→Kim→Thổ→Thủy→Mộc→lặp lại từ hệ đã chọn):
        1. Nhấn nút Chọn Pet
        2. Chọn hệ pet hiện tại
        3. Chọn pet trong danh sách
        4. Nhấn Bắt Đầu
        5. Đánh boss bằng đúng logic match-3 cũ, tới khi phát hiện hết trận
        6. Nhấn Nhận rồi sang hệ kế tiếp
        """
        try:
            # Validate config
            if 'screen' not in self.config:
                self.log("❌ Chưa cấu hình vùng Board!")
                return

            if 'board' not in self.config:
                self.log("❌ Chưa cấu hình kích thước Board!")
                return

            button_regions = self.config.get('button_regions', {})
            required_keys = list(self.TOWER_REGION_LABELS.keys())
            missing = [k for k in required_keys if not button_regions.get(k)]
            if missing:
                missing_labels = ', '.join(self.TOWER_REGION_LABELS[k] for k in missing)
                self.log(f"❌ Chưa cấu hình đủ vùng nút cho chế độ Tháp: {missing_labels}")
                return

            components = self._init_bot_components()
            state_manager = components['state_manager']
            turn_detector = components['turn_detector']
            game_window_region = components['game_window_region']

            if not turn_detector:
                self.log("❌ Chưa cấu hình timer_region - cần để phát hiện lượt chơi/hết trận!")
                return

            region_key_by_element = {
                'hoa': 'tower_hehoa', 'kim': 'tower_hekim', 'tho': 'tower_hetho',
                'thuy': 'tower_hethuy', 'moc': 'tower_hemoc',
            }

            start_element = self.VN_TO_ELEMENT_KEY.get(self.tower_start_element.get(), 'hoa')
            idx = self.TOWER_ELEMENT_ORDER.index(start_element)
            after_click_delay = self.config.get('game_automation', {}).get('after_click_delay', 1.5)
            select_delay = 1.0

            while self.bot_running:
                # Check pause
                while self.bot_paused and self.bot_running:
                    time.sleep(0.1)

                if not self.bot_running:
                    break

                element = self.TOWER_ELEMENT_ORDER[idx % len(self.TOWER_ELEMENT_ORDER)]
                element_label = self.TOWER_ELEMENT_LABELS[element]
                self.update_status(f"Đang chạy - Đánh Tháp (Hệ: {element_label})")
                self.log(f"🗼 Vòng Tháp mới — Hệ: {element_label}")

                try:
                    # ============================================================
                    # BƯỚC 1-4: CHỌN PET
                    # ============================================================
                    self.log("  1️⃣ Nhấn nút Chọn Pet")
                    state_manager.click_button_by_region('tower_chonpet')
                    time.sleep(select_delay)

                    self.log(f"  2️⃣ Chọn hệ {element_label}")
                    state_manager.click_button_by_region(region_key_by_element[element])
                    time.sleep(select_delay)

                    self.log("  3️⃣ Chọn pet trong danh sách")
                    state_manager.click_button_by_region('tower_chonpetitem')
                    time.sleep(select_delay)

                    self.log("  4️⃣ Nhấn Bắt Đầu")
                    state_manager.click_button_by_region('tower_batdau')
                    time.sleep(after_click_delay)

                    # ============================================================
                    # BƯỚC 5: ĐÁNH BOSS - dùng lại đúng logic match-3 cũ
                    # ============================================================
                    self.log("  5️⃣ Bắt đầu đánh boss...")
                    move_count = 0
                    while self.bot_running:
                        while self.bot_paused and self.bot_running:
                            time.sleep(0.1)
                        if not self.bot_running:
                            break

                        game_capture = ScreenCapture(
                            top=game_window_region['top'],
                            left=game_window_region['left'],
                            width=game_window_region['width'],
                            height=game_window_region['height']
                        )
                        game_img = game_capture.capture_board()
                        has_timer = turn_detector.has_timer_digit(game_img)

                        if not has_timer:
                            # Không còn timer -> có thể đã thắng, kiểm tra nút Nhận (Tháp)
                            if self._ocr_detect_keyword_in_region(
                                button_regions['tower_nhan'], ['nhận', 'nhan', 'nhân']
                            ):
                                self.log("  ✓ Phát hiện hết trận (nút Nhận xuất hiện)")
                                break
                            time.sleep(2)
                            continue

                        # Tới lượt: bấm thẻ bài (nếu có config) rồi đánh 1 nước
                        if button_regions.get('the_bai'):
                            state_manager.click_button_by_region('the_bai')
                            time.sleep(0.2)

                        _, move_count = self._play_match3_turn(components, move_count)

                    if not self.bot_running:
                        break

                    # ============================================================
                    # BƯỚC 6: NHẬN THƯỞNG RỒI SANG HỆ KẾ TIẾP
                    # ============================================================
                    self.log("  6️⃣ Thắng Tháp - Nhấn Nhận")
                    state_manager.click_button_by_region('tower_nhan')
                    time.sleep(2.0)

                    idx += 1

                except Exception as e:
                    self.log(f"❌ Lỗi trong vòng Tháp: {str(e)}")
                    time.sleep(1)

        except Exception as e:
            self.log(f"❌ Lỗi nghiêm trọng: {str(e)}")
            import traceback
            self.log(traceback.format_exc())
        finally:
            self.bot_running = False
            self.root.after(0, lambda: self._set_control_buttons_state(running=False))
            self.root.after(0, lambda: self.update_status("Đã dừng"))

    def _merge_board_scans(self, boards):
        """
        Merge multiple board scans to get best result
        Priority: Most common gem, ignore UNKNOWN
        """
        if not boards:
            return None
        
        rows = len(boards[0])
        cols = len(boards[0][0])
        merged = []
        
        for r in range(rows):
            row = []
            for c in range(cols):
                # Get all values from scans at this position
                values = [board[r][c] for board in boards]
                
                # Count occurrences (ignore UNKNOWN)
                non_unknown = [v for v in values if v != 'UNKNOWN']
                
                if non_unknown:
                    # Choose most common value
                    from collections import Counter
                    most_common = Counter(non_unknown).most_common(1)[0][0]
                    row.append(most_common)
                else:
                    # All are UNKNOWN, keep UNKNOWN
                    row.append('UNKNOWN')
            
            merged.append(row)
        
        return merged
    
    def update_status(self, text):
        """Update status label"""
        self.status_label.config(text=f"Trạng thái: {text}")
    
    # ===== LOG =====
    def log(self, message):
        """Thêm message vào log"""
        timestamp = time.strftime("%H:%M:%S")
        log_message = f"[{timestamp}] {message}\n"
        self.log_text.insert(tk.END, log_message)
        self.log_text.see(tk.END)
        print(message)  # Also print to console
    
    def clear_log(self):
        """Xóa log"""
        self.log_text.delete(1.0, tk.END)


def main():
    """Main entry point"""
    root = tk.Tk()
    app = GameBotGUI(root)
    root.mainloop()


if __name__ == "__main__":
    main()
