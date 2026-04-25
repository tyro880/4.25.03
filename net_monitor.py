#!/usr/bin/env python3
# -*- coding: utf-8 -*-
import sys
import os
import time
import psutil
from PyQt5.QtWidgets import (
    QApplication, QWidget, QLabel, QVBoxLayout, QHBoxLayout,
    QMenu, QAction
)
from PyQt5.QtCore import Qt, QTimer, QPoint, QSettings
from PyQt5.QtGui import QFont, QColor, QPainter, QBrush, QPen


class ProcessNetworkTracker:
    """进程网络实时监控器"""
    
    def __init__(self):
        self.last_process_io = {}
        self.last_time = time.time()
    
    def get_process_speeds(self):
        """获取各进程的实时上传/下载速度"""
        current_time = time.time()
        time_delta = current_time - self.last_time
        
        if time_delta < 0.5:
            time_delta = 1.0
        
        current_process_io = {}
        process_speeds = []
        
        for proc in psutil.process_iter(['pid', 'name']):
            try:
                pid = proc.info['pid']
                name = proc.info['name']
                
                try:
                    proc_io = proc.io_counters()
                    read_bytes = proc_io.read_bytes
                    write_bytes = proc_io.write_bytes
                except (psutil.AccessDenied, psutil.NoSuchProcess):
                    continue
                
                current_process_io[pid] = {
                    'name': name,
                    'read_bytes': read_bytes,
                    'write_bytes': write_bytes
                }
                
                if pid in self.last_process_io:
                    last_io = self.last_process_io[pid]
                    download_speed = (read_bytes - last_io['read_bytes']) / time_delta
                    upload_speed = (write_bytes - last_io['write_bytes']) / time_delta
                    
                    if download_speed > 10 or upload_speed > 10:
                        process_speeds.append({
                            'pid': pid,
                            'name': name,
                            'upload_speed': upload_speed,
                            'download_speed': download_speed,
                            'total_speed': upload_speed + download_speed
                        })
                        
            except (psutil.NoSuchProcess, psutil.AccessDenied, psutil.ZombieProcess):
                continue
        
        self.last_process_io = current_process_io
        self.last_time = current_time
        
        process_speeds.sort(key=lambda x: x['total_speed'], reverse=True)
        return process_speeds[:10]


class NetworkMonitor:
    """网络数据监控类"""
    
    def __init__(self):
        self.last_upload = 0
        self.last_download = 0
        self.last_time = time.time()
        self.today_upload = 0
        self.today_download = 0
        self.initial_upload = 0
        self.initial_download = 0
        self._initialized = False
        self.process_tracker = ProcessNetworkTracker()
    
    def init_initial_stats(self):
        """初始化初始统计值"""
        if not self._initialized:
            net_io = psutil.net_io_counters()
            self.initial_upload = net_io.bytes_sent
            self.initial_download = net_io.bytes_recv
            self.last_upload = net_io.bytes_sent
            self.last_download = net_io.bytes_recv
            self.last_time = time.time()
            self._initialized = True
    
    def get_speed(self):
        """获取当前网速（上传、下载）"""
        self.init_initial_stats()
        
        current_time = time.time()
        time_delta = current_time - self.last_time
        
        if time_delta < 0.1:
            return 0, 0
        
        net_io = psutil.net_io_counters()
        current_upload = net_io.bytes_sent
        current_download = net_io.bytes_recv
        
        upload_speed = (current_upload - self.last_upload) / time_delta
        download_speed = (current_download - self.last_download) / time_delta
        
        self.today_upload = current_upload - self.initial_upload
        self.today_download = current_download - self.initial_download
        
        self.last_upload = current_upload
        self.last_download = current_download
        self.last_time = current_time
        
        return upload_speed, download_speed
    
    def get_total_traffic(self):
        """获取今日总流量"""
        return self.today_upload + self.today_download
    
    def get_process_speeds(self):
        """获取各进程的实时网速"""
        return self.process_tracker.get_process_speeds()
    
    def get_connection_count(self):
        """获取当前连接数"""
        try:
            connections = psutil.net_connections()
            return len(connections)
        except:
            return 0


class DetailPanel(QWidget):
    """详细信息面板"""
    
    def __init__(self, parent=None):
        super().__init__(parent)
        self.setWindowFlags(Qt.Tool | Qt.FramelessWindowHint | Qt.WindowStaysOnTopHint)
        self.setAttribute(Qt.WA_TranslucentBackground)
        self.setFixedSize(350, 400)
        
        self._init_ui()
    
    def _init_ui(self):
        layout = QVBoxLayout(self)
        layout.setContentsMargins(20, 15, 20, 15)
        layout.setSpacing(10)
        
        # 连接数标题
        self.connection_label = QLabel("当前连接数：0")
        connection_font = QFont("微软雅黑", 12, QFont.Bold)
        self.connection_label.setFont(connection_font)
        self.connection_label.setStyleSheet("color: #ffffff;")
        self.connection_label.setAlignment(Qt.AlignCenter)
        layout.addWidget(self.connection_label)
        
        # 分隔线
        separator = QLabel("─" * 45)
        separator.setStyleSheet("color: #3498db;")
        separator.setAlignment(Qt.AlignCenter)
        layout.addWidget(separator)
        
        # 进程列表标题
        header_layout = QHBoxLayout()
        
        proc_title = QLabel("进程名")
        proc_title.setFont(QFont("微软雅黑", 10, QFont.Bold))
        proc_title.setStyleSheet("color: #ffffff;")
        
        upload_title = QLabel("上传")
        upload_title.setFont(QFont("微软雅黑", 10, QFont.Bold))
        upload_title.setStyleSheet("color: #4ecca3;")
        upload_title.setAlignment(Qt.AlignCenter)
        
        download_title = QLabel("下载")
        download_title.setFont(QFont("微软雅黑", 10, QFont.Bold))
        download_title.setStyleSheet("color: #3498db;")
        download_title.setAlignment(Qt.AlignCenter)
        
        header_layout.addWidget(proc_title, 3)
        header_layout.addWidget(upload_title, 2)
        header_layout.addWidget(download_title, 2)
        
        layout.addLayout(header_layout)
        
        # 进程列表
        self.process_widgets = []
        for i in range(10):
            row_layout = QHBoxLayout()
            
            name_label = QLabel("--")
            name_label.setFont(QFont("微软雅黑", 9))
            name_label.setStyleSheet("color: #cccccc;")
            name_label.setMaximumWidth(160)
            
            upload_label = QLabel("--")
            upload_label.setFont(QFont("微软雅黑", 9))
            upload_label.setStyleSheet("color: #4ecca3;")
            upload_label.setAlignment(Qt.AlignCenter)
            
            download_label = QLabel("--")
            download_label.setFont(QFont("微软雅黑", 9))
            download_label.setStyleSheet("color: #3498db;")
            download_label.setAlignment(Qt.AlignCenter)
            
            row_layout.addWidget(name_label, 3)
            row_layout.addWidget(upload_label, 2)
            row_layout.addWidget(download_label, 2)
            
            layout.addLayout(row_layout)
            
            self.process_widgets.append({
                'name': name_label,
                'upload': upload_label,
                'download': download_label
            })
        
        layout.addStretch()
    
    def _format_speed_simple(self, bytes_per_sec):
        """简单格式化网速"""
        if bytes_per_sec < 1024:
            return f"{bytes_per_sec:.1f} B/s"
        elif bytes_per_sec < 1024 * 1024:
            return f"{bytes_per_sec / 1024:.1f} KB/s"
        else:
            return f"{bytes_per_sec / (1024 * 1024):.1f} MB/s"
    
    def update_details(self, connection_count, processes):
        """更新详细信息"""
        self.connection_label.setText(f"当前连接数：{connection_count}")
        
        for i, widgets in enumerate(self.process_widgets):
            if i < len(processes):
                proc = processes[i]
                
                name = proc['name']
                if len(name) > 12:
                    name = name[:10] + "..."
                widgets['name'].setText(name)
                
                upload_str = self._format_speed_simple(proc['upload_speed'])
                widgets['upload'].setText(f"▲{upload_str}")
                
                download_str = self._format_speed_simple(proc['download_speed'])
                widgets['download'].setText(f"▼{download_str}")
            else:
                widgets['name'].setText("--")
                widgets['upload'].setText("--")
                widgets['download'].setText("--")
    
    def show_at(self, pos):
        """在指定位置显示面板"""
        self.move(pos)
        self.show()
    
    def paintEvent(self, event):
        """绘制背景"""
        painter = QPainter(self)
        painter.setRenderHint(QPainter.Antialiasing)
        
        # 背景色 #1a1a2e，透明度 85%
        brush = QBrush(QColor(26, 26, 46, 217))
        painter.setBrush(brush)
        painter.setPen(Qt.NoPen)
        
        rect = self.rect().adjusted(1, 1, -1, -1)
        painter.drawRoundedRect(rect, 12, 12)
        
        # 边框
        pen = QPen(QColor(52, 152, 219, 100), 1)
        painter.setPen(pen)
        painter.drawRoundedRect(rect, 12, 12)


class NetMonitorWidget(QWidget):
    """主悬浮窗"""
    
    def __init__(self):
        super().__init__()
        
        self.settings = QSettings("NetMonitor", "NetMonitor")
        self.opacity = self.settings.value("opacity", 0.85, type=float)
        self.auto_start = self.settings.value("auto_start", False, type=bool)
        
        self.network_monitor = NetworkMonitor()
        
        self.dragging = False
        self.drag_position = QPoint()
        self.normal_opacity = self.opacity
        
        self.detail_panel = None
        self.detail_timer = QTimer(self)
        self.detail_timer.setSingleShot(True)
        self.detail_timer.timeout.connect(self._hide_detail_panel)
        
        self._init_ui()
        self._init_window()
        self._init_timer()
        self._load_position()
    
    def _init_ui(self):
        """初始化UI"""
        self.setFixedSize(280, 120)
        self.setAttribute(Qt.WA_TranslucentBackground)
        
        main_layout = QVBoxLayout(self)
        main_layout.setContentsMargins(15, 12, 15, 12)
        main_layout.setSpacing(8)
        
        # 速度显示区域
        speed_layout = QHBoxLayout()
        
        # 左侧：上传速度
        upload_layout = QVBoxLayout()
        
        upload_title = QLabel("上传")
        upload_title.setFont(QFont("微软雅黑", 10))
        upload_title.setStyleSheet("color: #cccccc;")
        upload_title.setAlignment(Qt.AlignLeft)
        
        self.upload_label = QLabel("▲ 0.00 KB/s")
        upload_font = QFont("微软雅黑", 16, QFont.Bold)
        self.upload_label.setFont(upload_font)
        self.upload_label.setStyleSheet("color: #4ecca3;")
        self.upload_label.setAlignment(Qt.AlignLeft)
        
        upload_layout.addWidget(upload_title)
        upload_layout.addWidget(self.upload_label)
        
        # 右侧：下载速度
        download_layout = QVBoxLayout()
        
        download_title = QLabel("下载")
        download_title.setFont(QFont("微软雅黑", 10))
        download_title.setStyleSheet("color: #cccccc;")
        download_title.setAlignment(Qt.AlignRight)
        
        self.download_label = QLabel("▼ 0.00 KB/s")
        download_font = QFont("微软雅黑", 16, QFont.Bold)
        self.download_label.setFont(download_font)
        self.download_label.setStyleSheet("color: #3498db;")
        self.download_label.setAlignment(Qt.AlignRight)
        
        download_layout.addWidget(download_title)
        download_layout.addWidget(self.download_label)
        
        speed_layout.addLayout(upload_layout)
        speed_layout.addStretch()
        speed_layout.addLayout(download_layout)
        
        main_layout.addLayout(speed_layout)
        
        # 分隔线
        separator = QLabel("─" * 35)
        separator.setStyleSheet("color: #3498db;")
        separator.setAlignment(Qt.AlignCenter)
        main_layout.addWidget(separator)
        
        # 今日流量
        self.traffic_label = QLabel("今日已用 0.00 MB")
        traffic_font = QFont("微软雅黑", 12)
        self.traffic_label.setFont(traffic_font)
        self.traffic_label.setStyleSheet("color: #ffffff;")
        self.traffic_label.setAlignment(Qt.AlignCenter)
        
        main_layout.addWidget(self.traffic_label)
        
        self.setMouseTracking(True)
    
    def _init_window(self):
        """初始化窗口属性"""
        self.setWindowFlags(
            Qt.FramelessWindowHint | 
            Qt.WindowStaysOnTopHint | 
            Qt.Tool
        )
        self.setAttribute(Qt.WA_TranslucentBackground)
        self.setWindowOpacity(self.opacity)
        self.setWindowTitle("Net Monitor")
    
    def _init_timer(self):
        """初始化定时器"""
        self.timer = QTimer(self)
        self.timer.timeout.connect(self._update_stats)
        self.timer.start(1000)
    
    def _format_speed(self, bytes_per_sec):
        """格式化网速"""
        if bytes_per_sec < 1024:
            return f"{bytes_per_sec:.2f} B/s"
        elif bytes_per_sec < 1024 * 1024:
            return f"{bytes_per_sec / 1024:.2f} KB/s"
        else:
            return f"{bytes_per_sec / (1024 * 1024):.2f} MB/s"
    
    def _format_traffic(self, bytes_total):
        """格式化流量"""
        if bytes_total < 1024 * 1024:
            return f"{bytes_total / 1024:.2f} KB", False
        elif bytes_total < 1024 * 1024 * 1024:
            return f"{bytes_total / (1024 * 1024):.2f} MB", False
        else:
            return f"{bytes_total / (1024 * 1024 * 1024):.2f} GB", True
    
    def _update_stats(self):
        """更新统计数据"""
        upload_speed, download_speed = self.network_monitor.get_speed()
        total_traffic = self.network_monitor.get_total_traffic()
        
        upload_str = self._format_speed(upload_speed)
        self.upload_label.setText(f"▲ {upload_str}")
        
        download_str = self._format_speed(download_speed)
        self.download_label.setText(f"▼ {download_str}")
        
        traffic_str, is_over_1gb = self._format_traffic(total_traffic)
        self.traffic_label.setText(f"今日已用 {traffic_str}")
        
        if is_over_1gb:
            self.traffic_label.setStyleSheet("color: #ff9933;")
        else:
            self.traffic_label.setStyleSheet("color: #ffffff;")
        
        if self.detail_panel and self.detail_panel.isVisible():
            processes = self.network_monitor.get_process_speeds()
            connection_count = self.network_monitor.get_connection_count()
            self.detail_panel.update_details(connection_count, processes)
    
    def _save_position(self):
        """保存窗口位置"""
        self.settings.setValue("position", self.pos())
    
    def _load_position(self):
        """加载窗口位置"""
        position = self.settings.value("position")
        if position:
            self.move(position)
    
    def paintEvent(self, event):
        """绘制背景"""
        painter = QPainter(self)
        painter.setRenderHint(QPainter.Antialiasing)
        
        # 背景色 #1a1a2e
        brush = QBrush(QColor(26, 26, 46, 230))
        painter.setBrush(brush)
        painter.setPen(Qt.NoPen)
        
        rect = self.rect().adjusted(1, 1, -1, -1)
        painter.drawRoundedRect(rect, 12, 12)
        
        # 边框
        pen = QPen(QColor(52, 152, 219, 80), 1)
        painter.setPen(pen)
        painter.drawRoundedRect(rect, 12, 12)
    
    def mousePressEvent(self, event):
        """鼠标按下事件"""
        if event.button() == Qt.LeftButton:
            self.dragging = True
            self.drag_position = event.globalPos() - self.frameGeometry().topLeft()
            self.setWindowOpacity(self.normal_opacity * 0.5)
            event.accept()
    
    def mouseMoveEvent(self, event):
        """鼠标移动事件"""
        if self.dragging:
            self.move(event.globalPos() - self.drag_position)
            event.accept()
    
    def mouseReleaseEvent(self, event):
        """鼠标释放事件"""
        if event.button() == Qt.LeftButton:
            self.dragging = False
            self.setWindowOpacity(self.normal_opacity)
            self._save_position()
            event.accept()
    
    def enterEvent(self, event):
        """鼠标进入事件"""
        self.detail_timer.stop()
        self.setWindowOpacity(1.0)
        self._show_detail_panel()
    
    def leaveEvent(self, event):
        """鼠标离开事件"""
        self.setWindowOpacity(self.normal_opacity)
        self.detail_timer.start(300)
    
    def _show_detail_panel(self):
        """显示详细面板"""
        if self.detail_panel is None:
            self.detail_panel = DetailPanel()
        
        processes = self.network_monitor.get_process_speeds()
        connection_count = self.network_monitor.get_connection_count()
        
        self.detail_panel.update_details(connection_count, processes)
        
        panel_pos = self.pos()
        panel_pos.setX(panel_pos.x() + self.width() + 10)
        panel_pos.setY(panel_pos.y())
        
        screen = QApplication.primaryScreen().geometry()
        if panel_pos.x() + 350 > screen.width():
            panel_pos.setX(self.pos().x() - 360)
        
        self.detail_panel.show_at(panel_pos)
    
    def _hide_detail_panel(self):
        """隐藏详细面板"""
        if self.detail_panel:
            self.detail_panel.hide()
    
    def contextMenuEvent(self, event):
        """右键菜单"""
        menu = QMenu(self)
        menu.setStyleSheet("""
            QMenu {
                background-color: rgba(26, 26, 46, 240);
                border: 1px solid rgba(52, 152, 219, 100);
                border-radius: 8px;
                padding: 5px;
            }
            QMenu::item {
                padding: 8px 25px;
                color: #ffffff;
                border-radius: 5px;
                font-family: "微软雅黑";
                font-size: 12px;
            }
            QMenu::item:selected {
                background-color: rgba(52, 152, 219, 150);
                color: #ffffff;
            }
            QMenu::separator {
                height: 1px;
                background-color: rgba(52, 152, 219, 80);
                margin: 5px 10px;
            }
        """)
        
        auto_start_action = QAction("开机自启", self)
        auto_start_action.setCheckable(True)
        auto_start_action.setChecked(self.auto_start)
        auto_start_action.triggered.connect(self._toggle_auto_start)
        menu.addAction(auto_start_action)
        
        opacity_menu = menu.addMenu("透明度")
        opacity_menu.setStyleSheet("""
            QMenu {
                background-color: rgba(26, 26, 46, 240);
                border: 1px solid rgba(52, 152, 219, 100);
                border-radius: 8px;
                padding: 5px;
            }
            QMenu::item {
                padding: 8px 25px;
                color: #ffffff;
                border-radius: 5px;
                font-family: "微软雅黑";
                font-size: 12px;
            }
            QMenu::item:selected {
                background-color: rgba(52, 152, 219, 150);
                color: #ffffff;
            }
        """)
        
        opacity_values = [0.5, 0.75, 1.0]
        opacity_labels = ["50%", "75%", "100%"]
        
        for val, label in zip(opacity_values, opacity_labels):
            action = QAction(label, self)
            action.setCheckable(True)
            action.setChecked(abs(self.opacity - val) < 0.01)
            action.triggered.connect(lambda checked, o=val: self._set_opacity(o))
            opacity_menu.addAction(action)
        
        menu.addSeparator()
        
        exit_action = QAction("退出", self)
        exit_action.triggered.connect(self.close)
        menu.addAction(exit_action)
        
        menu.exec_(event.globalPos())
    
    def _toggle_auto_start(self, checked):
        """切换开机自启"""
        self.auto_start = checked
        self.settings.setValue("auto_start", checked)
        
        if sys.platform == "win32":
            import winreg
            key_path = r"Software\Microsoft\Windows\CurrentVersion\Run"
            app_path = os.path.abspath(sys.argv[0])
            
            try:
                key = winreg.OpenKey(winreg.HKEY_CURRENT_USER, key_path, 0, winreg.KEY_SET_VALUE)
                if checked:
                    winreg.SetValueEx(key, "NetMonitor", 0, winreg.REG_SZ, app_path)
                else:
                    try:
                        winreg.DeleteValue(key, "NetMonitor")
                    except:
                        pass
                winreg.CloseKey(key)
            except Exception as e:
                print(f"设置开机自启失败: {e}")
    
    def _set_opacity(self, opacity):
        """设置透明度"""
        self.opacity = opacity
        self.normal_opacity = opacity
        self.setWindowOpacity(opacity)
        self.settings.setValue("opacity", opacity)


def main():
    app = QApplication(sys.argv)
    
    app.setStyle("Fusion")
    
    monitor = NetMonitorWidget()
    monitor.show()
    
    sys.exit(app.exec_())


if __name__ == "__main__":
    main()
