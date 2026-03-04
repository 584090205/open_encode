#!/usr/bin/env python
"""运行脚本"""

import sys
import os
from pathlib import Path

# 添加项目src目录到路径
sys.path.insert(0, str(Path(__file__).parent / "src"))

from video_codec_tool.main import main

if __name__ == "__main__":
    main()