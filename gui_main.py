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
        
        # ===== PHẦN 2: CHỌN VỊ TRÍ NÚT =====
        button_frame = ttk.LabelFrame(main_frame, text="2. Chọn Vị Trí Nút", padding="10")
        button_frame.grid(row=1, column=0, sticky=(tk.W, tk.E), pady=5)
        
        ttk.Button(button_frame, text="Nút Chiến", command=self.select_chien_button, width=20).grid(row=0, column=0, padx=5, pady=3)
        ttk.Button(button_frame, text="Nút Bắt Đầu", command=self.select_batdau_button, width=20).grid(row=0, column=1, padx=5, pady=3)
        ttk.Button(button_frame, text="Nút Nhận", command=self.select_nhan_button, width=20).grid(row=0, column=2, padx=5, pady=3)
        ttk.Button(button_frame, text="Thẻ Bài", command=self.select_thebai_button, width=20).grid(row=0, column=3, padx=5, pady=3)
        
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
        
        # ===== PHẦN 5: LOG =====
        log_frame = ttk.LabelFrame(main_frame, text="5. Lịch Sử Hoạt Động", padding="5")
        log_frame.grid(row=4, column=0, sticky=(tk.W, tk.E, tk.N, tk.S), pady=5)
        main_frame.rowconfigure(4, weight=1)
        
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
    
    # ===== CHỌN VỊ TRÍ NÚT =====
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
        self.start_button.config(state=tk.DISABLED)
        self.stop_button.config(state=tk.NORMAL)
        self.update_status("Đang chạy...")
        
        self.log("="*50)
        self.log("▶ BẮT ĐẦU BOT")
        self.log("="*50)
        
        # Chạy bot trong thread riêng
        self.bot_thread = threading.Thread(target=self.run_bot, daemon=True)
        self.bot_thread.start()
    
    def stop_bot(self):
        """Dừng bot"""
        self.bot_running = False
        self.bot_paused = False
        self.start_button.config(state=tk.NORMAL)
        self.stop_button.config(state=tk.DISABLED)
        self.update_status("Đã dừng")
        
        self.log("="*50)
        self.log("⬛ DỪNG BOT")
        self.log("="*50)
    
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
            
            screen_config = self.config['screen']
            board_config = self.config['board']
            
            # Initialize components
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
                            
                            # Kiểm tra xem có config vùng nút Nhận không
                            button_regions = self.config.get('button_regions', {})
                            button_pos_config = self.config.get('button_positions', {})
                            
                            if not button_regions.get('nhan') or not button_pos_config.get('nhan'):
                                self.log("  ⚠️ Chưa config vùng/vị trí nút Nhận. Chờ...")
                                time.sleep(2)
                                continue
                            
                            if not button_pos_config.get('chien') or not button_pos_config.get('batdau'):
                                self.log("  ⚠️ Chưa config đủ vị trí 3 nút. Chờ...")
                                time.sleep(2)
                                continue
                            
                            # Chụp vùng nút Nhận
                            nhan_region = button_regions['nhan']
                            with mss.mss() as sct:
                                region_monitor = {
                                    'top': nhan_region['top'],
                                    'left': nhan_region['left'],
                                    'width': nhan_region['width'],
                                    'height': nhan_region['height']
                                }
                                screenshot = sct.grab(region_monitor)
                                nhan_region_img = np.array(screenshot)
                                nhan_region_img = cv2.cvtColor(nhan_region_img, cv2.COLOR_BGRA2BGR)
                            
                            # Dùng OCR để tìm chữ "nhận"
                            import pytesseract
                            tesseract_cmd = self.config.get('game_automation', {}).get('tesseract_path')
                            if tesseract_cmd:
                                pytesseract.pytesseract.tesseract_cmd = tesseract_cmd
                            
                            # Preprocess image
                            gray = cv2.cvtColor(nhan_region_img, cv2.COLOR_BGR2GRAY)
                            _, thresh1 = cv2.threshold(gray, 0, 255, cv2.THRESH_BINARY + cv2.THRESH_OTSU)
                            thresh2 = cv2.adaptiveThreshold(gray, 255, cv2.ADAPTIVE_THRESH_GAUSSIAN_C, 
                                                             cv2.THRESH_BINARY, 11, 2)
                            _, thresh3 = cv2.threshold(gray, 180, 255, cv2.THRESH_BINARY)
                            
                            # Thử OCR với 3 phương pháp
                            text1 = pytesseract.image_to_string(thresh1, lang='vie', config='--psm 6').lower()
                            text2 = pytesseract.image_to_string(thresh2, lang='vie', config='--psm 6').lower()
                            text3 = pytesseract.image_to_string(thresh3, lang='vie', config='--psm 6').lower()
                            
                            # Kiểm tra có chữ "nhận" hoặc "nhan"
                            combined_text = text1 + ' ' + text2 + ' ' + text3
                            nhan_detected = 'nhận' in combined_text or 'nhan' in combined_text or 'nhân' in combined_text
                            
                            if nhan_detected:
                                # ===============================================
                                # CÓ NÚT "NHẬN" → Nhấn chuỗi 3 nút
                                # ===============================================
                                self.log("🎁 Phát hiện nút 'Nhận' - Bắt đầu chuỗi auto-click")
                                
                                # 1. Nhấn "Nhận"
                                nhan_pos = button_pos_config['nhan']
                                self.log(f"  1️⃣ Click 'Nhận' tại ({nhan_pos['x']}, {nhan_pos['y']})")
                                state_manager.click_at_position(nhan_pos['x'], nhan_pos['y'])
                                time.sleep(1.5)
                                
                                # 2. Nhấn "Chiến"
                                chien_pos = button_pos_config['chien']
                                self.log(f"  2️⃣ Click 'Chiến' tại ({chien_pos['x']}, {chien_pos['y']})")
                                state_manager.click_at_position(chien_pos['x'], chien_pos['y'])
                                time.sleep(1.0)
                                
                                # 3. Nhấn "Bắt đầu"
                                batdau_pos = button_pos_config['batdau']
                                self.log(f"  3️⃣ Click 'Bắt đầu' tại ({batdau_pos['x']}, {batdau_pos['y']})")
                                state_manager.click_at_position(batdau_pos['x'], batdau_pos['y'])
                                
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
                            
                            # Click nút thẻ bài (nếu đã config)
                            button_pos_config = self.config.get('button_positions', {})
                            if button_pos_config.get('the_bai'):
                                the_bai_pos = button_pos_config['the_bai']
                                self.log(f"🃏 Click nút Thẻ Bài tại ({the_bai_pos['x']}, {the_bai_pos['y']})")
                                state_manager.click_at_position(the_bai_pos['x'], the_bai_pos['y'])
                                time.sleep(0.2)
                    
                    # ============================================================
                    # BƯỚC 2: ĐÁNH GEMS (Capture và tính toán nước đi)
                    # ============================================================
                    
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
                        continue
                    
                    # Merge results if multiple scans
                    if len(all_boards) > 1:
                        board = self._merge_board_scans(all_boards)
                    else:
                        board = all_boards[0]
                    
                    # Validate board
                    if not board:
                        self.log("❌ Không đọc được board")
                        time.sleep(1)
                        continue
                    
                    # Find moves
                    moves = logic.find_valid_moves(board)
                    if not moves:
                        self.log("❌ Không tìm thấy nước đi")
                        time.sleep(2)
                        continue
                    
                    # Evaluate and select best move
                    best_move, score = evaluator.get_best_move(
                        moves, 
                        board, 
                        logic, 
                        max_time=self.config.get('calculation', {}).get('max_calculation_time', 3.0)
                    )
                    if not best_move:
                        self.log("❌ Không có nước đi tốt")
                        continue
                    
                    move_count += 1
                    self.log(f"🎮 Nước {move_count}: ({best_move.from_pos.row},{best_move.from_pos.col}) → ({best_move.to_pos.row},{best_move.to_pos.col}) | Điểm: {score}")
                    
                    # Execute move
                    controller.execute_move(best_move)
                    
                    # Wait for animation
                    time.sleep(self.config.get('game_automation', {}).get('after_click_delay', 1.5))
                    
                except Exception as e:
                    self.log(f"❌ Lỗi: {str(e)}")
                    time.sleep(1)
        
        except Exception as e:
            self.log(f"❌ Lỗi nghiêm trọng: {str(e)}")
            import traceback
            self.log(traceback.format_exc())
        finally:
            self.bot_running = False
            self.root.after(0, lambda: self.start_button.config(state=tk.NORMAL))
            self.root.after(0, lambda: self.stop_button.config(state=tk.DISABLED))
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
