#!/usr/bin/env python3
# -*- coding: utf-8 -*-
import sys
import os
import json
import time
import psutil
from PyQt5.QtWidgets import (
    QApplication, QWidget, QLabel, QVBoxLayout, QHBoxLayout,
    QMenu, QAction, QSlider, QDialog, QVBoxLayout as QVBox,
    QLabel as QL
)
from PyQt5.QtCore import Qt, QTimer, QPoint, QSettings
from PyQt5.QtGui import QFont, QColor, QPalette, QPainter, QBrush, QPen
from PyQt5.QtWidgets import QGraphicsDropShadowEffect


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
    
    def get_process_network_usage(self):
        """获取各进程的网络使用情况"""
        processes = []
        for proc in psutil.process_iter(['pid', 'name']):
            try:
                proc_io = proc.io_counters()
                processes.append({
                    'pid': proc.info['pid'],
                    'name': proc.info['name'],
                    'read_bytes': proc_io.read_bytes,
                    'write_bytes': proc_io.write_bytes
                })
            except (psutil.NoSuchProcess, psutil.AccessDenied, psutil.ZombieProcess):
                continue
        
        processes.sort(key=lambda x: x['read_bytes'] + x['write_bytes'], reverse=True)
        return processes[:10]
    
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
        self.setMinimumSize(300, 400)
        
        self._init_ui()
    
    def _init_ui(self):
        layout = QVBoxLayout(self)
        layout.setContentsMargins(15, 15, 15, 15)
        layout.setSpacing(10)
        
        # 标题
        title_label = QLabel("详细信息")
        title_font = QFont("Consolas", 12, QFont.Bold)
        title_label.setFont(title_font)
        title_label.setStyleSheet("color: #00ff88;")
        layout.addWidget(title_label)
        
        # 连接数
        self.connection_label = QLabel("当前连接数: 0")
        connection_font = QFont("Consolas", 10)
        self.connection_label.setFont(connection_font)
        self.connection_label.setStyleSheet("color: #a0a0a0;")
        layout.addWidget(self.connection_label)
        
        # 分隔线
        separator = QLabel("─" * 40)
        separator.setStyleSheet("color: #404040;")
        layout.addWidget(separator)
        
        # 进程列表标题
        proc_title = QLabel("进程网络使用排行")
        proc_title_font = QFont("Consolas", 10, QFont.Bold)
        proc_title.setFont(proc_title_font)
        proc_title.setStyleSheet("color: #60a0ff;")
        layout.addWidget(proc_title)
        
        # 进程列表
        self.process_labels = []
        for i in range(10):
            label = QLabel(f"{i+1}. --")
            label.setFont(QFont("Consolas", 9))
            label.setStyleSheet("color: #c0c0c0;")
            layout.addWidget(label)
            self.process_labels.append(label)
        
        layout.addStretch()
        
        # 设置样式
        self.setStyleSheet("""
            DetailPanel {
                background-color: rgba(20, 20, 30, 220);
                border-radius: 12px;
                border: 1px solid rgba(100, 100, 120, 100);
            }
        """)
    
    def update_details(self, connection_count, processes):
        """更新详细信息"""
        self.connection_label.setText(f"当前连接数: {connection_count}")
        
        for i, label in enumerate(self.process_labels):
            if i < len(processes):
                proc = processes[i]
                total_bytes = proc['read_bytes'] + proc['write_bytes']
                total_mb = total_bytes / (1024 * 1024)
                label.setText(f"{i+1}. {proc['name'][:20]:<20} {total_mb:.2f} MB")
            else:
                label.setText(f"{i+1}. --")
    
    def show_at(self, pos):
        """在指定位置显示面板"""
        self.move(pos)
        self.show()


class NetMonitorWidget(QWidget):
    """主悬浮窗"""
    
    def __init__(self):
        super().__init__()
        
        # 配置
        self.settings = QSettings("NetMonitor", "NetMonitor")
        self.opacity = self.settings.value("opacity", 0.9, type=float)
        self.auto_start = self.settings.value("auto_start", False, type=bool)
        
        # 网络监控
        self.network_monitor = NetworkMonitor()
        
        # 拖动相关
        self.dragging = False
        self.drag_position = QPoint()
        
        # 详细面板
        self.detail_panel = None
        
        # 初始化UI
        self._init_ui()
        self._init_window()
        self._init_timer()
        self._load_position()
    
    def _init_ui(self):
        """初始化UI"""
        self.setFixedSize(200, 80)
        self.setAttribute(Qt.WA_TranslucentBackground)
        
        # 主布局
        main_layout = QVBoxLayout(self)
        main_layout.setContentsMargins(10, 8, 10, 8)
        main_layout.setSpacing(5)
        
        # 上排：上传和下载速度
        speed_layout = QHBoxLayout()
        
        # 上传速度
        self.upload_label = QLabel("▲ 0.00 KB/s")
        upload_font = QFont("Consolas", 11, QFont.Bold)
        self.upload_label.setFont(upload_font)
        self.upload_label.setStyleSheet("color: #00ff88;")
        self.upload_label.setAlignment(Qt.AlignLeft | Qt.AlignVCenter)
        
        # 下载速度
        self.download_label = QLabel("▼ 0.00 KB/s")
        download_font = QFont("Consolas", 11, QFont.Bold)
        self.download_label.setFont(download_font)
        self.download_label.setStyleSheet("color: #60a0ff;")
        self.download_label.setAlignment(Qt.AlignRight | Qt.AlignVCenter)
        
        speed_layout.addWidget(self.upload_label)
        speed_layout.addStretch()
        speed_layout.addWidget(self.download_label)
        
        main_layout.addLayout(speed_layout)
        
        # 中间：今日流量
        self.traffic_label = QLabel("今日已用 0.00 MB")
        traffic_font = QFont("Consolas", 10)
        self.traffic_label.setFont(traffic_font)
        self.traffic_label.setStyleSheet("color: #c0c0c0;")
        self.traffic_label.setAlignment(Qt.AlignCenter)
        
        main_layout.addWidget(self.traffic_label)
        
        # 设置鼠标追踪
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
        self.timer.start(1000)  # 每秒刷新
    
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
        
        # 更新上传速度
        upload_str = self._format_speed(upload_speed)
        self.upload_label.setText(f"▲ {upload_str}")
        
        # 更新下载速度
        download_str = self._format_speed(download_speed)
        self.download_label.setText(f"▼ {download_str}")
        
        # 更新今日流量
        traffic_str, is_over_1gb = self._format_traffic(total_traffic)
        self.traffic_label.setText(f"今日已用 {traffic_str}")
        
        if is_over_1gb:
            self.traffic_label.setStyleSheet("color: #ff9933;")
        else:
            self.traffic_label.setStyleSheet("color: #c0c0c0;")
    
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
        
        # 绘制圆角背景
        brush = QBrush(QColor(20, 20, 30, 200))
        painter.setBrush(brush)
        painter.setPen(Qt.NoPen)
        
        # 绘制圆角矩形
        rect = self.rect().adjusted(1, 1, -1, -1)
        painter.drawRoundedRect(rect, 12, 12)
        
        # 绘制边框
        pen = QPen(QColor(100, 100, 120, 100), 1)
        painter.setPen(pen)
        painter.drawRoundedRect(rect, 12, 12)
    
    def mousePressEvent(self, event):
        """鼠标按下事件"""
        if event.button() == Qt.LeftButton:
            self.dragging = True
            self.drag_position = event.globalPos() - self.frameGeometry().topLeft()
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
            self._save_position()
            event.accept()
    
    def enterEvent(self, event):
        """鼠标进入事件"""
        self.setWindowOpacity(1.0)
        self._show_detail_panel()
    
    def leaveEvent(self, event):
        """鼠标离开事件"""
        self.setWindowOpacity(self.opacity)
        self._hide_detail_panel()
    
    def _show_detail_panel(self):
        """显示详细面板"""
        if self.detail_panel is None:
            self.detail_panel = DetailPanel()
        
        # 获取进程信息和连接数
        processes = self.network_monitor.get_process_network_usage()
        connection_count = self.network_monitor.get_connection_count()
        
        self.detail_panel.update_details(connection_count, processes)
        
        # 计算面板位置（在主窗口右侧）
        panel_pos = self.pos()
        panel_pos.setX(panel_pos.x() + self.width() + 10)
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
                background-color: rgba(30, 30, 40, 230);
                border: 1px solid rgba(100, 100, 120, 100);
                border-radius: 8px;
                padding: 5px;
            }
            QMenu::item {
                padding: 8px 25px;
                color: #c0c0c0;
                border-radius: 5px;
            }
            QMenu::item:selected {
                background-color: rgba(80, 80, 100, 150);
                color: #ffffff;
            }
            QMenu::separator {
                height: 1px;
                background-color: rgba(80, 80, 100, 100);
                margin: 5px 10px;
            }
        """)
        
        # 开机自启
        auto_start_action = QAction("开机自启", self)
        auto_start_action.setCheckable(True)
        auto_start_action.setChecked(self.auto_start)
        auto_start_action.triggered.connect(self._toggle_auto_start)
        menu.addAction(auto_start_action)
        
        # 透明度调节
        opacity_menu = menu.addMenu("透明度")
        for opacity in [0.5, 0.6, 0.7, 0.8, 0.9, 1.0]:
            action = QAction(f"{int(opacity * 100)}%", self)
            action.setCheckable(True)
            action.setChecked(abs(self.opacity - opacity) < 0.01)
            action.triggered.connect(lambda checked, o=opacity: self._set_opacity(o))
            opacity_menu.addAction(action)
        
        menu.addSeparator()
        
        # 退出
        exit_action = QAction("退出", self)
        exit_action.triggered.connect(self.close)
        menu.addAction(exit_action)
        
        menu.exec_(event.globalPos())
    
    def _toggle_auto_start(self, checked):
        """切换开机自启"""
        self.auto_start = checked
        self.settings.setValue("auto_start", checked)
        
        # Windows 开机自启设置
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
        self.setWindowOpacity(opacity)
        self.settings.setValue("opacity", opacity)


def main():
    app = QApplication(sys.argv)
    
    # 设置应用样式
    app.setStyle("Fusion")
    
    # 创建主窗口
    monitor = NetMonitorWidget()
    monitor.show()
    
    sys.exit(app.exec_())


if __name__ == "__main__":
    main()
