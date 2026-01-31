from PyQt6.QtWidgets import QApplication, QMainWindow, QWidget, QSystemTrayIcon, QMenu, QLabel, QVBoxLayout, QHBoxLayout, QPushButton
from PyQt6.QtCore import Qt, QTimer, QPoint, QRect, QSize, QPropertyAnimation, QEasingCurve, QSequentialAnimationGroup, QPauseAnimation, pyqtProperty
from PyQt6.QtGui import QPainter, QScreen, QPixmap, QColor, QPen, QAction, QIcon, QGuiApplication, QBrush, QFont, QPainterPath, QCursor
import os
import sys
import ctypes
import time
import qtawesome as qta
from pynput import keyboard

class MagnifierWindow(QMainWindow):
    def __init__(self):
        super().__init__()
        self.zoom_factor = 2.0
        self._zoom_val = 2.0 # Internal value for animation
        self.magnifier_size = QSize(400, 400)
        self.resize(self.magnifier_size)
        self.is_laser = False
        self.shape_type = "circle" # "circle" or "square"
        self.is_visible = True
        
        self.screenshot = None
        self.mouse_pos = QPoint(0, 0)
        
        # Color & Border Options
        self.colors = [
            QColor(255, 255, 255, 180), # White
            QColor(255, 0, 0, 200),     # Red
            QColor(0, 255, 0, 200),     # Green
            QColor(0, 120, 215, 200),   # Blue
            QColor(255, 255, 0, 200)    # Yellow
        ]
        self.border_thickness_levels = [2, 4, 8, 12, 16]
        self.thickness_index = 1 # Default to 4
        self.border_width = self.border_thickness_levels[self.thickness_index]
        self.is_spotlight = False
        self.is_frozen = False
        self.color_index = 0
        self.border_color = self.colors[self.color_index]
        
        # Overlays
        self.spotlight = SpotlightOverlay()
        self.help_overlay = HelpOverlay()
        self.toast = ToastNotification(self)
        
        # Window flags - make it stay on top, frameless, and click-through
        self.setWindowFlags(
            Qt.WindowType.FramelessWindowHint | 
            Qt.WindowType.WindowStaysOnTopHint | 
            Qt.WindowType.Tool |
            Qt.WindowType.WindowTransparentForInput |
            Qt.WindowType.WindowDoesNotAcceptFocus
        )
        self.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground)
        
        # Windows-specific: Exclude from capture
        self.setup_display_affinity()
        
        # Timer for 60 FPS
        self.timer = QTimer(self)
        self.timer.timeout.connect(self.update_magnifier)
        self.timer.start(16)
        
        # Zoom Animation
        self.zoom_anim = QPropertyAnimation(self, b"zoom_val")
        self.zoom_anim.setEasingCurve(QEasingCurve.Type.OutCubic)
        self.zoom_anim.setDuration(300)
        
        self.show()
        
        # Reference for toolbar to update buttons
        self.toolbar = None

    def setup_display_affinity(self):
        try:
            hwnd = int(self.winId())
            ctypes.windll.user32.SetWindowDisplayAffinity(hwnd, 0x00000011)
        except Exception as e:
            print(f"Affinity failed: {e}")

    @pyqtProperty(float)
    def zoom_val(self):
        return self._zoom_val

    @zoom_val.setter
    def zoom_val(self, val):
        self._zoom_val = val
        self.zoom_factor = val
        self.update()

    def toggle_visibility(self):
        self.is_visible = not self.is_visible
        if self.is_visible:
            self.show()
            # Reset position to mouse to avoid jump
            cursor_pos = QCursor.pos()
            self.mouse_pos = cursor_pos
            self.move(cursor_pos.x() - self.width() // 2, cursor_pos.y() - self.height() // 2)
            self.show_toast("已開啟放大鏡")
        else:
            self.hide()
            self.help_overlay.hide()
            self.spotlight.hide()
            self.show_toast("已暫時隱藏")
        if self.toolbar: self.toolbar.update_button_states()

    def show_toast(self, text):
        self.toast.show_message(text)

    def show_help(self):
        self.help_overlay.toggle()

    def update_magnifier(self):
        if not self.is_visible: return
        
        # Using QCursor for better performance and sync with Qt coordinate system
        cursor_pos = QCursor.pos()
        self.mouse_pos = cursor_pos
        
        # Window center follows cursor
        target_x = cursor_pos.x() - self.width() // 2
        target_y = cursor_pos.y() - self.height() // 2
        self.move(target_x, target_y)
        
        if self.is_spotlight:
            self.spotlight.update_hole(self.geometry(), self.shape_type)
            
        self.update()

    def paintEvent(self, event):
        if not self.is_visible: return
        
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        painter.setRenderHint(QPainter.RenderHint.SmoothPixmapTransform)
        
        # Clipping Path
        from PyQt6.QtGui import QPainterPath
        path = QPainterPath()
        if self.shape_type == "circle":
            path.addEllipse(self.rect().toRectF())
        else:
            path.addRect(self.rect().toRectF())
        painter.setClipPath(path)
        
        # Capture Logic
        screen = QApplication.primaryScreen()
        src_w = int(self.width() / self.zoom_factor)
        src_h = int(self.height() / self.zoom_factor)
        src_x = self.mouse_pos.x() - src_w // 2
        src_y = self.mouse_pos.y() - src_h // 2
        
        pixmap = screen.grabWindow(0, src_x, src_y, src_w, src_h)
        
        if pixmap.isNull():
            pixmap = QPixmap(src_w, src_h)
            pixmap.fill(QColor(50, 50, 50))
            
        painter.drawPixmap(self.rect(), pixmap)
        
        # Laser Pointer
        if self.is_laser:
            painter.setBrush(QBrush(QColor(255, 0, 0, 200)))
            painter.setPen(Qt.PenStyle.NoPen)
            center = self.rect().center()
            painter.drawEllipse(center, 5, 5)
            # Add glow
            painter.setBrush(QBrush(QColor(255, 0, 0, 50)))
            painter.drawEllipse(center, 10, 10)
        
        # Border
        painter.setPen(QPen(self.border_color, self.border_width))
        
        if self.shape_type == "circle":
            painter.drawEllipse(self.rect().adjusted(1, 1, -1, -1))
        else:
            painter.drawRect(self.rect().adjusted(1, 1, -1, -1))

    def change_size(self, delta):
        # delta is +1 or -1
        current_w = self.width()
        new_side = current_w + (delta * 50)
        new_side = max(200, min(800, new_side))
        
        self.magnifier_size = QSize(new_side, new_side)
        self.resize(self.magnifier_size)
        self.show_toast(f"視窗大小: {new_side}x{new_side}")
        
    def cycle_border_color(self):
        self.color_index = (self.color_index + 1) % len(self.colors)
        self.border_color = self.colors[self.color_index]
        self.update()
        self.show_toast("邊框顏色已切換")

    def change_border_width(self, delta):
        # delta is +1 or -1
        self.thickness_index = max(0, min(len(self.border_thickness_levels) - 1, self.thickness_index + delta))
        self.border_width = self.border_thickness_levels[self.thickness_index]
        self.update()
        self.show_toast(f"邊框粗細: {self.border_width}")
        
        if self.toolbar: self.toolbar.update_button_states()

    def adjust_zoom(self, delta):
        target = self.zoom_factor
        if delta > 0:
            target = min(10.0, target + 0.5)
        else:
            target = max(1.0, target - 0.5)
        
        self.zoom_anim.stop()
        self.zoom_anim.setStartValue(self.zoom_factor)
        self.zoom_anim.setEndValue(target)
        self.zoom_anim.start()
        
        self.show_toast(f"放大倍率: {target:.1f}x")

    def update_zoom_from_anim(self):
        # Already handled by property setter
        self.update()

    def zoom_in(self):
        self.adjust_zoom(1)

    def zoom_out(self):
        self.adjust_zoom(-1)

    def wheelEvent(self, event):
        # Native wheelEvent won't be triggered in click-through mode,
        # but kept for fallback or non-click-through states.
        if event.modifiers() & Qt.KeyboardModifier.ControlModifier:
            delta = event.angleDelta().y()
            self.adjust_zoom(delta)

    def close_app(self):
        if hasattr(self, 'app_instance'):
            self.app_instance.exit_app()
        else:
            QApplication.quit()

    def keyPressEvent(self, event):
        if event.key() == Qt.Key.Key_Escape:
            self.close_app()
        elif event.key() == Qt.Key.Key_F1:
            self.show_help()

    def toggle_freeze(self):
        self.is_frozen = not self.is_frozen
        if self.is_frozen:
            # Take a "snapshot" of the whole screen to look at
            screen = QApplication.primaryScreen()
            self.screenshot = screen.grabWindow(0)
            self.show_toast("定格模式: 位置與內容已鎖定 ❄️")
        else:
            self.screenshot = None
            # Snap back to mouse position immediately
            cursor_pos = QCursor.pos()
            self.mouse_pos = cursor_pos
            self.move(cursor_pos.x() - self.width() // 2, cursor_pos.y() - self.height() // 2)
            self.show_toast("恢復跟隨: 畫面實時更新 🔍")
        if self.toolbar: self.toolbar.update_button_states()
        self.update()

    def toggle_spotlight(self):
        self.is_spotlight = not self.is_spotlight
        if self.is_spotlight:
            if not self.is_visible: self.toggle_visibility()
            self.spotlight.show()
            self.spotlight.update_hole(self.geometry(), self.shape_type)
            self.show_toast("聚光燈: 開啟 🔦")
        else:
            self.spotlight.hide()
            self.show_toast("聚光燈: 關閉")
        if self.toolbar: self.toolbar.update_button_states()

    def toggle_laser(self):
        self.is_laser = not self.is_laser
        self.show_toast(f"雷射筆: {'開' if self.is_laser else '關'}")
        if self.toolbar: self.toolbar.update_button_states()
        self.update()

    def toggle_shape(self):
        self.shape_type = "square" if self.shape_type == "circle" else "circle"
        self.show_toast(f"形狀: {'正方形' if self.shape_type == 'square' else '圓形'}")
        if self.toolbar: self.toolbar.update_button_states()
        self.update()

    def mouseMoveEvent(self, event):
        pass

class SpotlightOverlay(QWidget):
    def __init__(self):
        super().__init__()
        self.setWindowFlags(
            Qt.WindowType.FramelessWindowHint | 
            Qt.WindowType.WindowStaysOnTopHint | 
            Qt.WindowType.Tool |
            Qt.WindowType.WindowTransparentForInput |
            Qt.WindowType.WindowDoesNotAcceptFocus
        )
        self.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground)
        self.hole_rect = QRect(0, 0, 0, 0)
        self.hole_shape = "circle"
        
        # Geometry follows screen
        screen = QApplication.primaryScreen()
        self.setGeometry(screen.geometry())
        self.hide()

    def update_hole(self, rect, shape):
        self.hole_rect = rect
        self.hole_shape = shape
        self.update()

    def paintEvent(self, event):
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        
        # Create a path for the whole screen
        path = QPainterPath()
        path.addRect(self.rect().toRectF())
        
        # Subtract the hole
        hole_path = QPainterPath()
        if self.hole_shape == "circle":
            hole_path.addEllipse(self.hole_rect.toRectF())
        else:
            hole_path.addRect(self.hole_rect.toRectF())
            
        final_path = path.subtracted(hole_path)
        
        # Draw the dimmed area
        painter.fillPath(final_path, QBrush(QColor(0, 0, 0, 150)))

class ToastNotification(QLabel):
    def __init__(self, parent=None):
        super().__init__(parent)
        self.setWindowFlags(Qt.WindowType.FramelessWindowHint | Qt.WindowType.WindowStaysOnTopHint | Qt.WindowType.Tool)
        self.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground)
        self.setStyleSheet("""
            QLabel {
                background-color: rgba(0, 0, 0, 180);
                color: white;
                border-radius: 10px;
                padding: 10px 20px;
                font-size: 14px;
                font-family: "Microsoft JhengHei", "Microsoft YaHei", sans-serif;
            }
        """)
        self.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.opacity_anim = QPropertyAnimation(self, b"windowOpacity")
        self.hide()

    def show_message(self, text):
        self.setText(text)
        self.adjustSize()
        # Position at top center
        screen = QApplication.primaryScreen().geometry()
        self.move(screen.center().x() - self.width() // 2, 80)
        
        self.setWindowOpacity(0.0)
        self.show()
        
        self.opacity_anim.stop()
        self.opacity_anim.setDuration(300)
        self.opacity_anim.setStartValue(0.0)
        self.opacity_anim.setEndValue(1.0)
        
        # Fade out timer
        QTimer.singleShot(1500, self.start_fade_out)
        self.opacity_anim.start()

    def start_fade_out(self):
        self.opacity_anim.stop()
        self.opacity_anim.setDuration(500)
        self.opacity_anim.setStartValue(1.0)
        self.opacity_anim.setEndValue(0.0)
        self.opacity_anim.finished.connect(self.hide)
        self.opacity_anim.start()

class HelpOverlay(QWidget):
    def __init__(self):
        super().__init__()
        self.setWindowFlags(Qt.WindowType.FramelessWindowHint | Qt.WindowType.WindowStaysOnTopHint | Qt.WindowType.Tool)
        self.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground)
        
        screen = QApplication.primaryScreen()
        self.setGeometry(screen.geometry())
        self.is_visible = False
        self.hide()

    def toggle(self):
        self.is_visible = not self.is_visible
        if self.is_visible: self.show()
        else: self.hide()

    def paintEvent(self, event):
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        
        # Semi-transparent dark background
        painter.fillRect(self.rect(), QColor(0, 0, 0, 200))
        
        # Center Box
        box_w, box_h = 500, 450
        box_rect = QRect((self.width() - box_w) // 2, (self.height() - box_h) // 2, box_w, box_h)
        self.box_rect = box_rect
        
        painter.setBrush(QBrush(QColor(30, 30, 30, 240)))
        painter.setPen(QPen(QColor(0, 120, 215), 2))
        painter.drawRoundedRect(box_rect, 15, 15)
        
        # Close Button (X) Visual
        painter.setPen(QColor(255, 255, 255, 150))
        font = QFont("Microsoft JhengHei", 12, QFont.Weight.Bold)
        painter.setFont(font)
        self.close_btn_rect = QRect(box_rect.right() - 40, box_rect.top() + 10, 30, 30)
        painter.drawText(self.close_btn_rect, Qt.AlignmentFlag.AlignCenter, "✕")
        
        # Title
        painter.setPen(QColor(255, 255, 255))
        font = QFont("Microsoft JhengHei", 20, QFont.Weight.Bold)
        painter.setFont(font)
        painter.drawText(box_rect.adjusted(0, 20, 0, 0), Qt.AlignmentFlag.AlignHCenter | Qt.AlignmentFlag.AlignTop, "螢幕放大鏡 使用指南")
        
        # Instructions
        font.setPointSize(12)
        font.setBold(False)
        painter.setFont(font)
        instructions = [
            ("切換開關 (🔍)", "顯示 / 隱藏 放大鏡視窗 (Alt+Z)"),
            ("調整放大", "點擊 ➕ / ➖ 調整放大倍率"),
            ("調整尺寸", "點擊鏡頭圖示 ➕ / ➖ 調整視窗大小"),
            ("邊框顏色", "點擊調色盤圖示切換邊框顏色"),
            ("聚光燈 (💡)", "點擊燈泡圖示使背景變暗"),
            ("邊框粗細", "點擊 ➕ / ➖ 方塊圖示調整粗細"),
            ("雷射筆 (🔴)", "在放大區域顯示中心紅點"),
            ("切換形狀 (📐)", "切換形狀 (全圓 / 正方形)"),
            ("退出程式 (❌)", "點擊 ❌ 或按 ESC 關閉")
        ]
        
        y_off = 80
        for key, desc in instructions:
            painter.setPen(QPen(QColor(0, 150, 255)))
            painter.drawText(box_rect.adjusted(30, y_off, -30, 0), Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignTop, key)
            painter.setPen(QPen(QColor(200, 200, 200)))
            painter.drawText(box_rect.adjusted(30, y_off, -30, 0), Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignTop, desc)
            y_off += 45
            
        # Footer
        font.setPointSize(10)
        painter.setFont(font)
        painter.setPen(QPen(QColor(150, 150, 150)))
        painter.drawText(box_rect.adjusted(0, 0, 0, -20), Qt.AlignmentFlag.AlignHCenter | Qt.AlignmentFlag.AlignBottom, "點擊右上角 ✕ 或 ❓ 關閉指南")

    def mousePressEvent(self, event):
        if hasattr(self, 'close_btn_rect') and self.close_btn_rect.contains(event.pos()):
            self.toggle()
        else:
            # Fallback to toggle on any click if not on button, but maybe user just wants to close
            self.toggle()

    def keyPressEvent(self, event):
        self.toggle()

class FloatingToolbar(QWidget):
    def __init__(self, window_ref):
        super().__init__()
        self.window_ref = window_ref
        self.setWindowFlags(Qt.WindowType.FramelessWindowHint | Qt.WindowType.WindowStaysOnTopHint | Qt.WindowType.Tool)
        self.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground)
        
        self.is_expanded = False
        self.drag_pos = None
        
        # Layout container
        self.vbox = QVBoxLayout(self)
        self.vbox.setContentsMargins(0,0,0,0)
        self.vbox.setSpacing(0)

        # Toolbar Container
        self.toolbar_widget = QWidget()
        self.vbox.addWidget(self.toolbar_widget)

        self.main_layout = QHBoxLayout(self.toolbar_widget)
        self.main_layout.setContentsMargins(15, 10, 15, 10)
        self.main_layout.setSpacing(12)
        
        # Action Buttons
        self.btns = {
            "visibility": self.create_button("fa5s.search", "顯示/隱藏 放大鏡 (Alt+Z)", self.window_ref.toggle_visibility),
            "zoom_in": self.create_button("fa5s.plus", "放大畫面內容", self.window_ref.zoom_in),
            "zoom_out": self.create_button("fa5s.minus", "縮小畫面內容", self.window_ref.zoom_out),
            "size_plus": self.create_button("fa5s.expand", "增大視窗尺寸", lambda: self.window_ref.change_size(1)),
            "size_minus": self.create_button("fa5s.compress", "縮小視窗尺寸", lambda: self.window_ref.change_size(-1)),
            "color": self.create_button("fa5s.palette", "切換邊框顏色", self.window_ref.cycle_border_color),
            "spotlight": self.create_button("fa5s.lightbulb", "聚光燈效果", self.window_ref.toggle_spotlight),
            "width_plus": self.create_button("fa5s.plus-square", "增加邊框粗細", lambda: self.window_ref.change_border_width(1)),
            "width_minus": self.create_button("fa5s.minus-square", "減少邊框粗細", lambda: self.window_ref.change_border_width(-1)),
            "laser": self.create_button("fa5s.mouse-pointer", "雷射筆指位", self.window_ref.toggle_laser),
            "shape": self.create_button("fa5s.shapes", "切換 圓形/正方形", self.window_ref.toggle_shape),
            "help": self.create_button("fa5s.question-circle", "使用指南 (F1)", self.window_ref.show_help),
            "exit": self.create_button("fa5s.times", "退出程式 (Esc)", self.window_ref.close_app)
        }
        
        # Order of buttons
        self.btn_keys = ["visibility", "zoom_in", "zoom_out", "size_plus", "size_minus", "color", "spotlight", "width_plus", "width_minus", "laser", "shape", "help", "exit"]
        for key in self.btn_keys:
            self.main_layout.addWidget(self.btns[key])
        
        # Copyright Label
        self.copyright_label = QLabel("Copyright © Liyuchiutiger Gongminshen")
        self.copyright_label.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.copyright_label.setStyleSheet("""
            QLabel {
                color: rgba(255, 255, 255, 150);
                font-size: 10px;
                background: transparent;
                padding-bottom: 5px;
            }
        """)
        self.vbox.addWidget(self.copyright_label)
            
        # Initial Position: Top Center
        screen = QApplication.primaryScreen().geometry()
        self.adjustSize()
        self.move(screen.center().x() - self.width() // 2, 20)
        
        self.update_style()

    def create_button(self, icon_name, tooltip, callback):
        # Premium lookup for Font Awesome icons
        icon = qta.icon(icon_name, color='white', color_active='#0078D7')
        btn = QPushButton()
        btn.setIcon(icon)
        btn.setIconSize(QSize(22, 22))
        btn.setFixedSize(48, 48)
        btn.setToolTip(tooltip)
        btn.setCursor(Qt.CursorShape.PointingHandCursor)
        btn.clicked.connect(callback)
        btn.setStyleSheet("""
            QPushButton {
                background-color: rgba(60, 60, 60, 180);
                border-radius: 24px;
                border: 1px solid rgba(255, 255, 255, 30);
            }
            QPushButton:hover {
                background-color: rgba(0, 120, 215, 220);
                border: 1px solid rgba(255, 255, 255, 80);
            }
            QPushButton:pressed {
                background-color: rgba(0, 90, 160, 240);
                padding-top: 2px;
                padding-left: 2px;
            }
        """)
        return btn

    def update_button_states(self):
        # Visibility
        v_color = "rgba(0, 120, 215, 220)" if self.window_ref.is_visible else "rgba(60, 60, 60, 180)"
        self.btns["visibility"].setStyleSheet(self.get_btn_style(v_color))
        
        # Laser
        l_color = "rgba(255, 0, 0, 200)" if self.window_ref.is_laser else "rgba(60, 60, 60, 180)"
        self.btns["laser"].setStyleSheet(self.get_btn_style(l_color))
        
        # Spotlight
        s_color = "rgba(0, 120, 215, 220)" if self.window_ref.is_spotlight else "rgba(60, 60, 60, 180)"
        self.btns["spotlight"].setStyleSheet(self.get_btn_style(s_color))
        
        # Shape
        shape_icon = "fa5s.square" if self.window_ref.shape_type == "square" else "fa5s.circle"
        self.btns["shape"].setIcon(qta.icon(shape_icon, color='white', color_active='#0078D7'))

    def get_btn_style(self, bg_color):
        return f"""
            QPushButton {{
                background-color: {bg_color};
                border-radius: 24px;
                border: 1px solid rgba(255, 255, 255, 30);
            }}
            QPushButton:hover {{
                background-color: rgba(0, 120, 215, 240);
                border: 1px solid rgba(255, 255, 255, 80);
            }}
            QPushButton:pressed {{
                background-color: rgba(0, 90, 160, 240);
                padding-top: 2px;
                padding-left: 2px;
            }}
        """

    def update_style(self):
        self.setStyleSheet("""
            FloatingToolbar {
                background: transparent;
            }
            QWidget#toolbar_widget {
                background-color: rgba(25, 25, 25, 120);
                border-radius: 30px;
                border: 1px solid rgba(255, 255, 255, 20);
            }
        """)
        self.setObjectName("FloatingToolbar")
        self.toolbar_widget.setObjectName("toolbar_widget")
        self.toolbar_widget.setCursor(Qt.CursorShape.SizeAllCursor)

    def mousePressEvent(self, event):
        if event.button() == Qt.MouseButton.LeftButton:
            self.drag_pos = event.globalPosition().toPoint() - self.frameGeometry().topLeft()
            event.accept()

    def mouseMoveEvent(self, event):
        if event.buttons() & Qt.MouseButton.LeftButton:
            self.move(event.globalPosition().toPoint() - self.drag_pos)
            event.accept()

class MagnifierApp:
    def __init__(self):
        if hasattr(Qt.ApplicationAttribute, 'AA_EnableHighDpiScaling'):
            QApplication.setAttribute(Qt.ApplicationAttribute.AA_EnableHighDpiScaling, True)
        if hasattr(Qt.ApplicationAttribute, 'AA_UseHighDpiPixmaps'):
            QApplication.setAttribute(Qt.ApplicationAttribute.AA_UseHighDpiPixmaps, True)
            
        self.app = QApplication(sys.argv)
        self.window = MagnifierWindow()
        self.window.app_instance = self
        
        # Floating Toolbar
        self.toolbar = FloatingToolbar(self.window)
        self.window.toolbar = self.toolbar
        self.toolbar.show()
        self.toolbar.update_button_states()
        
        # Global Hotkeys Listener
        self.listener = keyboard.GlobalHotKeys({
            '<alt>+z': self.window.toggle_visibility
        })
        self.listener.start()
        
        # Show help only on manual request (removed auto-help)
        
        # Tray Icon
        self.tray = QSystemTrayIcon()
        self.tray.setToolTip("螢幕放大鏡 (老師專屬版)")
        self.tray.setIcon(self.app.style().standardIcon(self.app.style().StandardPixmap.SP_ComputerIcon))
        
        menu = QMenu()
        title_action = QAction("螢幕放大鏡 教師專用版", menu)
        title_action.setEnabled(False)
        menu.addAction(title_action)
        menu.addSeparator()
        
        toggle_action = QAction("顯示/隱藏", menu)
        toggle_action.triggered.connect(self.window.toggle_visibility)
        menu.addAction(toggle_action)
        
        help_action = QAction("查看指南", menu)
        help_action.triggered.connect(self.window.show_help)
        menu.addAction(help_action)
        
        menu.addSeparator()
        exit_action = QAction("退出 (Esc)", menu)
        exit_action.triggered.connect(self.window.close_app)
        menu.addAction(exit_action)
        
        self.tray.setContextMenu(menu)
        self.tray.show()

    def exit_app(self):
        if hasattr(self, 'listener'):
            self.listener.stop()
        if hasattr(self, 'tray'):
            self.tray.hide()
        QApplication.quit()

    def run(self):
        sys.exit(self.app.exec())

if __name__ == "__main__":
    app = MagnifierApp()
    app.run()
