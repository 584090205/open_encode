import cv2
import numpy as np
import os
import tempfile
import subprocess
from pathlib import Path
from typing import List, Tuple, Optional, Dict, Any
try:
    import ffmpeg
except ImportError:
    ffmpeg = None
try:
    import imageio
except ImportError:
    imageio = None
try:
    from imageio_ffmpeg import get_ffmpeg_exe
except ImportError:
    get_ffmpeg_exe = None


class CodecEngine:
    """编解码引擎核心类，处理图片序列编码和视频解码"""

    def __init__(self):
        self.supported_formats = ['.mp4', '.avi', '.mkv', '.mov', '.wmv', '.flv']
        self.supported_image_formats = ['.png', '.jpg', '.jpeg', '.bmp', '.tiff']
        self.ffmpeg_path = None
        self.current_encode_process = None
        self.current_decode_process = None
        self._setup_ffmpeg()

    def _setup_ffmpeg(self):
        """设置ffmpeg环境"""
        # 首先尝试使用imageio-ffmpeg
        if get_ffmpeg_exe:
            try:
                self.ffmpeg_path = get_ffmpeg_exe()
                print(f"使用imageio-ffmpeg: {self.ffmpeg_path}")
                return
            except Exception as e:
                print(f"无法获取imageio-ffmpeg路径: {e}")

        # 如果失败，尝试其他查找方式
        self.ffmpeg_path = self._find_ffmpeg()

    def _find_ffmpeg(self) -> Optional[str]:
        """查找ffmpeg可执行文件"""
        # 如果imageio-ffmpeg可用，优先使用
        if get_ffmpeg_exe:
            try:
                return get_ffmpeg_exe()
            except:
                pass

        # 检查环境变量
        env_paths = os.environ.get('PATH', '').split(os.pathsep)
        for path in env_paths:
            ffmpeg_exe = os.path.join(path, 'ffmpeg.exe')
            if os.path.exists(ffmpeg_exe):
                return ffmpeg_exe

        # 常见安装路径
        ffmpeg_paths = [
            r'C:\ffmpeg\bin\ffmpeg.exe',
            r'C:\Program Files\ffmpeg\bin\ffmpeg.exe',
            r'C:\Program Files (x86)\ffmpeg\bin\ffmpeg.exe',
            os.path.join(os.path.expanduser('~'), 'ffmpeg', 'bin', 'ffmpeg.exe'),
        ]
        for path in ffmpeg_paths:
            if os.path.exists(path):
                return path
        return None

    def encode_images_to_video(
        self,
        image_paths: List[str],
        output_path: str,
        codec: str = 'libx264',
        bit_depth: int = 8,
        quality: int = 23,
        fps: int = 30,
        resolution: Optional[Tuple[int, int]] = None
    ) -> Dict[str, Any]:
        """
        将图片序列编码为视频

        Args:
            image_paths: 图片文件路径列表
            output_path: 输出视频路径
            codec: 编码格式 (libx264, libx265, mpeg4, etc.)
            bit_depth: 位深度 (8 or 10)
            quality: 质量参数 (0-51, 值越小质量越好)
            fps: 帧率
            resolution: 输出分辨率 (width, height)，如果为None则使用第一张图片的分辨率

        Returns:
            包含编码结果信息的字典
        """
        if not image_paths:
            return {'success': False, 'error': '没有提供图片文件'}

        # 验证图片文件
        valid_images = []
        for img_path in image_paths:
            if os.path.exists(img_path):
                valid_images.append(img_path)
            else:
                print(f"警告: 图片文件不存在: {img_path}")

        if not valid_images:
            return {'success': False, 'error': '没有有效的图片文件'}

        # 检查FFmpeg
        if not self.ffmpeg_path:
            return {'success': False, 'error': 'FFmpeg未找到，请安装FFmpeg或检查配置'}

        temp_dir = None
        try:
            # 读取第一张图片获取分辨率
            first_image = cv2.imread(valid_images[0])
            if first_image is None:
                return {'success': False, 'error': f'无法读取图片: {valid_images[0]}'}

            orig_height, orig_width = first_image.shape[:2]
            
            if resolution is None:
                height, width = orig_height, orig_width
            else:
                width, height = resolution

            # 创建输出目录
            output_dir = os.path.dirname(output_path)
            if output_dir and not os.path.exists(output_dir):
                os.makedirs(output_dir)

            # 判断是否需要处理图片（调整分辨率或转换位深度）
            need_process = (resolution is not None and (width != orig_width or height != orig_height)) or bit_depth == 10
            
            import shutil
            
            if need_process:
                # 需要处理图片，使用临时目录
                print(f"需要处理图片（调整分辨率或位深度），创建临时目录...")
                temp_dir = tempfile.mkdtemp(prefix='video_codec_')
                processed_count = 0
                
                try:
                    for idx, img_path in enumerate(valid_images):
                        try:
                            img = cv2.imread(img_path)
                            if img is None:
                                print(f"警告: 无法读取图片 {img_path}")
                                continue

                            # 调整分辨率
                            if resolution and (width != orig_width or height != orig_height):
                                img = cv2.resize(img, resolution)

                            # 处理10bit数据
                            if bit_depth == 10:
                                img = self._convert_to_10bit(img)

                            temp_img_path = os.path.join(temp_dir, f"frame_{processed_count:06d}.png")
                            success = cv2.imwrite(temp_img_path, img)
                            if success:
                                processed_count += 1
                                if processed_count % 50 == 0:
                                    print(f"已处理 {processed_count}/{len(valid_images)} 张图片...")
                        except Exception as e:
                            print(f"错误: 处理图片 {img_path} 时出错: {e}")
                            continue
                            
                except Exception as outer_e:
                    print(f"严重错误: 图片处理异常: {outer_e}")
                    import traceback
                    traceback.print_exc()
                    shutil.rmtree(temp_dir)
                    return {'success': False, 'error': f'图片处理异常: {str(outer_e)}'}
                
                print(f"图片处理完成: {processed_count}/{len(valid_images)}")
                
                if processed_count == 0:
                    shutil.rmtree(temp_dir)
                    return {'success': False, 'error': '没有成功处理任何图片'}
                
                # 使用图片序列模式
                input_pattern = os.path.join(temp_dir, "frame_%06d.png")
                frame_count = processed_count
                
            else:
                # 不需要处理，使用符号链接方式（快速，不占空间）
                print(f"图片无需处理，创建符号链接到临时目录...")
                temp_dir = tempfile.mkdtemp(prefix='video_codec_')
                processed_count = 0
                
                try:
                    for idx, img_path in enumerate(valid_images):
                        try:
                            link_path = os.path.join(temp_dir, f"frame_{processed_count:06d}.png")
                            # Windows上尝试创建符号链接，失败则复制
                            try:
                                # 尝试创建符号链接（需要权限）
                                os.symlink(img_path, link_path)
                            except (OSError, NotImplementedError):
                                # 符号链接失败，使用硬链接
                                try:
                                    os.link(img_path, link_path)
                                except OSError:
                                    # 硬链接也失败（可能跨盘符），快速复制
                                    shutil.copy2(img_path, link_path)
                            
                            processed_count += 1
                            if processed_count % 100 == 0:
                                print(f"已链接 {processed_count}/{len(valid_images)} 张图片...")
                        except Exception as e:
                            print(f"错误: 链接图片 {img_path} 失败: {e}")
                            continue
                            
                except Exception as outer_e:
                    print(f"严重错误: 图片链接异常: {outer_e}")
                    import traceback
                    traceback.print_exc()
                    shutil.rmtree(temp_dir)
                    return {'success': False, 'error': f'图片链接异常: {str(outer_e)}'}
                
                print(f"图片链接完成: {processed_count}/{len(valid_images)}")
                
                if processed_count == 0:
                    shutil.rmtree(temp_dir)
                    return {'success': False, 'error': '没有成功链接任何图片'}
                
                # 使用图片序列模式
                input_pattern = os.path.join(temp_dir, "frame_%06d.png")
                frame_count = processed_count
            
            # 构建ffmpeg命令
            ffmpeg_cmd = self._build_encoding_command(
                input_pattern,
                output_path,
                codec,
                bit_depth,
                quality,
                fps,
                width,
                height
            )
            
            print(f"准备执行FFmpeg编码 {frame_count} 帧")
            print(f"命令: {ffmpeg_cmd}")

            # 执行编码 - 使用subprocess.Popen以便可以终止进程
            startupinfo = None
            if os.name == 'nt':
                startupinfo = subprocess.STARTUPINFO()
                startupinfo.dwFlags |= subprocess.STARTF_USESHOWWINDOW
            
            process = subprocess.Popen(
                ffmpeg_cmd,
                shell=True,
                stdout=subprocess.PIPE,
                stderr=subprocess.PIPE,
                startupinfo=startupinfo
            )
            
            # 保存进程引用供外部终止
            self.current_encode_process = process
            
            # 等待进程完成
            stdout, stderr = process.communicate()
            result = process.returncode
            
            # 清除进程引用
            self.current_encode_process = None

            # 解码FFmpeg输出
            try:
                stderr_text = stderr.decode('utf-8', errors='ignore')
                stdout_text = stdout.decode('utf-8', errors='ignore')
            except:
                stderr_text = str(stderr)
                stdout_text = str(stdout)

            # 记录命令到日志文件
            import datetime
            timestamp = datetime.datetime.now().strftime("%Y-%m-%d %H:%M:%S")
            log_entry = f"[{timestamp}] 编码命令:\n{ffmpeg_cmd}\n执行结果: {'成功' if result == 0 else f'失败 (错误码: {result})'}\n"
            if result != 0:
                log_entry += f"完整错误信息:\n{stderr_text}\n"  # 记录完整错误
            log_entry += "\n"
            log_path = os.path.join(tempfile.gettempdir(), "video_codec_commands.log")
            with open(log_path, 'a', encoding='utf-8') as f:
                f.write(log_entry)

            # 清理临时目录
            if temp_dir and os.path.exists(temp_dir):
                shutil.rmtree(temp_dir)

            # 返回结果
            if result == 0:
                return {
                    'success': True,
                    'output_path': output_path,
                    'frame_count': frame_count,
                    'resolution': (width, height),
                    'fps': fps,
                    'codec': codec,
                    'bit_depth': bit_depth,
                    'ffmpeg_command': ffmpeg_cmd,
                }
            else:
                return {
                    'success': False,
                    'error': f'编码失败 (错误码: {result})',
                    'ffmpeg_command': ffmpeg_cmd,
                    'error_code': result,
                    'stderr': stderr_text if stderr_text else ''  # 返回完整错误信息
                }

        except Exception as e:
            # 清理临时目录
            if temp_dir and os.path.exists(temp_dir):
                try:
                    shutil.rmtree(temp_dir)
                except:
                    pass
            return {'success': False, 'error': f'编码过程中出现错误: {str(e)}'}

    def decode_video_to_images(
        self,
        video_path: str,
        output_dir: str,
        bit_depth: int = 8,
        quality: int = 23,
        start_time: float = 0.0,
        duration: Optional[float] = None,
        frame_interval: int = 1
    ) -> Dict[str, Any]:
        """
        将视频解码为图片序列

        Args:
            video_path: 输入视频路径
            output_dir: 输出图片目录
            bit_depth: 输出位深度 (8 or 10)
            quality: 质量参数
            start_time: 开始时间 (秒)
            duration: 持续时间 (秒)，如果为None则处理整个视频
            frame_interval: 帧间隔 (每隔几帧提取一帧)

        Returns:
            包含解码结果信息的字典
        """
        if not os.path.exists(video_path):
            return {'success': False, 'error': f'视频文件不存在: {video_path}'}

        # 检查FFmpeg
        if not self.ffmpeg_path:
            return {'success': False, 'error': 'FFmpeg未找到，请安装FFmpeg或检查配置'}

        try:
            # 获取视频信息
            if ffmpeg:
                probe = ffmpeg.probe(video_path)
                video_info = next(stream for stream in probe['streams'] if stream['codec_type'] == 'video')

                width = int(video_info['width'])
                height = int(video_info['height'])
                fps = eval(video_info['r_frame_rate'])  # 转换为浮点数
                total_frames = int(video_info['nb_frames'])
                duration_sec = float(video_info['duration'])
            else:
                # 备用方法：使用OpenCV获取视频信息
                cap = cv2.VideoCapture(video_path)
                if not cap.isOpened():
                    return {'success': False, 'error': '无法打开视频文件'}

                width = int(cap.get(cv2.CAP_PROP_FRAME_WIDTH))
                height = int(cap.get(cv2.CAP_PROP_FRAME_HEIGHT))
                fps = cap.get(cv2.CAP_PROP_FPS)
                total_frames = int(cap.get(cv2.CAP_PROP_FRAME_COUNT))
                duration_sec = total_frames / fps if fps > 0 else 0
                cap.release()

            # 创建输出目录
            if not os.path.exists(output_dir):
                os.makedirs(output_dir)

            # 构建输出文件模式
            output_pattern = os.path.join(output_dir, "frame_%06d.png")

            # 构建ffmpeg命令
            ffmpeg_cmd = self._build_decoding_command(
                video_path,
                output_pattern,
                bit_depth,
                start_time,
                duration,
                frame_interval
            )

            # 执行解码 - 使用subprocess.Popen以便可以终止进程
            try:
                # Windows下需要特殊处理以隐藏控制台窗口
                startupinfo = None
                if os.name == 'nt':
                    startupinfo = subprocess.STARTUPINFO()
                    startupinfo.dwFlags |= subprocess.STARTF_USESHOWWINDOW
                
                # 使用shell执行命令
                if os.name == 'nt':
                    process = subprocess.Popen(
                        ffmpeg_cmd,
                        shell=True,
                        stdout=subprocess.PIPE,
                        stderr=subprocess.PIPE,
                        startupinfo=startupinfo
                    )
                else:
                    process = subprocess.Popen(
                        ffmpeg_cmd,
                        shell=True,
                        stdout=subprocess.PIPE,
                        stderr=subprocess.PIPE
                    )
                
                # 保存进程引用供外部终止
                self.current_decode_process = process
                
                # 等待进程完成
                stdout, stderr = process.communicate()
                result = process.returncode
                
                # 清除进程引用
                self.current_decode_process = None
                
            except Exception as e:
                return {'success': False, 'error': f'执行FFmpeg命令失败: {str(e)}'}

            # 解码FFmpeg输出
            try:
                stderr_text = stderr.decode('utf-8', errors='ignore')
                stdout_text = stdout.decode('utf-8', errors='ignore')
            except:
                stderr_text = str(stderr)
                stdout_text = str(stdout)

            # 计算提取的帧数
            extracted_frames = 0
            if result == 0:
                # 统计输出目录中的图片文件数
                import glob
                extracted_frames = len(glob.glob(os.path.join(output_dir, "*.png")))

            # 记录命令到日志文件
            import datetime
            timestamp = datetime.datetime.now().strftime("%Y-%m-%d %H:%M:%S")
            log_entry = f"[{timestamp}] 解码命令:\n{ffmpeg_cmd}\n执行结果: {'成功' if result == 0 else f'失败 (错误码: {result})'}\n"
            if result != 0:
                log_entry += f"完整错误信息:\n{stderr_text}\n"
            log_entry += "\n"
            log_path = os.path.join(tempfile.gettempdir(), "video_codec_commands.log")
            with open(log_path, 'a', encoding='utf-8') as f:
                f.write(log_entry)

            # 返回结果
            if result == 0:
                return {
                    'success': True,
                    'output_dir': output_dir,
                    'frame_count': extracted_frames,
                    'resolution': (width, height),
                    'fps': fps,
                    'total_frames': total_frames,
                    'duration': duration_sec,
                    'bit_depth': bit_depth,
                    'ffmpeg_command': ffmpeg_cmd,
                }
            else:
                return {
                    'success': False,
                    'error': f'解码失败 (错误码: {result})',
                    'ffmpeg_command': ffmpeg_cmd,
                    'error_code': result,
                    'stderr': stderr_text if stderr_text else ''
                }

        except Exception as e:
            return {'success': False, 'error': f'解码过程中出现错误: {str(e)}'}

    def _convert_to_10bit(self, image: np.ndarray) -> np.ndarray:
        """将8bit图像转换为10bit"""
        if image.dtype == np.uint16:
            return image

        # 将8bit (0-255) 转换为 10bit (0-1023)
        return (image.astype(np.uint16) << 2)

    def _build_encoding_command(
        self,
        input_pattern: str,
        output_path: str,
        codec: str,
        bit_depth: int,
        quality: int,
        fps: int,
        width: int,
        height: int
    ) -> str:
        """构建ffmpeg编码命令"""
        # 统一转换为正斜杠（FFmpeg在Windows下也支持正斜杠）
        input_pattern = input_pattern.replace('\\', '/')
        output_path = output_path.replace('\\', '/')

        # 基础命令（使用图片序列模式）
        cmd = f'ffmpeg -y -framerate {fps} -i "{input_pattern}"'

        # 编码参数
        if codec == 'libx264':
            cmd += f' -c:v {codec} -preset medium'
            if bit_depth == 10:
                cmd += ' -profile:v high10'
            cmd += f' -crf {quality}'
        elif codec == 'libx265':
            cmd += f' -c:v {codec} -preset medium'
            if bit_depth == 10:
                cmd += ' -profile:v main10'
            cmd += f' -crf {quality}'
        else:
            cmd += f' -c:v {codec} -q:v {quality}'

        # 分辨率
        cmd += f' -s {width}x{height}'

        # 输出文件
        cmd += f' "{output_path}"'

        return cmd

    def _build_decoding_command(
        self,
        input_path: str,
        output_pattern: str,
        bit_depth: int,
        start_time: float,
        duration: Optional[float],
        frame_interval: int
    ) -> str:
        """构建ffmpeg解码命令"""
        input_path = input_path.replace('\\', '/')
        output_pattern = output_pattern.replace('\\', '/')

        # 基础命令
        cmd = f'ffmpeg -y -i "{input_path}"'

        # 开始时间
        if start_time > 0:
            cmd += f' -ss {start_time}'

        # 持续时间
        if duration is not None:
            cmd += f' -t {duration}'

        # 帧间隔过滤器
        if frame_interval > 1:
            cmd += f' -vf "select=not(mod(n\,{frame_interval}))"'
        
        # 强制指定像素格式（控制输出位深度）
        if bit_depth == 8:
            # 8bit: 每通道8bit，RGB共24bit
            cmd += ' -pix_fmt rgb24'
        elif bit_depth == 10:
            # 16bit: 每通道16bit，RGB共48bit（PNG不支持真正的10bit）
            cmd += ' -pix_fmt rgb48le'

        # 输出格式
        cmd += f' -vsync vfr "{output_pattern}"'

        return cmd

    def get_video_info(self, video_path: str) -> Optional[Dict[str, Any]]:
        """获取视频文件信息"""
        try:
            if ffmpeg:
                probe = ffmpeg.probe(video_path)
                video_info = next(stream for stream in probe['streams'] if stream['codec_type'] == 'video')

                return {
                    'width': int(video_info['width']),
                    'height': int(video_info['height']),
                    'fps': eval(video_info['r_frame_rate']),
                    'total_frames': int(video_info['nb_frames']),
                    'duration': float(video_info['duration']),
                    'codec': video_info['codec_name'],
                    'bit_depth': video_info.get('bits_per_raw_sample', 8)
                }
            else:
                # 备用方法：使用OpenCV
                cap = cv2.VideoCapture(video_path)
                if not cap.isOpened():
                    return None

                info = {
                    'width': int(cap.get(cv2.CAP_PROP_FRAME_WIDTH)),
                    'height': int(cap.get(cv2.CAP_PROP_FRAME_HEIGHT)),
                    'fps': cap.get(cv2.CAP_PROP_FPS),
                    'total_frames': int(cap.get(cv2.CAP_PROP_FRAME_COUNT)),
                    'duration': 0,
                    'codec': 'unknown',
                    'bit_depth': 8
                }
                cap.release()

                if info['fps'] > 0 and info['total_frames'] > 0:
                    info['duration'] = info['total_frames'] / info['fps']

                return info
        except Exception as e:
            print(f"获取视频信息失败: {str(e)}")
            return None

    def validate_paths(self, input_path: str, output_path: str) -> Tuple[bool, str]:
        """验证输入输出路径"""
        if not input_path or not output_path:
            return False, "输入路径和输出路径不能为空"

        if not os.path.exists(input_path):
            return False, f"输入路径不存在: {input_path}"

        output_dir = os.path.dirname(output_path)
        if output_dir and not os.path.exists(output_dir):
            try:
                os.makedirs(output_dir)
            except Exception as e:
                return False, f"无法创建输出目录: {str(e)}"

        return True, "路径验证通过"

    def stop_encoding(self):
        """停止当前编码进程"""
        if self.current_encode_process:
            try:
                self.current_encode_process.terminate()
                # 等待进程终止
                self.current_encode_process.wait(timeout=5)
            except Exception as e:
                # 如果terminate失败，强制kill
                try:
                    self.current_encode_process.kill()
                except:
                    pass
            finally:
                self.current_encode_process = None

    def stop_decoding(self):
        """停止当前解码进程"""
        if self.current_decode_process:
            try:
                self.current_decode_process.terminate()
                # 等待进程终止
                self.current_decode_process.wait(timeout=5)
            except Exception as e:
                # 如果terminate失败，强制kill
                try:
                    self.current_decode_process.kill()
                except:
                    pass
            finally:
                self.current_decode_process = None