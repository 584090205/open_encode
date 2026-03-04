import os
import glob
from pathlib import Path
from typing import List, Tuple, Dict, Any


class FileUtils:
    """文件操作工具类"""

    @staticmethod
    def get_image_files(directory: str, recursive: bool = False) -> List[str]:
        """获取目录中的所有图片文件"""
        image_extensions = ['.png', '.jpg', '.jpeg', '.bmp', '.tiff', '.tif']
        image_files = []

        if recursive:
            for ext in image_extensions:
                image_files.extend(glob.glob(os.path.join(directory, f'**/*{ext}'), recursive=True))
        else:
            for ext in image_extensions:
                image_files.extend(glob.glob(os.path.join(directory, f'*{ext}')))

        return sorted(image_files)

    @staticmethod
    def get_video_files(directory: str, recursive: bool = False) -> List[str]:
        """获取目录中的所有视频文件"""
        video_extensions = ['.mp4', '.avi', '.mkv', '.mov', '.wmv', '.flv', '.webm']
        video_files = []

        if recursive:
            for ext in video_extensions:
                video_files.extend(glob.glob(os.path.join(directory, f'**/*{ext}'), recursive=True))
        else:
            for ext in video_extensions:
                video_files.extend(glob.glob(os.path.join(directory, f'*{ext}')))

        return sorted(video_files)

    @staticmethod
    def validate_file_extension(file_path: str, allowed_extensions: List[str]) -> bool:
        """验证文件扩展名"""
        ext = Path(file_path).suffix.lower()
        return ext in allowed_extensions

    @staticmethod
    def get_file_info(file_path: str) -> Dict[str, Any]:
        """获取文件基本信息"""
        try:
            stat = os.stat(file_path)
            return {
                'size': stat.st_size,
                'modified_time': stat.st_mtime,
                'extension': Path(file_path).suffix,
                'name': Path(file_path).name,
                'directory': str(Path(file_path).parent)
            }
        except Exception as e:
            return {'error': str(e)}

    @staticmethod
    def create_directory(directory: str) -> bool:
        """创建目录"""
        try:
            if not os.path.exists(directory):
                os.makedirs(directory)
            return True
        except Exception:
            return False

    @staticmethod
    def split_path(file_path: str) -> Tuple[str, str, str]:
        """分割文件路径"""
        directory = os.path.dirname(file_path)
        filename = os.path.basename(file_path)
        name_without_ext = os.path.splitext(filename)[0]
        return directory, filename, name_without_ext

    @staticmethod
    def generate_output_path(input_path: str, output_dir: str, suffix: str = '_output') -> str:
        """生成输出文件路径"""
        _, filename, name_without_ext = FileUtils.split_path(input_path)
        ext = Path(input_path).suffix
        output_filename = f"{name_without_ext}{suffix}{ext}"
        return os.path.join(output_dir, output_filename)