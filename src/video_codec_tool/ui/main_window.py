from PySide6.QtWidgets import (
    QMainWindow, QWidget, QVBoxLayout, QHBoxLayout, QPushButton, QLabel,
    QLineEdit, QComboBox, QCheckBox, QProgressBar, QMessageBox, QGroupBox,
    QFileDialog, QSpinBox, QDoubleSpinBox, QTabWidget, QTextEdit, QSplitter, QSlider
)
from PySide6.QtCore import Qt, QThread, Signal, QUrl, QSettings, QProcess, QTimer
from PySide6.QtGui import QIcon, QFont, QDesktopServices, QPalette, QColor, QTextCursor
from PySide6.QtWidgets import QDialog, QVBoxLayout, QTextEdit, QPushButton, QHBoxLayout, QApplication
from pathlib import Path
import os
import sys
import tempfile
import cv2
import datetime

from ..core.codec_engine import CodecEngine
from ..utils.file_utils import FileUtils


class EncodeThread(QThread):
    """编码线程"""
    progress_update = Signal(int, str)
    encode_complete = Signal(dict)

    def __init__(self, codec_engine, image_paths, output_path, params):
        super().__init__()
        self.codec_engine = codec_engine
        self.image_paths = image_paths
        self.output_path = output_path
        self.params = params

    def run(self):
        """执行编码"""
        total_images = len(self.image_paths)
        
        # 开始编码
        self.progress_update.emit(0, "准备编码...")
        
        # 启动后台编码任务
        import threading
        import time
        result_container = [None]
        
        def encode_task():
            result_container[0] = self.codec_engine.encode_images_to_video(
                self.image_paths,
                self.output_path,
                codec=self.params.get('codec', 'libx264'),
                bit_depth=self.params.get('bit_depth', 8),
                quality=self.params.get('quality', 23),
                fps=self.params.get('fps', 30),
                resolution=self.params.get('resolution')
            )
        
        encode_thread = threading.Thread(target=encode_task)
        encode_thread.start()
        
        # 模拟进度（因为ffmpeg编码进度难以精确获取）
        start_time = time.time()
        while encode_thread.is_alive():
            elapsed = time.time() - start_time
            # 估算进度：假设每帧处理需要一定时间
            estimated_progress = min(int((elapsed / (total_images * 0.1)) * 100), 95)
            self.progress_update.emit(estimated_progress, f"正在编码... {total_images} 张图片")
            time.sleep(0.5)
        
        encode_thread.join()
        result = result_container[0]
        
        # 完成
        self.progress_update.emit(100, "编码完成")
        self.encode_complete.emit(result)


class DecodeThread(QThread):
    """解码线程"""
    progress_update = Signal(int, str)
    decode_complete = Signal(dict)

    def __init__(self, codec_engine, video_path, output_dir, params):
        super().__init__()
        self.codec_engine = codec_engine
        self.video_path = video_path
        self.output_dir = output_dir
        self.params = params

    def run(self):
        """执行解码"""
        # 获取视频信息以计算总帧数
        video_info = self.codec_engine.get_video_info(self.video_path)
        if video_info:
            total_frames = video_info['total_frames']
            frame_interval = self.params.get('frame_interval', 1)
            expected_frames = total_frames // frame_interval
            
            # 开始解码前发送进度
            self.progress_update.emit(0, "开始解码...")
            
            # 启动后台解码任务
            import threading
            result_container = [None]
            
            def decode_task():
                result_container[0] = self.codec_engine.decode_video_to_images(
                    self.video_path,
                    self.output_dir,
                    bit_depth=self.params.get('bit_depth', 8),
                    quality=self.params.get('quality', 23),
                    start_time=self.params.get('start_time', 0.0),
                    duration=self.params.get('duration'),
                    frame_interval=self.params.get('frame_interval', 1)
                )
            
            decode_thread = threading.Thread(target=decode_task)
            decode_thread.start()
            
            # 监控进度
            import glob
            import time
            last_count = 0
            while decode_thread.is_alive():
                # 统计已提取的帧数
                frame_files = glob.glob(os.path.join(self.output_dir, "frame_*.png"))
                current_count = len(frame_files)
                
                if current_count > last_count:
                    last_count = current_count
                    progress = min(int((current_count / expected_frames) * 100), 99)
                    self.progress_update.emit(progress, f"正在解码... {current_count}/{expected_frames} 帧")
                
                time.sleep(0.2)
            
            decode_thread.join()
            result = result_container[0]
            
            # 完成
            self.progress_update.emit(100, "解码完成")
        else:
            # 如果无法获取视频信息，使用原来的方式
            result = self.codec_engine.decode_video_to_images(
                self.video_path,
                self.output_dir,
                bit_depth=self.params.get('bit_depth', 8),
                quality=self.params.get('quality', 23),
                start_time=self.params.get('start_time', 0.0),
                duration=self.params.get('duration'),
                frame_interval=self.params.get('frame_interval', 1)
            )
        
        self.decode_complete.emit(result)


class CommandDialog(QDialog):
    """命令显示窗口"""
    def __init__(self, title, content, parent=None):
        super().__init__(parent)
        self.setWindowTitle(title)
        self.resize(800, 600)
        self.init_ui(content)

    def init_ui(self, content):
        """初始化UI"""
        layout = QVBoxLayout(self)

        # 命令显示区域
        self.command_text = QTextEdit()
        self.command_text.setReadOnly(True)
        self.command_text.setPlainText(content)
        self.command_text.setStyleSheet("""
            QTextEdit {
                background-color: #2c3e50;
                color: #ecf0f1;
                font-family: Consolas, 'Courier New', monospace;
                font-size: 11px;
                border: 2px solid #3498db;
                border-radius: 4px;
            }
        """)
        layout.addWidget(self.command_text)

        # 按钮区域
        button_layout = QHBoxLayout()

        # 复制按钮
        copy_btn = QPushButton("复制命令")
        copy_btn.clicked.connect(self.copy_command)
        copy_btn.setStyleSheet("""
            QPushButton {
                background-color: #3498db;
                color: white;
                padding: 8px 16px;
                border-radius: 4px;
            }
            QPushButton:hover {
                background-color: #2980b9;
            }
        """)
        button_layout.addWidget(copy_btn)

        # 关闭按钮
        close_btn = QPushButton("关闭")
        close_btn.clicked.connect(self.accept)
        close_btn.setStyleSheet("""
            QPushButton {
                background-color: #95a5a6;
                color: white;
                padding: 8px 16px;
                border-radius: 4px;
            }
            QPushButton:hover {
                background-color: #7f8c8d;
            }
        """)
        button_layout.addWidget(close_btn)

        button_layout.addStretch()
        layout.addLayout(button_layout)

    def copy_command(self):
        """复制命令到剪贴板"""
        text = self.command_text.toPlainText()
        QApplication.clipboard().setText(text)
        QMessageBox.information(self, "成功", "命令已复制到剪贴板")


class VideoCodecTool(QMainWindow):
    """主窗口类"""

    def __init__(self):
        super().__init__()
        self.codec_engine = CodecEngine()
        self.encode_thread = None
        self.decode_thread = None
        self.command_process = None
        self.init_ui()

    def init_ui(self):
        """初始化UI界面"""
        self.setWindowTitle("视频编解码工具")
        self.resize(1000, 700)
        self.setMinimumSize(800, 600)

        # 初始化设置
        self.settings = QSettings("VideoCodecTool", "VideoCodecTool")
        self.current_theme = self.settings.value("theme", "Light")

        # 应用主题
        self.apply_theme()

        # 创建中央部件
        central_widget = QWidget()
        self.setCentralWidget(central_widget)

        # 应用设置（需要在控件创建后）
        QTimer.singleShot(100, self.apply_all_settings)

        # 主布局
        main_layout = QHBoxLayout(central_widget)

        # 创建分割器
        splitter = QSplitter(Qt.Horizontal)
        main_layout.addWidget(splitter)

        # 左侧面板 - 控制面板
        left_panel = self.create_control_panel()
        splitter.addWidget(left_panel)

        # 右侧面板 - 信息面板
        right_panel = self.create_info_panel()
        splitter.addWidget(right_panel)

        # 设置分割器比例
        splitter.setSizes([400, 600])
        
        # 连接信号以实时更新命令预览
        self.connect_command_preview_signals()

    def connect_command_preview_signals(self):
        """连接所有参数控件的信号，以便实时更新命令预览"""
        # 编码参数信号连接
        self.encode_input_edit.textChanged.connect(self.update_encode_command_preview)
        self.encode_output_edit.textChanged.connect(self.update_encode_command_preview)
        self.encode_codec_combo.currentTextChanged.connect(self.update_encode_command_preview)
        self.encode_fps_spin.valueChanged.connect(self.update_encode_command_preview)
        self.encode_quality_spin.valueChanged.connect(self.update_encode_command_preview)
        self.encode_bitdepth_combo.currentTextChanged.connect(self.update_encode_command_preview)
        self.encode_resolution_combo.currentTextChanged.connect(self.update_encode_command_preview)
        self.encode_width_spin.valueChanged.connect(self.update_encode_command_preview)
        self.encode_height_spin.valueChanged.connect(self.update_encode_command_preview)
        
        # 解码参数信号连接
        self.decode_input_edit.textChanged.connect(self.update_decode_command_preview)
        self.decode_output_edit.textChanged.connect(self.update_decode_command_preview)
        self.decode_bitdepth_combo.currentTextChanged.connect(self.update_decode_command_preview)
        self.decode_start_spin.valueChanged.connect(self.update_decode_command_preview)
        self.decode_duration_spin.valueChanged.connect(self.update_decode_command_preview)
        self.decode_frame_spin.valueChanged.connect(self.update_decode_command_preview)

    def create_control_panel(self):
        """创建控制面板"""
        panel = QWidget()
        layout = QVBoxLayout(panel)

        # 创建标签页
        self.tabs = QTabWidget()
        self.tabs.addTab(self.create_encode_tab(), "编码")
        self.tabs.addTab(self.create_decode_tab(), "解码")
        self.tabs.addTab(self.create_settings_tab(), "设置")

        layout.addWidget(self.tabs)

        return panel

    def create_encode_tab(self):
        """创建编码标签页"""
        tab = QWidget()
        layout = QVBoxLayout(tab)

        # 输入路径组
        input_group = QGroupBox("输入设置")
        input_layout = QVBoxLayout()

        # 图片序列选择
        image_selection_layout = QHBoxLayout()
        image_selection_layout.addWidget(QLabel("图片序列:"))
        self.encode_input_edit = QLineEdit()
        self.encode_input_edit.setPlaceholderText("选择图片序列所在的文件夹")
        image_selection_layout.addWidget(self.encode_input_edit)
        self.encode_browse_btn = QPushButton("浏览...")
        self.encode_browse_btn.clicked.connect(self.browse_encode_input)
        image_selection_layout.addWidget(self.encode_browse_btn)

        input_layout.addLayout(image_selection_layout)

        # 文件过滤选项
        filter_layout = QHBoxLayout()
        filter_layout.addWidget(QLabel("文件类型:"))
        self.encode_file_filter_combo = QComboBox()
        self.encode_file_filter_combo.addItems([
            "所有图片 (*.png *.jpg *.jpeg *.bmp *.tiff)",
            "PNG (*.png)",
            "JPEG (*.jpg *.jpeg)",
            "BMP (*.bmp)",
            "TIFF (*.tiff *.tif)"
        ])
        filter_layout.addWidget(self.encode_file_filter_combo)
        filter_layout.addStretch()

        input_layout.addLayout(filter_layout)
        input_group.setLayout(input_layout)
        layout.addWidget(input_group)

        # 输出路径组
        output_group = QGroupBox("输出设置")
        output_layout = QVBoxLayout()

        output_path_layout = QHBoxLayout()
        output_path_layout.addWidget(QLabel("输出视频:"))
        self.encode_output_edit = QLineEdit()
        self.encode_output_edit.setPlaceholderText("选择输出视频文件路径")
        output_path_layout.addWidget(self.encode_output_edit)
        self.encode_output_browse_btn = QPushButton("浏览...")
        self.encode_output_browse_btn.clicked.connect(self.browse_encode_output)
        output_path_layout.addWidget(self.encode_output_browse_btn)

        output_layout.addLayout(output_path_layout)

        # 格式选择
        format_layout = QHBoxLayout()
        format_layout.addWidget(QLabel("输出格式:"))
        self.encode_format_combo = QComboBox()
        self.encode_format_combo.addItems([".mp4", ".avi", ".mkv", ".mov"])
        format_layout.addWidget(self.encode_format_combo)
        format_layout.addStretch()

        output_layout.addLayout(format_layout)
        output_group.setLayout(output_layout)
        layout.addWidget(output_group)

        # 编码参数组
        params_group = QGroupBox("编码参数")
        params_layout = QVBoxLayout()

        # 编解码器选择
        codec_layout = QHBoxLayout()
        codec_layout.addWidget(QLabel("编解码器:"))
        self.encode_codec_combo = QComboBox()
        self.encode_codec_combo.addItems(["libx264", "libx265", "mpeg4", "vp9"])
        codec_layout.addWidget(self.encode_codec_combo)

        # 帧率
        codec_layout.addWidget(QLabel("帧率:"))
        self.encode_fps_spin = QSpinBox()
        self.encode_fps_spin.setRange(1, 120)
        self.encode_fps_spin.setValue(30)
        codec_layout.addWidget(self.encode_fps_spin)
        codec_layout.addStretch()

        params_layout.addLayout(codec_layout)

        # 质量设置
        quality_layout = QHBoxLayout()
        quality_layout.addWidget(QLabel("质量:"))
        self.encode_quality_spin = QSpinBox()
        self.encode_quality_spin.setRange(0, 51)
        self.encode_quality_spin.setValue(23)
        self.encode_quality_spin.setToolTip("值越小质量越好 (0-51)")
        quality_layout.addWidget(self.encode_quality_spin)

        quality_slider_layout = QHBoxLayout()
        quality_slider_layout.addWidget(QLabel("高质量 (0)"))
        self.encode_quality_slider = QSlider(Qt.Horizontal)
        self.encode_quality_slider.setRange(0, 51)
        self.encode_quality_slider.setValue(23)
        self.encode_quality_slider.valueChanged.connect(self.encode_quality_spin.setValue)
        quality_slider_layout.addWidget(self.encode_quality_slider)
        quality_slider_layout.addWidget(QLabel("低质量 (51)"))
        quality_layout.addLayout(quality_slider_layout)
        
        # 同步SpinBox到Slider
        self.encode_quality_spin.valueChanged.connect(self.encode_quality_slider.setValue)

        params_layout.addLayout(quality_layout)

        # 位深度和分辨率
        bitdepth_layout = QHBoxLayout()
        bitdepth_layout.addWidget(QLabel("位深度:"))
        self.encode_bitdepth_combo = QComboBox()
        self.encode_bitdepth_combo.addItems(["8 bit", "10 bit"])
        bitdepth_layout.addWidget(self.encode_bitdepth_combo)

        bitdepth_layout.addWidget(QLabel("分辨率:"))
        self.encode_resolution_combo = QComboBox()
        self.encode_resolution_combo.addItems([
            "原图大小",
            "1920x1080 (Full HD)",
            "1280x720 (HD)",
            "3840x2160 (4K)",
            "自定义"
        ])
        self.encode_resolution_combo.currentTextChanged.connect(self.on_resolution_changed)
        bitdepth_layout.addWidget(self.encode_resolution_combo)
        bitdepth_layout.addStretch()

        params_layout.addLayout(bitdepth_layout)

        # 自定义分辨率
        self.encode_custom_res_layout = QHBoxLayout()
        self.encode_custom_res_layout.addWidget(QLabel("宽度:"))
        self.encode_width_spin = QSpinBox()
        self.encode_width_spin.setRange(1, 7680)
        self.encode_width_spin.setValue(1920)
        self.encode_custom_res_layout.addWidget(self.encode_width_spin)
        self.encode_custom_res_layout.addWidget(QLabel("高度:"))
        self.encode_height_spin = QSpinBox()
        self.encode_height_spin.setRange(1, 4320)
        self.encode_height_spin.setValue(1080)
        self.encode_custom_res_layout.addWidget(self.encode_height_spin)
        self.encode_custom_res_layout.addStretch()
        self.encode_custom_res_layout_widget = QWidget()
        self.encode_custom_res_layout_widget.setLayout(self.encode_custom_res_layout)
        self.encode_custom_res_layout_widget.hide()
        params_layout.addWidget(self.encode_custom_res_layout_widget)

        params_group.setLayout(params_layout)
        layout.addWidget(params_group)

        # 控制按钮
        button_layout = QHBoxLayout()

        # 开始编码按钮 - 绿色
        self.encode_start_btn = QPushButton("🚀 开始编码")
        self.encode_start_btn.clicked.connect(self.start_encoding)
        self.encode_start_btn.setMinimumHeight(40)
        self.encode_start_btn.setStyleSheet("""
            QPushButton {
                background-color: #2ecc71;
                font-size: 14px;
            }
            QPushButton:hover {
                background-color: #27ae60;
            }
            QPushButton:pressed {
                background-color: #229954;
            }
        """)
        button_layout.addWidget(self.encode_start_btn)

        # 停止按钮 - 红色
        self.encode_stop_btn = QPushButton("⏹ 停止")
        self.encode_stop_btn.clicked.connect(self.stop_encoding)
        self.encode_stop_btn.setEnabled(False)
        self.encode_stop_btn.setMinimumHeight(40)
        self.encode_stop_btn.setStyleSheet("""
            QPushButton {
                background-color: #e74c3c;
                font-size: 14px;
            }
            QPushButton:hover {
                background-color: #c0392b;
            }
            QPushButton:pressed {
                background-color: #a93226;
            }
            QPushButton:disabled {
                background-color: #7f8c8d;
            }
        """)
        button_layout.addWidget(self.encode_stop_btn)

        # 预览按钮
        self.encode_preview_btn = QPushButton("👁 预览")
        self.encode_preview_btn.clicked.connect(self.preview_encoding)
        self.encode_preview_btn.setMinimumHeight(40)
        self.encode_preview_btn.setStyleSheet("""
            QPushButton {
                background-color: #9b59b6;
                font-size: 14px;
            }
            QPushButton:hover {
                background-color: #8e44ad;
            }
            QPushButton:pressed {
                background-color: #7d3c98;
            }
        """)
        button_layout.addWidget(self.encode_preview_btn)

        button_layout.addStretch()

        layout.addLayout(button_layout)

        # 进度条
        self.encode_progress = QProgressBar()
        self.encode_progress.setVisible(False)
        self.encode_progress.setStyleSheet("""
            QProgressBar {
                height: 30px;
                font-weight: bold;
            }
            QProgressBar::chunk {
                background-color: #2ecc71;
                border-radius: 2px;
            }
        """)
        layout.addWidget(self.encode_progress)

        # 编码信息标签
        self.encode_info_label = QLabel("准备就绪")
        self.encode_info_label.setAlignment(Qt.AlignCenter)
        self.encode_info_label.setStyleSheet("""
            QLabel {
                font-weight: bold;
                color: #3498db;
                padding: 5px;
            }
        """)
        layout.addWidget(self.encode_info_label)

        layout.addStretch()
        return tab

    def create_decode_tab(self):
        """创建解码标签页"""
        tab = QWidget()
        layout = QVBoxLayout(tab)

        # 输入路径组
        input_group = QGroupBox("输入设置")
        input_layout = QVBoxLayout()

        input_path_layout = QHBoxLayout()
        input_path_layout.addWidget(QLabel("输入视频:"))
        self.decode_input_edit = QLineEdit()
        self.decode_input_edit.setPlaceholderText("选择要解码的视频文件")
        input_path_layout.addWidget(self.decode_input_edit)
        self.decode_browse_btn = QPushButton("浏览...")
        self.decode_browse_btn.clicked.connect(self.browse_decode_input)
        input_path_layout.addWidget(self.decode_browse_btn)

        input_layout.addLayout(input_path_layout)

        # 视频信息
        self.decode_info_text = QTextEdit()
        self.decode_info_text.setMaximumHeight(100)
        self.decode_info_text.setReadOnly(True)
        input_layout.addWidget(QLabel("视频信息:"))
        input_layout.addWidget(self.decode_info_text)

        input_group.setLayout(input_layout)
        layout.addWidget(input_group)

        # 输出路径组
        output_group = QGroupBox("输出设置")
        output_layout = QVBoxLayout()

        output_path_layout = QHBoxLayout()
        output_path_layout.addWidget(QLabel("输出目录:"))
        self.decode_output_edit = QLineEdit()
        self.decode_output_edit.setPlaceholderText("选择输出图片的目录")
        output_path_layout.addWidget(self.decode_output_edit)
        self.decode_output_browse_btn = QPushButton("浏览...")
        self.decode_output_browse_btn.clicked.connect(self.browse_decode_output)
        output_path_layout.addWidget(self.decode_output_browse_btn)

        output_layout.addLayout(output_path_layout)
        output_group.setLayout(output_layout)
        layout.addWidget(output_group)

        # 解码参数组
        params_group = QGroupBox("解码参数")
        params_layout = QVBoxLayout()

        # 位深度
        bitdepth_layout = QHBoxLayout()
        bitdepth_layout.addWidget(QLabel("输出位深度:"))
        self.decode_bitdepth_combo = QComboBox()
        self.decode_bitdepth_combo.addItems(["8 bit", "10 bit"])
        bitdepth_layout.addWidget(self.decode_bitdepth_combo)
        bitdepth_layout.addStretch()

        params_layout.addLayout(bitdepth_layout)

        # 时间范围
        time_layout = QHBoxLayout()
        time_layout.addWidget(QLabel("开始时间(秒):"))
        self.decode_start_spin = QDoubleSpinBox()
        self.decode_start_spin.setRange(0, 999999)
        self.decode_start_spin.setValue(0)
        time_layout.addWidget(self.decode_start_spin)

        time_layout.addWidget(QLabel("持续时间(秒):"))
        self.decode_duration_spin = QDoubleSpinBox()
        self.decode_duration_spin.setRange(0, 999999)
        self.decode_duration_spin.setValue(0)
        self.decode_duration_spin.setSpecialValueText("全部")
        time_layout.addWidget(self.decode_duration_spin)
        time_layout.addStretch()

        params_layout.addLayout(time_layout)

        # 帧间隔
        frame_layout = QHBoxLayout()
        frame_layout.addWidget(QLabel("帧间隔:"))
        self.decode_frame_spin = QSpinBox()
        self.decode_frame_spin.setRange(1, 100)
        self.decode_frame_spin.setValue(1)
        self.decode_frame_spin.setToolTip("每隔几帧提取一帧")
        frame_layout.addWidget(self.decode_frame_spin)
        frame_layout.addWidget(QLabel(" (1=提取所有帧)"))
        frame_layout.addStretch()

        params_layout.addLayout(frame_layout)
        params_group.setLayout(params_layout)
        layout.addWidget(params_group)

        # 控制按钮
        button_layout = QHBoxLayout()

        # 开始解码按钮 - 绿色
        self.decode_start_btn = QPushButton("🚀 开始解码")
        self.decode_start_btn.clicked.connect(self.start_decoding)
        self.decode_start_btn.setMinimumHeight(40)
        self.decode_start_btn.setStyleSheet("""
            QPushButton {
                background-color: #2ecc71;
                font-size: 14px;
            }
            QPushButton:hover {
                background-color: #27ae60;
            }
            QPushButton:pressed {
                background-color: #229954;
            }
        """)
        button_layout.addWidget(self.decode_start_btn)

        # 停止按钮 - 红色
        self.decode_stop_btn = QPushButton("⏹ 停止")
        self.decode_stop_btn.clicked.connect(self.stop_decoding)
        self.decode_stop_btn.setEnabled(False)
        self.decode_stop_btn.setMinimumHeight(40)
        self.decode_stop_btn.setStyleSheet("""
            QPushButton {
                background-color: #e74c3c;
                font-size: 14px;
            }
            QPushButton:hover {
                background-color: #c0392b;
            }
            QPushButton:pressed {
                background-color: #a93226;
            }
            QPushButton:disabled {
                background-color: #7f8c8d;
            }
        """)
        button_layout.addWidget(self.decode_stop_btn)

        # 预览按钮
        self.decode_preview_btn = QPushButton("👁 预览")
        self.decode_preview_btn.clicked.connect(self.preview_decoding)
        self.decode_preview_btn.setMinimumHeight(40)
        self.decode_preview_btn.setStyleSheet("""
            QPushButton {
                background-color: #9b59b6;
                font-size: 14px;
            }
            QPushButton:hover {
                background-color: #8e44ad;
            }
            QPushButton:pressed {
                background-color: #7d3c98;
            }
        """)
        button_layout.addWidget(self.decode_preview_btn)

        button_layout.addStretch()

        layout.addLayout(button_layout)

        # 进度条
        self.decode_progress = QProgressBar()
        self.decode_progress.setVisible(False)
        self.decode_progress.setStyleSheet("""
            QProgressBar {
                height: 30px;
                font-weight: bold;
            }
            QProgressBar::chunk {
                background-color: #2ecc71;
                border-radius: 2px;
            }
        """)
        layout.addWidget(self.decode_progress)

        # 解码信息标签
        self.decode_info_label = QLabel("准备就绪")
        self.decode_info_label.setAlignment(Qt.AlignCenter)
        self.decode_info_label.setStyleSheet("""
            QLabel {
                font-weight: bold;
                color: #3498db;
                padding: 5px;
            }
        """)
        layout.addWidget(self.decode_info_label)

        layout.addStretch()
        return tab

    def create_settings_tab(self):
        """创建设置标签页"""
        tab = QWidget()
        layout = QVBoxLayout(tab)

        # 界面设置（放在最前面）
        ui_group = QGroupBox("界面设置")
        ui_layout = QVBoxLayout()

        # 主题选择
        theme_layout = QHBoxLayout()
        theme_layout.addWidget(QLabel("主题:"))
        self.theme_combo = QComboBox()
        self.theme_combo.addItems(["浅色", "深色"])
        self.theme_combo.setCurrentText(self.current_theme)
        self.theme_combo.currentTextChanged.connect(self.on_theme_changed)
        theme_layout.addWidget(self.theme_combo)

        # 快速切换按钮
        self.theme_toggle_btn = QPushButton("切换主题")
        self.theme_toggle_btn.clicked.connect(self.toggle_theme)
        theme_layout.addWidget(self.theme_toggle_btn)

        theme_layout.addStretch()
        ui_layout.addLayout(theme_layout)
        ui_group.setLayout(ui_layout)
        layout.addWidget(ui_group)

        # 通用设置
        general_group = QGroupBox("通用设置")
        general_layout = QVBoxLayout()

        # 临时文件目录
        temp_layout = QHBoxLayout()
        temp_layout.addWidget(QLabel("临时文件目录:"))
        self.temp_dir_edit = QLineEdit()
        self.temp_dir_edit.setText(os.path.join(tempfile.gettempdir(), "video_codec_tool"))
        temp_layout.addWidget(self.temp_dir_edit)
        self.temp_dir_browse_btn = QPushButton("浏览...")
        self.temp_dir_browse_btn.clicked.connect(self.browse_temp_dir)
        temp_layout.addWidget(self.temp_dir_browse_btn)

        general_layout.addLayout(temp_layout)

        # 性能设置
        performance_layout = QHBoxLayout()
        performance_layout.addWidget(QLabel("线程数:"))
        self.thread_spin = QSpinBox()
        self.thread_spin.setRange(1, 32)
        self.thread_spin.setValue(4)
        performance_layout.addWidget(self.thread_spin)
        performance_layout.addStretch()

        general_layout.addLayout(performance_layout)
        general_group.setLayout(general_layout)
        layout.addWidget(general_group)

        # FFmpeg设置
        ffmpeg_group = QGroupBox("FFmpeg设置")
        ffmpeg_layout = QVBoxLayout()

        ffmpeg_path_layout = QHBoxLayout()
        ffmpeg_path_layout.addWidget(QLabel("FFmpeg路径:"))
        self.ffmpeg_path_edit = QLineEdit()
        self.ffmpeg_path_edit.setText(self.codec_engine.ffmpeg_path or "自动检测")
        ffmpeg_path_layout.addWidget(self.ffmpeg_path_edit)
        self.ffmpeg_browse_btn = QPushButton("浏览...")
        self.ffmpeg_browse_btn.clicked.connect(self.browse_ffmpeg)
        ffmpeg_path_layout.addWidget(self.ffmpeg_browse_btn)

        ffmpeg_layout.addLayout(ffmpeg_path_layout)
        ffmpeg_group.setLayout(ffmpeg_layout)
        layout.addWidget(ffmpeg_group)

        # 恢复默认设置按钮
        restore_layout = QHBoxLayout()
        restore_btn = QPushButton("恢复默认设置")
        restore_btn.clicked.connect(self.restore_defaults)
        restore_btn.setStyleSheet("""
            QPushButton {
                background-color: #e74c3c;
            }
            QPushButton:hover {
                background-color: #c0392b;
            }
        """)
        restore_layout.addWidget(restore_btn)
        restore_layout.addStretch()

        layout.addLayout(restore_layout)
        layout.addStretch()
        return tab

    def on_theme_changed(self, theme):
        """主题改变事件"""
        self.current_theme = theme
        self.settings.setValue("theme", theme)
        self.apply_theme()

    def restore_defaults(self):
        """恢复默认设置"""
        reply = QMessageBox.question(
            self,
            "确认",
            "确定要恢复所有设置为默认值吗？",
            QMessageBox.Yes | QMessageBox.No
        )

        if reply == QMessageBox.Yes:
            self.settings.clear()
            self.current_theme = "Light"
            self.theme_combo.setCurrentText("浅色")
            self.apply_theme()

            # 恢复默认值
            self.temp_dir_edit.setText(os.path.join(tempfile.gettempdir(), "video_codec_tool"))
            self.thread_spin.setValue(4)
            self.ffmpeg_path_edit.setText(self.codec_engine.ffmpeg_path or "自动检测")
            self.log_message("已恢复默认设置")

    def create_info_panel(self):
        """创建信息面板"""
        panel = QWidget()
        layout = QVBoxLayout(panel)

        # FFmpeg命令显示区域
        ffmpeg_group = QGroupBox("FFmpeg 命令")
        ffmpeg_layout = QVBoxLayout()

        self.ffmpeg_command_text = QTextEdit()
        self.ffmpeg_command_text.setReadOnly(True)
        self.ffmpeg_command_text.setMaximumHeight(150)
        self.ffmpeg_command_text.setPlaceholderText("选择文件路径后，FFmpeg命令将实时显示在这里...")
        # 使用等宽字体，但不设置背景色，让它使用主题颜色
        font = QFont("Consolas", 10)
        if not font.exactMatch():
            font = QFont("Courier New", 10)
        self.ffmpeg_command_text.setFont(font)
        ffmpeg_layout.addWidget(self.ffmpeg_command_text)

        # 命令操作按钮
        ffmpeg_btn_layout = QHBoxLayout()
        
        copy_cmd_btn = QPushButton("复制命令")
        copy_cmd_btn.clicked.connect(self.copy_ffmpeg_command)
        ffmpeg_btn_layout.addWidget(copy_cmd_btn)
        
        clear_cmd_btn = QPushButton("清空命令")
        clear_cmd_btn.clicked.connect(lambda: self.ffmpeg_command_text.clear())
        ffmpeg_btn_layout.addWidget(clear_cmd_btn)
        
        ffmpeg_btn_layout.addStretch()
        ffmpeg_layout.addLayout(ffmpeg_btn_layout)

        ffmpeg_group.setLayout(ffmpeg_layout)
        layout.addWidget(ffmpeg_group)

        # 日志信息
        log_group = QGroupBox("操作日志")
        log_layout = QVBoxLayout()

        self.log_text = QTextEdit()
        self.log_text.setReadOnly(True)
        self.log_text.setMaximumHeight(200)
        log_layout.addWidget(self.log_text)

        # 清空日志按钮
        clear_log_btn = QPushButton("清空日志")
        clear_log_btn.clicked.connect(self.clear_log)
        log_layout.addWidget(clear_log_btn)

        log_group.setLayout(log_layout)
        layout.addWidget(log_group)

        # 帮助信息
        help_group = QGroupBox("使用帮助")
        help_layout = QVBoxLayout()

        help_text = QTextEdit()
        help_text.setReadOnly(True)
        help_text.setHtml("""
            <h3>视频编解码工具使用指南</h3>

            <h4>编码功能:</h4>
            <ul>
                <li>选择包含图片序列的文件夹</li>
                <li>设置输出视频路径和格式</li>
                <li>调整编码参数（编解码器、质量、帧率等）</li>
                <li>支持8bit和10bit数据</li>
            </ul>

            <h4>解码功能:</h4>
            <ul>
                <li>选择要解码的视频文件</li>
                <li>设置输出图片的目录</li>
                <li>可以设置时间范围和帧间隔</li>
                <li>支持8bit和10bit输出</li>
            </ul>

            <h4>注意事项:</h4>
            <ul>
                <li>请确保已安装FFmpeg</li>
                <li>编码质量参数范围: 0-51 (值越小质量越好)</li>
                <li>10bit编码需要相应的硬件支持</li>
            </ul>
        """)
        help_layout.addWidget(help_text)

        help_group.setLayout(help_layout)
        layout.addWidget(help_group)

        # 关于信息
        about_group = QGroupBox("关于")
        about_layout = QVBoxLayout()

        about_text = QLabel("视频编解码工具 v0.1.0\n基于Python和PySide6开发\n支持图片序列编码和视频解码")
        about_text.setWordWrap(True)
        about_text.setAlignment(Qt.AlignCenter)
        about_layout.addWidget(about_text)

        about_group.setLayout(about_layout)
        layout.addWidget(about_group)

        layout.addStretch()
        return panel

    # 编码相关方法
    def browse_encode_input(self):
        """浏览编码输入目录"""
        directory = QFileDialog.getExistingDirectory(self, "选择图片序列目录")
        if directory:
            self.encode_input_edit.setText(directory)
            self.log_message(f"选择编码输入目录: {directory}")

    def browse_encode_output(self):
        """浏览编码输出文件"""
        file_filter = "视频文件 (*.mp4 *.avi *.mkv *.mov);;所有文件 (*.*)"
        file_path, _ = QFileDialog.getSaveFileName(self, "选择输出视频文件", "", file_filter)
        if file_path:
            # 确保文件扩展名
            if not Path(file_path).suffix:
                selected_format = self.encode_format_combo.currentText()
                file_path += selected_format
            self.encode_output_edit.setText(file_path)
            self.log_message(f"选择编码输出文件: {file_path}")

    def on_resolution_changed(self, text):
        """分辨率改变事件"""
        if text == "自定义":
            self.encode_custom_res_layout_widget.show()
        else:
            self.encode_custom_res_layout_widget.hide()

    def start_encoding(self):
        """开始编码"""
        input_dir = self.encode_input_edit.text().strip()
        output_path = self.encode_output_edit.text().strip()

        if not input_dir or not output_path:
            QMessageBox.warning(self, "警告", "请输入完整的路径信息")
            return

        if not os.path.exists(input_dir):
            QMessageBox.critical(self, "错误", "输入目录不存在")
            return

        # 获取图片文件
        image_files = FileUtils.get_image_files(input_dir)
        if not image_files:
            QMessageBox.warning(self, "警告", "指定的目录中没有找到图片文件")
            return

        # 收集参数
        codec = self.encode_codec_combo.currentText()
        fps = self.encode_fps_spin.value()
        quality = self.encode_quality_spin.value()
        bit_depth = 10 if self.encode_bitdepth_combo.currentText() == "10 bit" else 8
        
        params = {
            'codec': codec,
            'fps': fps,
            'quality': quality,
            'bit_depth': bit_depth
        }

        # 分辨率
        res_text = self.encode_resolution_combo.currentText()
        if res_text == "原图大小":
            params['resolution'] = None
            # 获取第一张图片的分辨率
            first_image = cv2.imread(image_files[0])
            if first_image is not None:
                height, width = first_image.shape[:2]
            else:
                width, height = 1920, 1080
        elif res_text == "1920x1080 (Full HD)":
            params['resolution'] = (1920, 1080)
            width, height = 1920, 1080
        elif res_text == "1280x720 (HD)":
            params['resolution'] = (1280, 720)
            width, height = 1280, 720
        elif res_text == "3840x2160 (4K)":
            params['resolution'] = (3840, 2160)
            width, height = 3840, 2160
        elif res_text == "自定义":
            params['resolution'] = (self.encode_width_spin.value(), self.encode_height_spin.value())
            width, height = params['resolution']

        # 在命令显示中标记为"正在执行"
        current_cmd = self.ffmpeg_command_text.toPlainText()
        if current_cmd and "编码命令预览" in current_cmd:
            executing_cmd = current_cmd.replace("编码命令预览", "编码命令 [正在执行...]")
            self.ffmpeg_command_text.setPlainText(executing_cmd)
        
        self.log_message("开始执行编码...")

        # 禁用按钮
        self.encode_start_btn.setEnabled(False)
        self.encode_stop_btn.setEnabled(True)
        self.encode_progress.setVisible(True)
        self.encode_progress.setValue(0)

        # 创建并启动线程
        self.encode_thread = EncodeThread(self.codec_engine, image_files, output_path, params)
        self.encode_thread.progress_update.connect(self.update_encode_progress)
        self.encode_thread.encode_complete.connect(self.on_encode_complete)
        self.encode_thread.start()

        self.log_message(f"开始编码: {len(image_files)} 张图片 -> {output_path}")

    def stop_encoding(self):
        """停止编码"""
        if self.encode_thread and self.encode_thread.isRunning():
            # 首先终止FFmpeg进程
            self.codec_engine.stop_encoding()
            # 然后终止线程
            self.encode_thread.terminate()
            self.encode_thread.wait()
            self.encode_start_btn.setEnabled(True)
            self.encode_stop_btn.setEnabled(False)
            self.encode_progress.setVisible(False)
            
            # 更新命令状态
            current_cmd = self.ffmpeg_command_text.toPlainText()
            if current_cmd and "正在执行" in current_cmd:
                stopped_cmd = current_cmd.replace("[正在执行...]", "[已停止 ⏸]")
                self.ffmpeg_command_text.setPlainText(stopped_cmd)
            
            self.log_message("编码已停止")

    def update_encode_progress(self, progress, message):
        """更新编码进度"""
        self.encode_progress.setValue(progress)
        self.encode_info_label.setText(message)

    def on_encode_complete(self, result):
        """编码完成事件"""
        self.encode_start_btn.setEnabled(True)
        self.encode_stop_btn.setEnabled(False)
        self.encode_progress.setVisible(False)

        # 更新命令显示（使用实际执行的命令）
        if 'ffmpeg_command' in result:
            timestamp = datetime.datetime.now().strftime("%Y-%m-%d %H:%M:%S")
            if result['success']:
                status = "[已完成 ✓]"
            else:
                status = "[失败 ✗]"
            cmd_display = f"[{timestamp}] 编码命令 {status}:\n{result['ffmpeg_command']}"
            self.ffmpeg_command_text.setPlainText(cmd_display)

        if result['success']:
            frame_count = result.get('frame_count', 0)
            QMessageBox.information(self, "成功", f"编码完成！\n处理了 {frame_count} 帧图片")
            self.log_message(f"编码成功: 处理了 {frame_count} 帧")
        else:
            error_msg = result.get('error', '未知错误')
            stderr = result.get('stderr', '')
            
            # 显示详细错误信息（使用可滚动对话框）
            if stderr:
                # 创建可滚动的错误对话框
                error_dialog = QDialog(self)
                error_dialog.setWindowTitle("编码错误详情")
                error_dialog.resize(800, 600)
                
                layout = QVBoxLayout(error_dialog)
                
                error_text = QTextEdit()
                error_text.setReadOnly(True)
                error_text.setPlainText(f"错误: {error_msg}\n\nFFmpeg完整输出:\n{stderr}")
                layout.addWidget(error_text)
                
                close_btn = QPushButton("关闭")
                close_btn.clicked.connect(error_dialog.accept)
                layout.addWidget(close_btn)
                
                error_dialog.exec()
            else:
                QMessageBox.critical(self, "错误", f"编码失败: {error_msg}")
            
            self.log_message(f"编码失败: {error_msg}")
            if stderr:
                # 记录完整错误到日志
                self.log_message(f"FFmpeg错误（查看日志文件获取完整信息）")
                # 将完整错误写入日志文件
                log_path = os.path.join(tempfile.gettempdir(), "video_codec_errors.log")
                with open(log_path, 'a', encoding='utf-8') as f:
                    f.write(f"\n{'='*50}\n")
                    f.write(f"时间: {datetime.datetime.now()}\n")
                    f.write(f"错误: {error_msg}\n")
                    f.write(f"FFmpeg输出:\n{stderr}\n")

    # 解码相关方法
    def browse_decode_input(self):
        """浏览解码输入文件"""
        file_filter = "视频文件 (*.mp4 *.avi *.mkv *.mov *.wmv *.flv);;所有文件 (*.*)"
        file_path, _ = QFileDialog.getOpenFileName(self, "选择视频文件", "", file_filter)
        if file_path:
            self.decode_input_edit.setText(file_path)
            self.log_message(f"选择解码输入文件: {file_path}")
            self.update_video_info(file_path)

    def browse_decode_output(self):
        """浏览解码输出目录"""
        directory = QFileDialog.getExistingDirectory(self, "选择输出目录")
        if directory:
            self.decode_output_edit.setText(directory)
            self.log_message(f"选择解码输出目录: {directory}")

    def update_video_info(self, video_path):
        """更新视频信息"""
        if not os.path.exists(video_path):
            return

        info = self.codec_engine.get_video_info(video_path)
        if info:
            info_text = f"分辨率: {info['width']}x{info['height']}\n"
            info_text += f"帧率: {info['fps']:.2f} fps\n"
            info_text += f"总帧数: {info['total_frames']}\n"
            info_text += f"时长: {info['duration']:.2f} 秒\n"
            info_text += f"编码: {info['codec']}\n"
            info_text += f"位深度: {info.get('bit_depth', '未知')}"
            self.decode_info_text.setText(info_text)

    def start_decoding(self):
        """开始解码"""
        input_path = self.decode_input_edit.text().strip()
        output_dir = self.decode_output_edit.text().strip()

        if not input_path or not output_dir:
            QMessageBox.warning(self, "警告", "请输入完整的路径信息")
            return

        if not os.path.exists(input_path):
            QMessageBox.critical(self, "错误", "输入文件不存在")
            return

        # 收集参数
        bit_depth = 10 if self.decode_bitdepth_combo.currentText() == "10 bit" else 8
        start_time = self.decode_start_spin.value()
        frame_interval = self.decode_frame_spin.value()
        duration = self.decode_duration_spin.value()
        
        params = {
            'bit_depth': bit_depth,
            'start_time': start_time,
            'frame_interval': frame_interval
        }

        if duration > 0:
            params['duration'] = duration

        # 在命令显示中标记为"正在执行"
        current_cmd = self.ffmpeg_command_text.toPlainText()
        if current_cmd and "解码命令预览" in current_cmd:
            executing_cmd = current_cmd.replace("解码命令预览", "解码命令 [正在执行...]")
            self.ffmpeg_command_text.setPlainText(executing_cmd)
        
        self.log_message("开始执行解码...")

        # 禁用按钮
        self.decode_start_btn.setEnabled(False)
        self.decode_stop_btn.setEnabled(True)
        self.decode_progress.setVisible(True)
        self.decode_progress.setValue(0)

        # 创建并启动线程
        self.decode_thread = DecodeThread(self.codec_engine, input_path, output_dir, params)
        self.decode_thread.progress_update.connect(self.update_decode_progress)
        self.decode_thread.decode_complete.connect(self.on_decode_complete)
        self.decode_thread.start()

        self.log_message(f"开始解码: {input_path} -> {output_dir}")

    def stop_decoding(self):
        """停止解码"""
        if self.decode_thread and self.decode_thread.isRunning():
            # 首先终止FFmpeg进程
            self.codec_engine.stop_decoding()
            # 然后终止线程
            self.decode_thread.terminate()
            self.decode_thread.wait()
            self.decode_start_btn.setEnabled(True)
            self.decode_stop_btn.setEnabled(False)
            self.decode_progress.setVisible(False)
            
            # 更新命令状态
            current_cmd = self.ffmpeg_command_text.toPlainText()
            if current_cmd and "正在执行" in current_cmd:
                stopped_cmd = current_cmd.replace("[正在执行...]", "[已停止 ⏸]")
                self.ffmpeg_command_text.setPlainText(stopped_cmd)
            
            self.log_message("解码已停止")

    def update_decode_progress(self, progress, message):
        """更新解码进度"""
        self.decode_progress.setValue(progress)
        self.decode_info_label.setText(message)

    def on_decode_complete(self, result):
        """解码完成事件"""
        self.decode_start_btn.setEnabled(True)
        self.decode_stop_btn.setEnabled(False)
        self.decode_progress.setVisible(False)

        # 更新命令显示（使用实际执行的命令）
        if 'ffmpeg_command' in result:
            timestamp = datetime.datetime.now().strftime("%Y-%m-%d %H:%M:%S")
            if result['success']:
                status = "[已完成 ✓]"
            else:
                status = "[失败 ✗]"
            cmd_display = f"[{timestamp}] 解码命令 {status}:\n{result['ffmpeg_command']}"
            self.ffmpeg_command_text.setPlainText(cmd_display)

        if result['success']:
            frame_count = result.get('frame_count', 0)
            QMessageBox.information(self, "成功", f"解码完成！\n提取了 {frame_count} 帧图片")
            self.log_message(f"解码成功: 提取了 {frame_count} 帧")
        else:
            error_msg = result.get('error', '未知错误')
            stderr = result.get('stderr', '')
            
            # 显示详细错误信息（使用可滚动对话框）
            if stderr:
                # 创建可滚动的错误对话框
                error_dialog = QDialog(self)
                error_dialog.setWindowTitle("解码错误详情")
                error_dialog.resize(800, 600)
                
                layout = QVBoxLayout(error_dialog)
                
                error_text = QTextEdit()
                error_text.setReadOnly(True)
                error_text.setPlainText(f"错误: {error_msg}\n\nFFmpeg完整输出:\n{stderr}")
                layout.addWidget(error_text)
                
                close_btn = QPushButton("关闭")
                close_btn.clicked.connect(error_dialog.accept)
                layout.addWidget(close_btn)
                
                error_dialog.exec()
            else:
                QMessageBox.critical(self, "错误", f"解码失败: {error_msg}")
            
            self.log_message(f"解码失败: {error_msg}")
            if stderr:
                # 将完整错误写入日志文件
                log_path = os.path.join(tempfile.gettempdir(), "video_codec_errors.log")
                with open(log_path, 'a', encoding='utf-8') as f:
                    f.write(f"\n{'='*50}\n")
                    f.write(f"时间: {datetime.datetime.now()}\n")
                    f.write(f"错误: {error_msg}\n")
                    f.write(f"FFmpeg输出:\n{stderr}\n")

    # 设置相关方法
    def browse_temp_dir(self):
        """浏览临时目录"""
        directory = QFileDialog.getExistingDirectory(self, "选择临时文件目录")
        if directory:
            self.temp_dir_edit.setText(directory)

    def browse_ffmpeg(self):
        """浏览FFmpeg路径"""
        file_path, _ = QFileDialog.getOpenFileName(self, "选择FFmpeg可执行文件", "", "可执行文件 (*.exe);;所有文件 (*.*)")
        if file_path:
            self.ffmpeg_path_edit.setText(file_path)
            self.codec_engine.ffmpeg_path = file_path
            # 保存到设置
            self.settings.setValue("ffmpeg_path", file_path)
            self.log_message(f"FFmpeg路径已设置: {file_path}")

    def apply_ffmpeg_settings(self):
        """应用FFmpeg设置"""
        saved_path = self.settings.value("ffmpeg_path")
        if saved_path and os.path.exists(saved_path):
            self.ffmpeg_path_edit.setText(saved_path)
            self.codec_engine.ffmpeg_path = saved_path
            self.log_message(f"已加载保存的FFmpeg路径: {saved_path}")

    def apply_all_settings(self):
        """应用所有保存的设置"""
        # 应用FFmpeg设置
        self.apply_ffmpeg_settings()

        # 加载窗口几何状态
        geometry = self.settings.value("geometry")
        if geometry:
            self.restoreGeometry(geometry)

        # 加载窗口状态
        state = self.settings.value("windowState")
        if state:
            self.restoreState(state)

        # 加载临时目录设置
        temp_dir = self.settings.value("temp_dir")
        if temp_dir:
            self.temp_dir_edit.setText(temp_dir)

        # 加载线程数设置
        thread_count = self.settings.value("thread_count")
        if thread_count:
            self.thread_spin.setValue(int(thread_count))

        # 加载主题设置
        theme = self.settings.value("theme")
        if theme:
            self.current_theme = theme
            self.theme_combo.setCurrentText(theme if theme == "Dark" else "浅色")
            self.apply_theme()

        self.log_message("已加载所有保存的设置")

    def clear_log(self):
        """清空日志"""
        self.log_text.clear()

    def copy_ffmpeg_command(self):
        """复制FFmpeg命令到剪贴板"""
        text = self.ffmpeg_command_text.toPlainText()
        if text:
            QApplication.clipboard().setText(text)
            self.log_message("FFmpeg命令已复制到剪贴板")
        else:
            QMessageBox.warning(self, "警告", "没有可复制的命令")

    def update_encode_command_preview(self):
        """实时更新编码命令预览"""
        input_dir = self.encode_input_edit.text().strip()
        output_path = self.encode_output_edit.text().strip()
        
        # 如果路径不完整，清空命令显示
        if not input_dir or not output_path:
            self.ffmpeg_command_text.setPlainText("")
            return
        
        try:
            # 获取参数
            codec = self.encode_codec_combo.currentText()
            fps = self.encode_fps_spin.value()
            quality = self.encode_quality_spin.value()
            bit_depth = 10 if self.encode_bitdepth_combo.currentText() == "10 bit" else 8
            
            # 获取分辨率
            res_text = self.encode_resolution_combo.currentText()
            if res_text == "原图大小":
                # 尝试读取第一张图片的分辨率
                if os.path.exists(input_dir):
                    image_files = FileUtils.get_image_files(input_dir)
                    if image_files:
                        first_image = cv2.imread(image_files[0])
                        if first_image is not None:
                            height, width = first_image.shape[:2]
                        else:
                            width, height = 1920, 1080
                    else:
                        width, height = 1920, 1080
                else:
                    width, height = 1920, 1080
            elif res_text == "1920x1080 (Full HD)":
                width, height = 1920, 1080
            elif res_text == "1280x720 (HD)":
                width, height = 1280, 720
            elif res_text == "3840x2160 (4K)":
                width, height = 3840, 2160
            elif res_text == "自定义":
                width = self.encode_width_spin.value()
                height = self.encode_height_spin.value()
            else:
                width, height = 1920, 1080
            
            # 判断是否需要处理图片
            need_process = False
            if os.path.exists(input_dir):
                image_files = FileUtils.get_image_files(input_dir)
                if image_files:
                    first_image = cv2.imread(image_files[0])
                    if first_image is not None:
                        orig_height, orig_width = first_image.shape[:2]
                        # 判断分辨率是否需要调整
                        need_resize = (width != orig_width or height != orig_height)
                        need_process = need_resize or bit_depth == 10
            
            # 构建FFmpeg命令
            temp_pattern = "<temp_dir>/frame_%06d.png"
            ffmpeg_cmd = self.codec_engine._build_encoding_command(
                temp_pattern,
                output_path,
                codec,
                bit_depth,
                quality,
                fps,
                width,
                height
            )
            
            # 根据是否需要处理显示不同的说明
            if need_process:
                note = "注: 需要处理图片（调整分辨率或位深度），将创建临时副本\n    <temp_dir> 在执行时将替换为实际临时目录路径"
            else:
                note = "注: 图片无需处理，将创建符号链接（快速，几乎不占空间）\n    <temp_dir> 在执行时将替换为实际临时目录路径"
            
            # 显示命令
            timestamp = datetime.datetime.now().strftime("%Y-%m-%d %H:%M:%S")
            cmd_display = f"[{timestamp}] 编码命令预览:\n{ffmpeg_cmd}\n\n{note}"
            self.ffmpeg_command_text.setPlainText(cmd_display)
            
        except Exception as e:
            # 出错时不显示，避免干扰用户
            pass

    def update_decode_command_preview(self):
        """实时更新解码命令预览"""
        input_path = self.decode_input_edit.text().strip()
        output_dir = self.decode_output_edit.text().strip()
        
        # 如果路径不完整，清空命令显示
        if not input_path or not output_dir:
            self.ffmpeg_command_text.setPlainText("")
            return
        
        try:
            # 获取参数
            bit_depth = 10 if self.decode_bitdepth_combo.currentText() == "10 bit" else 8
            start_time = self.decode_start_spin.value()
            frame_interval = self.decode_frame_spin.value()
            duration = self.decode_duration_spin.value()
            
            # 构建FFmpeg命令
            output_pattern = os.path.join(output_dir, "frame_%06d.png")
            ffmpeg_cmd = self.codec_engine._build_decoding_command(
                input_path,
                output_pattern,
                bit_depth,
                start_time,
                duration if duration > 0 else None,
                frame_interval
            )
            
            # 显示命令
            timestamp = datetime.datetime.now().strftime("%Y-%m-%d %H:%M:%S")
            cmd_display = f"[{timestamp}] 解码命令预览:\n{ffmpeg_cmd}"
            self.ffmpeg_command_text.setPlainText(cmd_display)
            
        except Exception as e:
            # 出错时不显示，避免干扰用户
            pass

    def preview_encoding(self):
        """预览编码设置"""
        input_dir = self.encode_input_edit.text().strip()
        output_path = self.encode_output_edit.text().strip()
        
        if not input_dir or not os.path.exists(input_dir):
            QMessageBox.warning(self, "警告", "请先选择有效的输入目录")
            return

        # 获取图片文件
        image_files = FileUtils.get_image_files(input_dir)
        if not image_files:
            QMessageBox.warning(self, "警告", "指定的目录中没有找到图片文件")
            return

        # 获取参数
        codec = self.encode_codec_combo.currentText()
        fps = self.encode_fps_spin.value()
        quality = self.encode_quality_spin.value()
        bit_depth = 10 if self.encode_bitdepth_combo.currentText() == "10 bit" else 8

        # 获取分辨率
        first_image = cv2.imread(image_files[0])
        if first_image is not None:
            height, width = first_image.shape[:2]
        else:
            width, height = 1920, 1080

        res_text = self.encode_resolution_combo.currentText()
        if res_text == "1920x1080 (Full HD)":
            width, height = 1920, 1080
        elif res_text == "1280x720 (HD)":
            width, height = 1280, 720
        elif res_text == "3840x2160 (4K)":
            width, height = 3840, 2160
        elif res_text == "自定义":
            width = self.encode_width_spin.value()
            height = self.encode_height_spin.value()

        # 判断是否需要处理图片
        orig_height, orig_width = first_image.shape[:2] if first_image is not None else (height, width)
        need_resize = (width != orig_width or height != orig_height)
        need_process = need_resize or bit_depth == 10
        
        # 构建预览命令
        temp_pattern = "<temp_dir>/frame_%06d.png"
        preview_cmd = self.codec_engine._build_encoding_command(
            temp_pattern,
            output_path or "output.mp4",
            codec,
            bit_depth,
            quality,
            fps,
            width,
            height
        )
        
        # 根据是否需要处理显示不同的说明
        if need_process:
            processing_note = "图片需要处理（调整分辨率或位深度），将复制到临时目录"
        else:
            processing_note = "图片无需处理，将使用符号链接/硬链接（快速，不占空间）"

        # 显示预览信息和命令
        info = f"找到 {len(image_files)} 张图片\n"
        info += f"第一张图片: {os.path.basename(image_files[0])}\n"
        info += f"原始分辨率: {orig_width}x{orig_height}\n"
        info += f"输出路径: {output_path or '未设置'}\n"
        info += f"编解码器: {codec}\n"
        info += f"质量: {quality}\n"
        info += f"帧率: {fps} fps\n"
        info += f"位深度: {self.encode_bitdepth_combo.currentText()}\n"
        info += f"输出分辨率: {width}x{height}\n"
        info += f"处理方式: {processing_note}\n\n"
        info += f"FFmpeg命令:\n{preview_cmd}"

        self.show_command_dialog("编码预览", info)
        self.log_message("预览编码设置")

    def preview_decoding(self):
        """预览解码设置"""
        input_path = self.decode_input_edit.text().strip()
        output_dir = self.decode_output_edit.text().strip()
        
        if not input_path or not os.path.exists(input_path):
            QMessageBox.warning(self, "警告", "请先选择有效的视频文件")
            return

        # 获取视频信息
        info = self.codec_engine.get_video_info(input_path)
        if not info:
            QMessageBox.warning(self, "警告", "无法获取视频信息")
            return

        # 获取参数
        bit_depth = 10 if self.decode_bitdepth_combo.currentText() == "10 bit" else 8
        start_time = self.decode_start_spin.value()
        duration = self.decode_duration_spin.value() if self.decode_duration_spin.value() > 0 else None
        frame_interval = self.decode_frame_spin.value()

        # 构建预览命令
        output_pattern = os.path.join(output_dir or "output", "frame_%06d.png")
        preview_cmd = self.codec_engine._build_decoding_command(
            input_path,
            output_pattern,
            bit_depth,
            start_time,
            duration,
            frame_interval
        )

        # 显示预览信息和命令
        preview_info = f"视频文件: {os.path.basename(input_path)}\n"
        preview_info += f"分辨率: {info['width']}x{info['height']}\n"
        preview_info += f"帧率: {info['fps']:.2f} fps\n"
        preview_info += f"总帧数: {info['total_frames']}\n"
        preview_info += f"时长: {info['duration']:.2f} 秒\n"
        preview_info += f"编码: {info['codec']}\n"
        preview_info += f"输出目录: {output_dir or '未设置'}\n"
        preview_info += f"输出位深度: {self.decode_bitdepth_combo.currentText()}\n"
        preview_info += f"帧间隔: {frame_interval}\n"
        preview_info += f"开始时间: {start_time:.2f} 秒\n"
        preview_info += f"持续时间: {duration:.2f} 秒" if duration else f"持续时间: 全部\n\n"
        preview_info += f"\nFFmpeg命令:\n{preview_cmd}"

        self.show_command_dialog("解码预览", preview_info)
        self.log_message("预览解码设置")

    def show_command_dialog(self, title, command):
        """显示命令对话框"""
        dialog = CommandDialog(title, command, self)
        dialog.exec()

    def log_command(self, command_type, command):
        """记录命令到日志"""
        # 保存到日志文件
        timestamp = datetime.datetime.now().strftime("%Y-%m-%d %H:%M:%S")
        log_entry = f"[{timestamp}] {command_type}命令:\n{command}\n\n"
        log_path = os.path.join(tempfile.gettempdir(), "video_codec_commands.log")
        try:
            with open(log_path, 'a', encoding='utf-8') as f:
                f.write(log_entry)
        except Exception as e:
            print(f"无法写入命令日志: {e}")

        # 添加到操作日志
        self.log_text.append(f"[{datetime.datetime.now().strftime('%H:%M:%S')}] {command_type}命令已执行")
        # 滚动到底部
        scroll_bar = self.log_text.verticalScrollBar()
        scroll_bar.setValue(scroll_bar.maximum())

    def log_message(self, message):
        """添加日志消息"""
        timestamp = datetime.datetime.now().strftime("%H:%M:%S")
        self.log_text.append(f"[{timestamp}] {message}")
        # 滚动到底部
        scroll_bar = self.log_text.verticalScrollBar()
        scroll_bar.setValue(scroll_bar.maximum())

    def apply_theme(self):
        """应用主题"""
        is_dark = self.current_theme == "Dark"

        if is_dark:
            self.apply_dark_theme()
        else:
            self.apply_light_theme()

    def apply_light_theme(self):
        """应用浅色主题"""
        self.setStyleSheet("""
            QMainWindow {
                background-color: #f5f5f5;
            }
            QGroupBox {
                font-size: 14px;
                font-weight: bold;
                border: 2px solid #3498db;
                border-radius: 8px;
                margin-top: 10px;
                padding-top: 10px;
            }
            QGroupBox::title {
                subcontrol-origin: margin;
                subcontrol-position: top left;
                padding: 0 10px;
                background-color: #3498db;
                color: white;
                border-radius: 4px;
            }
            QPushButton {
                background-color: #3498db;
                color: white;
                border: none;
                padding: 8px 16px;
                border-radius: 4px;
                font-weight: bold;
                min-width: 100px;
            }
            QPushButton:hover {
                background-color: #2980b9;
            }
            QPushButton:pressed {
                background-color: #2573a7;
            }
            QPushButton:disabled {
                background-color: #bdc3c7;
            }
            QLineEdit {
                padding: 6px;
                border: 2px solid #bdc3c7;
                border-radius: 4px;
                background-color: white;
                color: #2c3e50;
            }
            QLineEdit:focus {
                border-color: #3498db;
            }
            QComboBox {
                padding: 6px;
                border: 2px solid #bdc3c7;
                border-radius: 4px;
                background-color: white;
                color: #2c3e50;
                min-width: 150px;
            }
            QComboBox:focus {
                border-color: #3498db;
            }
            QSpinBox, QDoubleSpinBox {
                padding: 6px;
                border: 2px solid #bdc3c7;
                border-radius: 4px;
                background-color: white;
                color: #2c3e50;
            }
            QProgressBar {
                border: 2px solid #bdc3c7;
                border-radius: 4px;
                text-align: center;
                height: 25px;
                background-color: white;
                color: #2c3e50;
            }
            QProgressBar::chunk {
                background-color: #2ecc71;
                border-radius: 2px;
            }
            QTextEdit {
                border: 2px solid #bdc3c7;
                border-radius: 4px;
                background-color: white;
                color: #2c3e50;
            }
            QLabel {
                font-size: 12px;
                color: #2c3e50;
            }
            QTabWidget::pane {
                border: 2px solid #3498db;
                border-radius: 4px;
                background-color: white;
            }
            QTabBar::tab {
                background-color: #ecf0f1;
                color: #2c3e50;
                padding: 8px 16px;
                margin: 2px;
                border-radius: 4px;
                font-weight: bold;
            }
            QTabBar::tab:selected {
                background-color: #3498db;
                color: white;
            }
            QTabBar::tab:hover:!selected {
                background-color: #bdc3c7;
            }
        """)

    def apply_dark_theme(self):
        """应用深色主题"""
        self.setStyleSheet("""
            QMainWindow {
                background-color: #2c3e50;
            }
            QGroupBox {
                font-size: 14px;
                font-weight: bold;
                border: 2px solid #3498db;
                border-radius: 8px;
                margin-top: 10px;
                padding-top: 10px;
            }
            QGroupBox::title {
                subcontrol-origin: margin;
                subcontrol-position: top left;
                padding: 0 10px;
                background-color: #3498db;
                color: white;
                border-radius: 4px;
            }
            QPushButton {
                background-color: #3498db;
                color: white;
                border: none;
                padding: 8px 16px;
                border-radius: 4px;
                font-weight: bold;
                min-width: 100px;
            }
            QPushButton:hover {
                background-color: #2980b9;
            }
            QPushButton:pressed {
                background-color: #2573a7;
            }
            QPushButton:disabled {
                background-color: #7f8c8d;
            }
            QLineEdit {
                padding: 6px;
                border: 2px solid #7f8c8d;
                border-radius: 4px;
                background-color: #34495e;
                color: #ecf0f1;
            }
            QLineEdit:focus {
                border-color: #3498db;
            }
            QComboBox {
                padding: 6px;
                border: 2px solid #7f8c8d;
                border-radius: 4px;
                background-color: #34495e;
                color: #ecf0f1;
                min-width: 150px;
            }
            QComboBox:focus {
                border-color: #3498db;
            }
            QSpinBox, QDoubleSpinBox {
                padding: 6px;
                border: 2px solid #7f8c8d;
                border-radius: 4px;
                background-color: #34495e;
                color: #ecf0f1;
            }
            QProgressBar {
                border: 2px solid #7f8c8d;
                border-radius: 4px;
                text-align: center;
                height: 25px;
                background-color: #34495e;
                color: #ecf0f1;
            }
            QProgressBar::chunk {
                background-color: #2ecc71;
                border-radius: 2px;
            }
            QTextEdit {
                border: 2px solid #7f8c8d;
                border-radius: 4px;
                background-color: #34495e;
                color: #ecf0f1;
            }
            QLabel {
                font-size: 12px;
                color: #ecf0f1;
            }
            QTabWidget::pane {
                border: 2px solid #3498db;
                border-radius: 4px;
                background-color: #34495e;
            }
            QTabBar::tab {
                background-color: #7f8c8d;
                color: #ecf0f1;
                padding: 8px 16px;
                margin: 2px;
                border-radius: 4px;
                font-weight: bold;
            }
            QTabBar::tab:selected {
                background-color: #3498db;
                color: white;
            }
            QTabBar::tab:hover:!selected {
                background-color: #95a5a6;
            }
        """)

    def toggle_theme(self):
        """切换主题"""
        self.current_theme = "Dark" if self.current_theme == "Light" else "Light"
        self.settings.setValue("theme", self.current_theme)
        self.apply_theme()

    def closeEvent(self, event):
        """关闭事件"""
        # 停止所有线程
        self.stop_encoding()
        self.stop_decoding()
        # 保存设置
        self.settings.setValue("geometry", self.saveGeometry())
        self.settings.setValue("windowState", self.saveState())
        event.accept()