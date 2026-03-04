import sys
import os
from pathlib import Path

# 添加项目根目录到路径
sys.path.insert(0, str(Path(__file__).parent.parent.parent))

from PySide6.QtWidgets import QApplication
from PySide6.QtGui import QIcon

from .ui.main_window import VideoCodecTool


def main():
    """主函数"""
    # 创建应用
    app = QApplication(sys.argv)

    # 设置应用信息
    app.setApplicationName("视频编解码工具")
    app.setOrganizationName("VideoCodecTool")
    app.setApplicationVersion("0.1.0")

    # 创建并显示主窗口
    window = VideoCodecTool()
    window.show()

    # 运行应用
    sys.exit(app.exec())


if __name__ == "__main__":
    main()