##------------------------------------------------------------------------------------------------------------------
'''
程序说明：
  多线程运行的人体检测摄像头程序。

安装说明：
    需要安装 openhardwaremonitor
     https://openhardwaremonitor.org/downloads/
     OpenHardwareMonitor是一款开源的监控电脑硬件的小工具。

    官网：https://openhardwaremonitor.org/
    GitHub：https://github.com/openhardwaremonitor/openhardwaremonitor

    这款小工具可以监视电脑主板、CPU、GPU、内存、风扇和硬盘，可以监视包括使用率、温度、频率等参数。
    OpenHardwareMonitor还支持使用悬浮窗显示用户需要显示的部分硬件设备的信息，对于需要时刻了解自己电脑状态的朋友比较有用。

安装依赖：
    1 pip install imutils
    2 pip install moviepy
    3 pip install pyaudio
    4 pip install yolox
    5 pip install psutil
    6 pip install wmi


使用示例：

bash
# 使用默认摄像头（ID=1）
python script.py

# 使用指定摄像头（如ID=1）
python 多线程-人体检测-参数输入.py --camera-id 1

# 使用指定摄像头和分辨率
python 多线程-人体检测-参数输入.py --camera-id 2 --width 1280 --height 720 --fps 25
这样修改后，您就可以通过命令行参数灵活指定要使用的摄像头ID了。

#########============================================
常用 YOLO26 系列权重文件，位于项目根目录：

yolo26n.pt — Nano 版本，轻量高效
yolo26s.pt — Small 版本，通用推荐
yolo26m.pt — Medium 版本，精度与速度均衡
yolo26l.pt — Large 版本，高精度场景适用
yolo26x.pt — Extra Large，最大容量模型
#####========================================

更新日志：
     2025-12-25 自动添加日志目录
     2026-01-30 统一音频参数设置
     2026-01-22 增加视频分辨率定义
     2026-01-26 增加视频帧率控制
     2026-01-27 增加摄像头ID参数输入
     2026-01-27 添加信号处理支持正常退出，包括p.terminate()
     2026-01-28 增加线程方式写入视频文件提升效率
     2026-02-03 增加GPU处理
     2026-02-04 消除错误： Win32 exception occurred releasing IUnknown at 0x000001D043517930
                sys.coinit_flags = 0  # 设置COM初始化标志
                这里的 0 对应的是 COINIT_APARTMENTTHREADED，它告诉COM：
                具体效果：
                    切换到STA模式：强制Python使用单线程公寓模型
                    兼容Office应用：更好地与STA组件（如Office应用）协同工作
                    避免线程冲突：减少多线程访问COM对象时的冲突
                这个解决方案的本质是确保Python的COM线程模型与你要操作的COM对象（特别是Office应用）所期望的模型保持一致，从而避免在释放对象时发生访问冲突。

     2026-02-15 增加GPU性能检测
     2026-02-20 openCV窗口显示中文
     2026-02-22 增加人脸识别检测


                                            作者：whm
                                            日期：2024-10-08
                                            更新：2026-02-22
'''
##-------------------------------------------------------------------------------------------------------------------
import sys; sys.coinit_flags = 0    # 可用消除错误： Win32 exception occurred releasing IUnknown at 0x000001D043517930
import queue
import numpy as np
import threading
from copy import deepcopy
from imutils.video import FPS
import cv2 as cv
import win32gui
import time
import datetime
import pyaudio
import wave
import psutil
import os
import wmi
import argparse  # 添加argparse模块用于命令行参数解析
import signal  # 添加signal模块用于信号处理
import atexit  # 添加atexit模块用于程序退出时的清理
from ultralytics import YOLO  # 使用Ultralytics官方库[citation:4]
from global_shared_config import SharedMemoryManager
from collections import deque
import GPUtil  # 新增导入，用于获取GPU信息
import subprocess
# ===================== 引入 face_recognition 库 =====================
import face_recognition

# ===================== 核心参数 =====================
THRESHOLD         = 0.5               # 欧氏距离阈值（适用于 face_recognition 128维向量）
SCALE_FACTOR      = 1                  # 图像缩放系数，提高处理速度,一般为2

DB_PATH = os.path.join(os.getcwd(), "face_db")

# 线程退出标记
thread_exit = False
system_exit = False

# 音频参数
WAV_BUFFER_TIME_DEALY = 4        #音频缓存时长4s，人工凭感觉测试所得
WAV_FORMAT = pyaudio.paInt16     # 音频格式
WAV_CHANNELS = 1                 # 音频声道数  default:2
WAV_RATE = 48000                 # 音频分辨率  default:44100
wavframes = []
wf = None
audio_record_flag = True

# 日志文件
logfilename = f"runs/detect/person_{str(datetime.datetime.now())[:19].replace(':', '_')}.log"

# 摄像头ID变量（将在这里设置默认值）
camera_id = 0  # 默认摄像头ID为0

# 全局变量用于资源清理
global_stream = None
global_paudio = None
global_outmp4 = None
global_threads_dict = {}
global_all_threads = []

def draw_faces(frame, faces_info):
    """
    在图像上绘制人脸框、姓名和置信度
    :param frame: 要绘制的图像（会被直接修改）
    :param faces_info: 人脸信息列表，每个元素包含 rect, name, score, color
    :return: 检测到的人名列表（不含 Unknown）
    """
    detected_names = []
    for face in faces_info:
        x, y, w, h = face["rect"]
        color = face["color"]
        name = face["name"]
        score = face["score"]

        # 绘制人脸框
        cv.rectangle(frame, (x, y), (x + w, y + h), color, 2)

        # 绘制标签：姓名 + 置信度
        label = f"{name} {score:.2f}"
        cv.putText(frame, label, (x, y - 10),
                    cv.FONT_HERSHEY_SIMPLEX, 0.6, color, 2)

        if name != "Unknown":
            detected_names.append(name)
    return detected_names


class DetectionThread(threading.Thread):
    """
    人脸检测与识别线程类（基于 face_recognition）
    从队列获取帧，执行检测、识别，更新最新结果。
    """
    def __init__(self, db_array, db_ids, threshold=THRESHOLD):
        super().__init__()
        self.db_array = db_array
        self.db_ids = db_ids
        self.threshold = threshold
        self.daemon = True

        # 线程通信
        self.frame_queue = queue.Queue(maxsize=1)
        self.result_lock = threading.Lock()
        self.latest_result = {'frame_id': -1, 'faces': []}
        self.stop_event = threading.Event()

    @staticmethod
    def load_database(db_path):
        """
        预计算人脸库特征向量（使用 face_recognition）
        返回: (embeddings_array, identities_list)
        """
        embeddings_list = []
        identities_list = []
        if not os.path.exists(db_path):
            print(f"❌ 数据库路径不存在: {db_path}")
            return np.array([]), []

        print("\n正在预加载人脸库特征...")
        for person_name in os.listdir(db_path):
            person_dir = os.path.join(db_path, person_name)
            if not os.path.isdir(person_dir):
                continue
            for img_file in os.listdir(person_dir):
                if not img_file.lower().endswith(('png', 'jpg', 'jpeg')):
                    continue
                img_path = os.path.join(person_dir, img_file)
                try:
                    # 读取图像并转换为 RGB
                    img = cv.imread(img_path)
                    img_rgb = cv.cvtColor(img, cv.COLOR_BGR2RGB)
                    # 计算人脸编码（假设每张图只有一张脸）
                    face_encodings = face_recognition.face_encodings(img_rgb)
                    if len(face_encodings) > 0:
                        emb = face_encodings[0]
                        embeddings_list.append(emb)
                        identities_list.append(img_path)   # 存储路径，用于提取人名
                        print(f"  已加载: {img_path}")
                    else:
                        print(f"  未检测到人脸: {img_path}")
                except Exception as e:
                    print(f"  加载失败 {img_path}: {e}")
                    continue

        if embeddings_list:
            embeddings_array = np.array(embeddings_list)
            print(f"\n✅ 人脸库加载完成，共 {len(embeddings_list)} 张人脸")
            return embeddings_array, identities_list
        else:
            print("\n⚠️ 数据库为空或加载失败，所有人将显示为 Unknown")
            return np.array([]), []

    def run(self):
        """线程主循环"""
        global thread_exit

        while not self.stop_event.is_set() and not thread_exit:
            try:
                frame_data = self.frame_queue.get(timeout=0.1)
            except queue.Empty:
                continue

            if frame_data is None:
                break

            frame, frame_id = frame_data
            faces_info = []

            # 缩放图像以提高检测速度
            small_frame = cv.resize(frame, (0, 0), fx=1/SCALE_FACTOR, fy=1/SCALE_FACTOR)
            small_frame_rgb = cv.cvtColor(small_frame, cv.COLOR_BGR2RGB)

            try:
                # 1. 检测人脸位置（使用 HOG 模型，可改为 'cnn' 需 GPU）
                face_locations = face_recognition.face_locations(small_frame_rgb)

                if len(face_locations) == 0:
                    # 无人脸时直接更新空结果
                    with self.result_lock:
                        self.latest_result['frame_id'] = frame_id
                        self.latest_result['faces'] = []
                    continue

                # 2. 获取人脸编码
                face_encodings = face_recognition.face_encodings(small_frame_rgb, face_locations)

                # 遍历每个人脸
                for i, (face_loc, face_encoding) in enumerate(zip(face_locations, face_encodings)):
                    # 将缩放后的人脸框坐标映射回原图
                    top, right, bottom, left = face_loc
                    top *= SCALE_FACTOR
                    right *= SCALE_FACTOR
                    bottom *= SCALE_FACTOR
                    left *= SCALE_FACTOR

                    # 与数据库比对
                    if len(self.db_array) > 0:
                        distances = np.linalg.norm(self.db_array - face_encoding, axis=1)
                        min_idx = np.argmin(distances)
                        min_dist = distances[min_idx]
                        best_id = self.db_ids[min_idx]

                        if min_dist <= self.threshold:
                            name = os.path.basename(os.path.dirname(best_id))
                            color = (0, 255, 200)
                            score = max(0, 1 - min_dist / self.threshold)
                        else:
                            name = "Unknown"
                            color = (0, 0, 255)
                            score = 0.0
                    else:
                        name = "Unknown"
                        color = (0, 0, 255)
                        score = 0.0

                    # 组装人脸信息（不再包含眼睛状态）
                    faces_info.append({
                        "rect": (left, top, right - left, bottom - top),  # (x, y, w, h)
                        "name": name,
                        "score": score,
                        "color": color
                    })

            except Exception as e:
                print(f"\n检测线程处理帧 {frame_id} 时出错: {e}")

            # 更新最新结果
            with self.result_lock:
                self.latest_result['frame_id'] = frame_id
                self.latest_result['faces'] = faces_info

    def submit_frame(self, frame, frame_id):
        try:
            while not self.frame_queue.empty():
                try:
                    self.frame_queue.get_nowait()
                except queue.Empty:
                    break
            self.frame_queue.put_nowait((frame, frame_id))
        except queue.Full:
            pass

    def get_latest_result(self):
        with self.result_lock:
            return self.latest_result['faces'].copy(), self.latest_result['frame_id']

    def stop(self):
        self.stop_event.set()
        try:
            self.frame_queue.put_nowait(None)
        except queue.Full:
            pass





def signal_handler(sig, frame):
    """信号处理函数，用于优雅退出"""
    global thread_exit, system_exit
    signal_name = "未知信号"

    # 确定信号名称
    if sig == signal.SIGINT:
        signal_name = "SIGINT (Ctrl+C)"
    elif sig == signal.SIGTERM:
        signal_name = "SIGTERM (终止信号)"
    elif sig == signal.SIGABRT:
        signal_name = "SIGABRT (异常终止)"
    elif hasattr(signal, 'SIGBREAK') and sig == signal.SIGBREAK:
        signal_name = "SIGBREAK (Ctrl+Break)"

    print(f"\n接收到信号 {signal_name} ({sig})，正在优雅退出程序...")
    saveLogs(f"接收到退出信号 {signal_name} ({sig})，正在优雅退出程序")

    # 设置退出标志
    thread_exit = True
    system_exit = True

    # 如果可能，尽快执行清理
    cleanup_resources()

    # 如果是SIGTERM，我们需要尽快退出
    if sig == signal.SIGTERM:
        print("SIGTERM信号接收，立即退出进程")
        # 强制退出但先尝试清理
        os._exit(0)


def register_exit_handlers():
    """注册退出处理器"""
    # 注册信号处理器
    signal.signal(signal.SIGINT, signal_handler)  # Ctrl+C
    signal.signal(signal.SIGTERM, signal_handler)  # 终止信号 p.terminate()

    # 在某些系统上可能支持的其他信号
    try:
        signal.signal(signal.SIGABRT, signal_handler)  # 异常终止
    except AttributeError:
        pass  # 某些平台可能没有这个信号

    try:
        # Windows上的Ctrl+Break
        if hasattr(signal, 'SIGBREAK'):
            signal.signal(signal.SIGBREAK, signal_handler)
    except AttributeError:
        pass

    # 注册atexit处理器
    atexit.register(cleanup_resources)


def parse_arguments():
    """解析命令行参数"""
    parser = argparse.ArgumentParser(description='多线程人体检测摄像头程序')
    parser.add_argument('--camera-id', type=int, default=0,
                        help='摄像头ID（默认值：0）')
    parser.add_argument('--width', type=int, default=1920,
                        help='视频宽度（默认值：1920）')
    parser.add_argument('--height', type=int, default=1080,
                        help='视频高度（默认值：1080）')
    parser.add_argument('--fps', type=float, default=30.0,
                        help='视频帧率（默认值：30.0）')
    return parser.parse_args()


def saveLogs(logs):
    """保存日志文件"""
    global logfilename
    nowtime = str(datetime.datetime.now())[:19]
    try:
        with open(logfilename, 'a') as f:
            f.write(nowtime + " " + logs + "\r")
    except Exception as e:
        print(f"保存日志失败: {e}")


def create_directories(path):
    """
    创建目录（包括所有必要的父目录），如果已存在则不做任何操作

    参数:
        path (str): 目录路径，支持多级子目录

    返回:
        bool: 成功返回True，失败返回False
    """
    try:
        os.makedirs(path, exist_ok=True)
        return os.path.isdir(path)
    except Exception:
        return False


# 定义获取系统性能指标的多线程类
class myThreadSyetemInfo(threading.Thread):
    def __init__(self, pid):
        super(myThreadSyetemInfo, self).__init__()
        self.one_info = None
        self.pid = pid
        self.count = 0
        self.jl_exit = 0
        self._stop_event = threading.Event()
        self.daemon = True  # 设置为守护线程，主程序退出时会自动结束

    def get_cpu_temperature(self):
        try:
            w = wmi.WMI(namespace="root\OpenHardwareMonitor")
            temperature_infos = w.Sensor()
            resultstr = ''
            for sensor in temperature_infos:
                if sensor.SensorType == 'Temperature' and 'Core' in sensor.Name:
                    resultstr += f'{sensor.Name} : {sensor.Value}°C '
            return resultstr
        except Exception as e:
            return f"获取温度失败: {str(e)}"

    def get_currprocess_use(self):
        try:
            current_process = psutil.Process(self.pid)
            memory_info = current_process.memory_info()
            return memory_info.rss, memory_info.vms
        except (psutil.NoSuchProcess, psutil.AccessDenied):
            return 0, 0

    def get_cpu_usage(self):
        try:
            cpu_usage = psutil.cpu_percent(interval=1)
            return cpu_usage
        except Exception:
            return 0

    def get_memory_usage(self):
        try:
            memory = psutil.virtual_memory()
            memory_usage = memory.percent
            return memory_usage
        except Exception:
            return 0

    # 新增：获取GPU信息
    def get_gpu_info(self):
        """
        使用GPUtil获取所有可用NVIDIA GPU的利用率、显存和温度信息。
        返回格式化字符串，若无GPU或出错则返回提示信息。
        """
        try:
            gpus = GPUtil.getGPUs()
            if not gpus:
                return "未检测到GPU"
            info_str = ""
            for i, gpu in enumerate(gpus):
                # 获取显存使用比例
                mem_used = gpu.memoryUsed
                mem_total = gpu.memoryTotal
                mem_percent = (mem_used / mem_total) * 100 if mem_total > 0 else 0
                info_str += (f"GPU {i}: 利用率 {gpu.load*100:.1f}% | "
                             f"显存 {mem_used:.0f}/{mem_total:.0f} MB ({mem_percent:.1f}%) | "
                             f"温度 {gpu.temperature}°C\n")
            return info_str.strip()
        except ImportError:
            return "请安装GPUtil库以获取GPU信息 (pip install GPUtil)"
        except Exception as e:
            return f"获取GPU信息失败: {str(e)}"

    def showSystemInfo(self):
        global system_exit
        try:
            rss, vms = self.get_currprocess_use()
            cpu_usage = self.get_cpu_usage()
            memory_usage = self.get_memory_usage()
            get_cpu_temperature = self.get_cpu_temperature()
            gpu_info = self.get_gpu_info()  # 新增：获取GPU信息

            if self.count == 10:
                self.one_info = rss, vms, cpu_usage, memory_usage

            if self.one_info == None:
                currInfo = f"当前程序 常驻内存: size={rss / 1024 ** 2:.2f} MB, 虚拟内存={vms / 1024 ** 2:.2f} MB"
                print(f"{currInfo}\n系统CPU占用率：{cpu_usage}% \n系统内存占用率：{memory_usage}%")
                print(get_cpu_temperature)
                # 新增：输出GPU信息
                print(gpu_info)
            else:
                rss1, vms1, cpu_usage1, memory_usage1 = self.one_info
                currInfo = f"当前程序 常驻内存: size={rss / 1024 ** 2:.2f} MB 增长{(rss - rss1) / 1024 ** 2:.2f} MB , 虚拟内存={vms / 1024 ** 2:.2f} MB 增长{(vms - vms1) / 1024 ** 2:.2f} MB 系统CPU占用率：{cpu_usage}% {get_cpu_temperature}"
                print(
                    f"{currInfo}\n系统CPU占用率：{cpu_usage}%  增长 {cpu_usage - cpu_usage1:.2f}% \n系统内存占用率：{memory_usage}% 增长 {memory_usage - memory_usage1:.2f}%")
                # 新增：输出GPU信息（注意此处未记录历史，仅显示当前值）
                currInfo = currInfo + gpu_info
                print(gpu_info)

                if vms - vms1 > vms1:
                    self.jl_exit += 1
                else:
                    self.jl_exit = 0

                if self.jl_exit > 10:
                    system_exit = True
                else:
                    system_exit = False

                saveLogs(currInfo)
        except Exception as e:
            print(f"显示系统信息失败: {e}")

    def stop(self):
        """停止线程"""
        self._stop_event.set()

    def run(self) -> None:
        while not self._stop_event.is_set() and not thread_exit:
            self.showSystemInfo()
            if self.count < 30:
                self.count += 1
            # 使用带超时的等待，以便更频繁地检查停止标志
            try:
                self._stop_event.wait(5)
            except Exception:
                break  # 如果等待被中断，退出循环
# 开启音频流监测
def startWareStream():
    CHUNK = 1024
    FORMAT = WAV_FORMAT
    CHANNELS = WAV_CHANNELS
    RATE = WAV_RATE

    timeDealy = WAV_BUFFER_TIME_DEALY     ##音频缓存时长4s
    totalbuffer = int(RATE / CHUNK * timeDealy)
    print(f'totalbuffer = {totalbuffer}')

    p = pyaudio.PyAudio()

    def callback(in_data, frame_count, time_info, status):
        global wf
        try:
            if wf == None:
                wavframes.append(in_data)
                if len(wavframes) > totalbuffer:
                    del wavframes[0]
            else:
                try:
                    wf.writeframes(in_data)
                except Exception as e:
                    print("  音频记录回调函数出现异常:", e)
                    saveLogs(f"音频记录回调函数出现异常:{str(e)}")
            if audio_record_flag and not thread_exit:
                return (in_data, pyaudio.paContinue)
            else:
                return (in_data, pyaudio.paComplete)
        except Exception:
            return (in_data, pyaudio.paComplete)

    stream = p.open(format=FORMAT,
                    channels=CHANNELS,
                    rate=RATE,
                    input=True,
                    frames_per_buffer=CHUNK,
                    stream_callback=callback)
    stream.start_stream()
    return stream, p


# 音频流写入文件
def streamToFile(filename, p):
    CHANNELS = WAV_CHANNELS
    FORMAT = WAV_FORMAT
    RATE = WAV_RATE
    try:
        wfile = wave.open(filename, 'wb')
        wfile.setnchannels(CHANNELS)
        wfile.setsampwidth(p.get_sample_size(FORMAT))
        wfile.setframerate(RATE)
        print(f'frames length = {len(wavframes)}')
        wfile.writeframes(b''.join(wavframes))
        wavframes.clear()
        return wfile
    except Exception as e:
        print(f"创建音频文件失败: {e}")
        return None


# 关闭音频文件
def stopWriteFile(wfile):
    if wfile != None:
        try:
            wfile.close()
        except Exception as e:
            print(f"关闭音频文件失败: {e}")
    return None


# 关闭音频流
def stopWareStream(stream, p):
    print("* 停止音频流")
    try:
        if stream.is_active():
            stream.stop_stream()
        stream.close()
        p.terminate()
        print("* 音频流已停止!")
    except Exception as e:
        print(f"* 停止音频流时出错: {e}")


# # 把视频与音频文件进行合并的功能
#def mergeMP4andAudio(mp4_filename, wav_filename, mp4_audio_filename):
    """
    简单版从头合并：音频从0秒开始，音频结束后视频剩余部分静音
    """
    # try:
    #     from moviepy.editor import VideoFileClip, AudioFileClip, CompositeAudioClip
    #     from moviepy.audio.AudioClip import AudioClip
    #
    #     # 读取文件
    #     video = VideoFileClip(mp4_filename)
    #     audio = AudioFileClip(wav_filename)
    #
    #     print(f"视频时长: {video.duration:.2f}秒")
    #     print(f"音频时长: {audio.duration:.2f}秒")
    #
    #     # 如果音频短于视频，添加静音
    #     if audio.duration < video.duration:
    #         # 计算需要添加的静音时长
    #         silence_duration = video.duration - audio.duration
    #
    #         # 创建静音段
    #         silence = AudioClip(lambda t: 0, duration=silence_duration).set_fps(audio.fps)
    #
    #         # 组合音频：原始音频 + 静音
    #         final_audio = CompositeAudioClip([
    #             audio,
    #             silence.set_start(audio.duration)
    #         ])
    #         print(f"音频结束后添加{silence_duration:.2f}秒静音")
    #     elif audio.duration > video.duration:
    #         # 音频长于视频，截断音频
    #         audio = audio.subclip(0, video.duration)
    #         final_audio = audio
    #         print(f"音频长于视频，已截断为{video.duration:.2f}秒")
    #     else:
    #         # 时长相等
    #         final_audio = audio
    #
    #     # 设置音频到视频
    #     final_video = video.set_audio(final_audio)
    #
    #     # 输出
    #     final_video.write_videofile(
    #         mp4_audio_filename,
    #         codec='libx264',
    #         audio_codec='aac',
    #         audio_bitrate='192k',
    #         preset='medium'
    #     )
    #
    #     # 清理资源
    #     video.close()
    #     audio.close()
    #     final_video.close()
    #
    #     print("合并完成")
    #     return True
    #
    #
    # except Exception as e:
    #     print(f"错误: {e}")
    #     import traceback
    #     traceback.print_exc()
    #     return False
    # # """
    # #    使用 ffmpeg 直接合并视频和音频，不依赖 moviepy 解析文件头，
    # #    避免 'video_fps' KeyError。
    # #    """
    # # try:
    # #     cmd = [
    # #         'ffmpeg', '-y',
    # #         '-i', mp4_filename,
    # #         '-i', wav_filename,
    # #         '-c:v', 'copy',  # 视频流直接复制，不重新编码
    # #         '-c:a', 'aac',  # 音频编码为 AAC（兼容性好）
    # #         '-shortest',  # 以较短的流为准
    # #         '-movflags', '+faststart',  # 便于网络播放
    # #         mp4_audio_filename
    # #     ]
    # #     proc = subprocess.run(cmd, capture_output=True, text=True)
    # #     if proc.returncode != 0:
    # #         print(f"ffmpeg 合并失败:\n{proc.stderr}")
    # #         return False
    # #     print("合并完成")
    # #     return True
    # except Exception as e:
    #     print(f"合并异常: {e}")
    #     return False
def mergeMP4andAudio(mp4_filename, wav_filename, mp4_audio_filename):
    """
    使用 ffmpeg 流复制合并视频和音频，无重新编码。
    若音频较短则循环播放（或静音），若较长则截断。
    """
    try:
        # 先获取音视频时长，以便决定处理策略（可选）
        # 这里简单使用 -shortest 以保证输出长度等于较短者
        cmd = [
            'ffmpeg', '-y',
            '-i', mp4_filename,
            '-i', wav_filename,
            '-c:v', 'copy',          # 视频流复制
            '-c:a', 'aac',           # 音频重编码为 AAC（若原格式不兼容可改 copy）
            '-shortest',             # 以较短的流结束
            '-movflags', '+faststart',
            mp4_audio_filename
        ]
        proc = subprocess.run(cmd, capture_output=True, text=True, timeout=300)
        if proc.returncode != 0:
            print(f"ffmpeg 合并失败:\n{proc.stderr}")
            saveLogs(f"ffmpeg 合并失败: {proc.stderr}")
            return False
        print("合并完成")
        saveLogs("ffmpeg 合并完成")
        return True
    except subprocess.TimeoutExpired:
        print("ffmpeg 合并超时")
        return False
    except Exception as e:
        print(f"合并异常: {e}")
        saveLogs(f"合并异常: {str(e)}")
        return False


# 定义合并视频与音频的多线程类
class myThreadMP4andAudio(threading.Thread):
    def __init__(self):
        super(myThreadMP4andAudio, self).__init__()
        self.workstatus = True
        self.filenameList = []
        self.status = "STOPPED"
        self._stop_event = threading.Event()
        self.daemon = True  # 设置为守护线程

    def setFilename(self, mp4_filename, wav_filename, mp4_audio_filename,have_unknown):
        self.filenameList.append([mp4_filename, wav_filename, mp4_audio_filename,have_unknown])

    def exit(self):
        self.workstatus = False
        self._stop_event.set()
    def getstatus(self):
        return  self.status

    def stop(self):
        """停止线程"""
        self._stop_event.set()

    def run(self):
        global system_exit
        self.status = "RUNNING"
        try:
            while not self._stop_event.is_set() and (self.workstatus or len(self.filenameList) > 0):
                if len(self.filenameList) > 0:
                    mp4_filename, wav_filename, mp4_audio_filename,have_unknown = self.filenameList[0]
                    if have_unknown:
                        # 保留原音频，新音频从第0秒开始
                        mergeMP4andAudio(mp4_filename, wav_filename, mp4_audio_filename)
                    else:
                        # 假设 mp4_audio_filename 已经定义
                        src = mp4_audio_filename

                        # 生成目标文件名：例如在原文件名后添加 "_backup"
                        base, ext = os.path.splitext(src)
                        dst_mp4_audio_filename = base + "_存在whm" + ext  # 例如：..._audio-cam0_backup.mp4
                        mergeMP4andAudio(mp4_filename, wav_filename, dst_mp4_audio_filename)


                    del self.filenameList[0]
                    print(f'合并文件完成 {mp4_audio_filename}!')
                    saveLogs(f'合并文件完成 {mp4_audio_filename}!')
                    self.status = 'TERMINATED'
                else:
                    # 使用带超时的等待，以便更频繁地检查停止标志
                    try:
                        self._stop_event.wait(1)
                    except Exception:
                        break
        except Exception as e:
            self.status = 'EXCEPTION'
            print(f'myThreadMP4andAudio 进程出错：{e}')
            saveLogs(f'合并音频与视频 ：myThreadMP4andAudio 进程出错：{e}')
            system_exit = True
        finally:
            self.status = 'TERMINATED'

    def restart(self):
        if self.status == 'TERMINATED':
            self.start()

# backend_target_pairs = [
#     [cv.dnn.DNN_BACKEND_OPENCV, cv.dnn.DNN_TARGET_CPU],
#     [cv.dnn.DNN_BACKEND_CUDA, cv.dnn.DNN_TARGET_CUDA],
#     [cv.dnn.DNN_BACKEND_CUDA, cv.dnn.DNN_TARGET_CUDA_FP16],
#     [cv.dnn.DNN_BACKEND_TIMVX, cv.dnn.DNN_TARGET_NPU],
#     [cv.dnn.DNN_BACKEND_CANN, cv.dnn.DNN_TARGET_NPU]
# ]
#
# classes = ('person', 'bicycle', 'car', 'motorcycle', 'airplane', 'bus',
#            'train', 'truck', 'boat', 'traffic light', 'fire hydrant',
#            'stop sign', 'parking meter', 'bench', 'bird', 'cat', 'dog',
#            'horse', 'sheep', 'cow', 'elephant', 'bear', 'zebra', 'giraffe',
#            'backpack', 'umbrella', 'handbag', 'tie', 'suitcase', 'frisbee',
#            'skis', 'snowboard', 'sports ball', 'kite', 'baseball bat',
#            'baseball glove', 'skateboard', 'surfboard', 'tennis racket',
#            'bottle', 'wine glass', 'cup', 'fork', 'knife', 'spoon', 'bowl',
#            'banana', 'apple', 'sandwich', 'orange', 'broccoli', 'carrot',
#            'hot dog', 'pizza', 'donut', 'cake', 'chair', 'couch',
#            'potted plant', 'bed', 'dining table', 'toilet', 'tv', 'laptop',
#            'mouse', 'remote', 'keyboard', 'cell phone', 'microwave',
#            'oven', 'toaster', 'sink', 'refrigerator', 'book', 'clock',
#            'vase', 'scissors', 'teddy bear', 'hair drier', 'toothbrush')


# def letterbox(srcimg, target_size=(640, 640)):
#     padded_img = np.ones((target_size[0], target_size[1], 3)).astype(np.float32) * 114.0
#     ratio = min(target_size[0] / srcimg.shape[0], target_size[1] / srcimg.shape[1])
#     resized_img = cv.resize(
#         srcimg, (int(srcimg.shape[1] * ratio), int(srcimg.shape[0] * ratio)), interpolation=cv.INTER_LINEAR
#     ).astype(np.float32)
#     padded_img[: int(srcimg.shape[0] * ratio), : int(srcimg.shape[1] * ratio)] = resized_img
#     return padded_img, ratio
#
#
# def unletterbox(bbox, letterbox_scale):
#     return bbox / letterbox_scale


# def vis(dets, srcimg, letterbox_scale, camera_id, drawCircle, fps=None, haveError=False):
#     res_img = srcimg
#     if fps is not None:
#         fps_label = "FPS: %.2f" % fps
#         cv.putText(res_img, fps_label, (10, 25), cv.FONT_HERSHEY_SIMPLEX, 1, (0, 0, 255), 2)
#
#     timestr = time.strftime("%Y-%m-%d %X", time.localtime()) + " camera:" + str(camera_id)
#     center_coordinates = (390, 20)
#     radius = 5
#     color = (0, 255, 0)
#     colortext = (0, 255, 255)
#     if haveError:
#         color = (0, 0, 255)
#         colortext = (0, 0, 255)
#
#     thickness = -1
#
#     cv.putText(res_img, timestr, (400, 25), cv.FONT_HERSHEY_SIMPLEX, 0.6, colortext, 1)
#     if drawCircle:
#         cv.circle(res_img, center_coordinates, radius, color, thickness)
#
#     havePerson = False
#     personBoxs = []
#
#     for det in dets:
#         box = unletterbox(det[:4], letterbox_scale).astype(np.int32)
#         score = det[-2]
#         cls_id = int(det[-1])
#         if cls_id == 0:
#             havePerson = True
#             personBoxs.append(box.tolist())
#         x0, y0, x1, y1 = box
#
#         text = '{}:{:.1f}%'.format(classes[cls_id], score * 100)
#         font = cv.FONT_HERSHEY_SIMPLEX
#         txt_size = cv.getTextSize(text, font, 0.4, 1)[0]
#         cv.rectangle(res_img, (x0, y0), (x1, y1), (0, 255, 0), 2)
#         cv.rectangle(res_img, (x0, y0 + 1), (x0 + txt_size[0] + 1, y0 + int(1.5 * txt_size[1])), (255, 255, 255), -1)
#         cv.putText(res_img, text, (x0, y0 + txt_size[1]), font, 0.4, (0, 0, 0), thickness=1)
#
#     return res_img, havePerson, personBoxs

def vis(frame, detections, camera_id, drawCircle, fps=None, haveError=False):
    #print("vis(frame, detections, camera_id, drawCircle, fps=None, haveError=False):")
    """在帧上绘制检测结果"""
    vis_frame = frame

    # 绘制FPS（如果提供）
    if fps is not None:
        cv.putText(vis_frame, f"FPS: {fps:.1f}",
                    (10, 30), cv.FONT_HERSHEY_SIMPLEX, 1, (0, 255, 0), 2)

    # 绘制时间戳和相机ID
    #timestamp = time.strftime("%Y-%m-%d %H:%M:%S")
    timestamp = time.strftime("%Y-%m-%d %X", time.localtime())
    timestamp = f"{timestamp} Camera:{camera_id}"
    center_coordinates = (390, 20)
    radius = 5
    color = (0, 255, 0)
    colortext = (0, 255, 255)
    if haveError:
        color = (0, 0, 255)
        colortext = (0, 0, 255)

    thickness = -1
    # 绘制绿色小灯
    cv.putText(vis_frame, timestamp, (400, 25), cv.FONT_HERSHEY_SIMPLEX, 0.6, colortext, 1)
    if drawCircle:
        cv.circle(vis_frame, center_coordinates, radius, color, thickness)

    # 绘制检测框
    have_person = False
    person_boxes = []

    for det in detections:
        x1, y1, x2, y2 = det['bbox'].astype(int)
        conf = det['confidence']
        cls_name = det['class_name']

        # 检查是否检测到人
        if cls_name == 'person':
            have_person = True
            person_boxes.append([x1, y1, x2, y2])

        # 绘制边界框
        color = (0, 255, 0) if cls_name == 'person' else (255, 0, 0)
        cv.rectangle(vis_frame, (x1, y1), (x2, y2), color, 2)

        # 绘制标签
        label = f"{cls_name} {conf:.1%}"
        (label_w, label_h), _ = cv.getTextSize(label, cv.FONT_HERSHEY_SIMPLEX, 0.5, 1)
        cv.rectangle(vis_frame, (x1, y1 - label_h - 5),
                      (x1 + label_w, y1), color, -1)
        cv.putText(vis_frame, label, (x1, y1 - 5),
                    cv.FONT_HERSHEY_SIMPLEX, 0.5, (255, 255, 255), 1)

    return vis_frame, have_person, person_boxes


def detectThreadIsActive(threads):
    print("----------------------------------------------------------------------")
    haveERROR = False
    errorDict = []
    global system_exit
    for key in threads:
        if threads[key].is_alive():
            print(f"OK,线程{key},运行正常！！！")
        else:
            print(f"ERROR:线程{key}，运行异常####")
            saveLogs(f"ERROR:线程{key}，运行异常####")
            threads[key].restart()
            saveLogs(f"重启:线程{key}，**************")
            haveERROR = True
            system_exit = True
            errorDict.append(key)
    print("")
    return haveERROR, errorDict


def cleanup_resources():
    """清理所有资源"""
    global thread_exit, system_exit, wf, global_stream, global_paudio, global_outmp4
    global global_threads_dict, global_all_threads

    print("正在清理所有资源...")

    # 设置退出标志
    thread_exit = True
    system_exit = True

    # 1. 先停止所有线程（包括视频写入线程）
    print("正在停止所有线程...")

    # 首先停止视频写入线程（如果存在）
    video_writer_thread = None
    for thread_name, thread_obj in global_threads_dict.items():
        if "video_writer_thread" in thread_name or hasattr(thread_obj, 'write_frame'):
            video_writer_thread = thread_obj
            break

    # 停止视频写入线程
    if video_writer_thread is not None and hasattr(video_writer_thread, 'stop'):
        print("正在停止视频写入线程...")
        try:
            video_writer_thread.stop()
            # 等待视频写入线程完成
            video_writer_thread.join(timeout=2.0)
            if video_writer_thread.is_alive():
                print("警告: 视频写入线程未能在超时时间内结束")
        except Exception as e:
            print(f"停止视频写入线程失败: {e}")

    # 停止其他线程
    for thread in global_all_threads:
        #thread.stop()
        print("global_all_thread:",thread)
        if thread.is_alive():
            print("   活动线程:", thread)
            try:
                # 跳过已经处理的视频写入线程
                if thread is video_writer_thread:
                    continue

                if hasattr(thread, 'stop'):
                    thread.stop()
                elif hasattr(thread, 'running'):
                    thread.running = False
                elif hasattr(thread, 'exit_flag'):
                    thread.exit_flag = True
            except Exception as e:
                print(f"设置线程停止标志失败: {e}")

    # 2. 等待所有线程结束
    print("正在等待所有线程结束...")
    for thread in global_all_threads:
        if thread.is_alive():
            try:
                thread.join(timeout=1.0)
                if thread.is_alive():
                    print(
                        f"警告: 线程 {thread.name if hasattr(thread, 'name') else type(thread).__name__} 未能在超时时间内结束")
            except Exception as e:
                print(f"等待线程结束失败: {e}")

    # 3. 关闭音频文件
    if wf is not None:
        try:
            wf = stopWriteFile(wf)
            print("音频文件已关闭")
        except Exception as e:
            print(f"关闭音频文件失败: {e}")

    # 4. 关闭音频流
    if global_stream is not None and global_paudio is not None:
        try:
            stopWareStream(global_stream, global_paudio)
            global_stream = None
            global_paudio = None
            print("音频流已关闭")
        except Exception as e:
            print(f"关闭音频流失败: {e}")

    # 5. 清理视频写入器（现在由视频写入线程管理，但确保清理）
    if global_outmp4 is not None:
        try:
            # 注意：如果使用视频写入线程，global_outmp4应该指向线程的current_writer
            # 但线程应该已经释放了它，这里做双重保险
            if hasattr(global_outmp4, 'release'):
                global_outmp4.release()
            global_outmp4 = None
            print("视频写入器已释放")
        except Exception as e:
            print(f"关闭视频写入器失败: {e}")

    # 6. 清理视频写入线程的队列（如果存在）
    if video_writer_thread is not None and hasattr(video_writer_thread, 'queue'):
        try:
            # 清空队列，释放内存
            while not video_writer_thread.queue.empty():
                try:
                    video_writer_thread.queue.get_nowait()
                except:
                    break
            print("视频写入队列已清空")
        except Exception as e:
            print(f"清空视频写入队列失败: {e}")

    # 7. 关闭所有OpenCV窗口
    try:
        cv.destroyAllWindows()
        # 确保窗口关闭
        for i in range(5):
            cv.waitKey(1)
        print("所有OpenCV窗口已关闭")
    except Exception as e:
        print(f"关闭OpenCV窗口失败: {e}")

    # 8. 清理线程列表和字典
    global_threads_dict.clear()
    global_all_threads.clear()

    print("资源清理完成")


# 定义神经网络的多线程类
class myNetInference(threading.Thread):
    def __init__(self, model, max_buffer=2):
        super(myNetInference, self).__init__()
        self.model = model
        # self.image = None
        # self.result = []
        # self.letterbox_scale = []
        # self.startCalu = False
        self.count = 0
        self._stop_event = threading.Event()
        # self.daemon = True  # 设置为守护线程
        self.frame_buffer = deque(maxlen=max_buffer)  # 限制缓冲区大小
        self.result_buffer = deque(maxlen=max_buffer)
        self.lock = threading.Lock()
        self.running = True
        self.daemon = True

    def get_result(self):
        #return self.result
        """获取最新推理结果"""
        with self.lock:
            return self.result_buffer[-1] if self.result_buffer else None

    def get_count(self):
        return self.count

    def set_image(self, image):
        #self.image = image
        self.startCalu = True
        """添加待推理的帧"""
        with self.lock:
            if len(self.frame_buffer) < self.frame_buffer.maxlen:
                self.frame_buffer.append(image)

    def stop(self):
        self.running = False
        self.startCalu =False
        """停止线程"""
        self._stop_event.set()
        if self.is_alive():
            self.join(timeout=2.0)
        with self.lock:
            self.frame_buffer.clear()
            self.result_buffer.clear()
        if hasattr(self,'model'):
            del self.model
        print("myNetInference 线程停止运行！")

    def run(self):
        global thread_exit
        while not self._stop_event.is_set() and not thread_exit:
            #print('myNetInference is run......')
            if self.startCalu:
                self.startCalu = False
                #wprint('myNetInference is run......')
            # 获取待处理帧
                frame = self.frame_buffer.popleft()
                #print("myNetInference frame",frame)
                self.count += 1
                #print(f"myNeyInference count : {self.count}")
                if self.count > 100:
                    self.count = 0
            # YOLOv26推理（无NMS后处理[citation:1][citation:2]）
            # 使用Ultralytics统一API进行推理[citation:4]
                #results = self.model(frame, verbose=False, device='cuda')[0]
                results = self.model(frame, conf=0.65, verbose=False, device='cuda')[0]
                # 解析结果（YOLOv26直接输出最终检测框[citation:1]）
                detections = []
                if results.boxes is not None:
                    boxes = results.boxes.xyxy.cpu().numpy()  # [x1, y1, x2, y2]
                    confs = results.boxes.conf.cpu().numpy()
                    cls_ids = results.boxes.cls.cpu().numpy().astype(int)

                    for box, conf, cls_id in zip(boxes, confs, cls_ids):
                        detections.append({
                            'bbox': box,
                            'confidence': conf,
                            'class_id': cls_id,
                            'class_name': results.names[cls_id]
                        })

                # 存储结果
                with self.lock:
                    self.result_buffer.append({
                        'detections': detections,
                        'original_frame': frame,
                        'timestamp': time.time()
                    })
            else:
                # 短暂休眠以减少CPU或GPU占用,调整神经网络推理的频率
                try:
                    #time.sleep(0.01)
                    time.sleep(0.1)
                except Exception:
                    break
# 摄像头类
class myThreadCamera(threading.Thread):
    def __init__(self, camera_id, img_height, img_width,fps_rate):
        super(myThreadCamera, self).__init__()
        self.camera_id = camera_id
        self.img_height = img_height
        self.img_width = img_width
        self.frame = np.zeros((img_height, img_width, 3), dtype=np.uint8)
        self._stop_event = threading.Event()
        self.cap = None
        self.daemon = True  # 设置为守护线程

        # FPS控制相关变量
        self.target_fps = fps_rate
        self.target_frame_time = 1.0 / self.target_fps  # 每帧目标时间：0.0333秒
        self.last_frame_time = time.time()
        self.frame_count = 0
        self.actual_fps = 0
        self.fps_timer = time.time()

    def get_frame(self):
        return self.frame

    def get_actual_fps(self):
        """获取实际帧率"""
        return self.actual_fps

    def stop(self):
        """停止线程"""
        self._stop_event.set()
        if self.cap and self.cap.isOpened():
            self.cap.release()

    def run(self):
        global thread_exit
        self.cap = cv.VideoCapture(self.camera_id,cv.CAP_DSHOW)  # 提升打开速度

        # 设置摄像头参数
        self.cap.set(cv.CAP_PROP_FRAME_WIDTH, self.img_width)
        self.cap.set(cv.CAP_PROP_FRAME_HEIGHT, self.img_height)
        self.cap.set(cv.CAP_PROP_BUFFERSIZE, 1)  # 减少缓冲区，降低延迟

        # 尝试设置摄像头FPS
        self.cap.set(cv.CAP_PROP_FPS, self.target_fps)

        # 获取摄像头实际支持的FPS
        actual_camera_fps = self.cap.get(cv.CAP_PROP_FPS)
        print(f"摄像头 ID {self.camera_id} 支持的FPS: {actual_camera_fps}")

        if actual_camera_fps <= 0:
            print(f"警告：无法获取摄像头 {self.camera_id} 的FPS，使用默认设置")
        elif actual_camera_fps < self.target_fps:
            print(f"警告：摄像头 {self.camera_id} 最大只支持 {actual_camera_fps} FPS，将使用 {actual_camera_fps} FPS")
            self.target_fps = actual_camera_fps
            self.target_frame_time = 1.0 / self.target_fps

        print(f"正在打开摄像头 ID: {self.camera_id}，目标FPS: {self.target_fps}")

        if not self.cap.isOpened():
            print(f"错误：无法打开摄像头 ID: {self.camera_id}")
            saveLogs(f"错误：无法打开摄像头 ID: {self.camera_id}")
            thread_exit = True
            return

        # 清空缓冲区
        for _ in range(5):
            self.cap.grab()

        # 重置计时器
        self.last_frame_time = time.time()
        self.fps_timer = time.time()
        self.frame_count = 0

        while not self._stop_event.is_set() and not thread_exit:
            # 计算当前帧应该开始的时间
            current_time = time.time()
            elapsed = current_time - self.last_frame_time

            # 如果还没到下一帧的时间，等待
            if elapsed < self.target_frame_time:
                time.sleep(self.target_frame_time - elapsed)

            # 获取帧时间戳
            frame_start_time = time.time()

            # 读取帧
            ret, frame = self.cap.read()

            if ret:
                # 丢弃旧帧，保持缓冲区最新
                for _ in range(int(self.cap.get(cv.CAP_PROP_BUFFERSIZE))):
                    self.cap.grab()

                self.frame = deepcopy(frame)
                del frame

                # 更新帧率计算
                self.frame_count += 1
                current_time = time.time()
                self.last_frame_time = frame_start_time

                # 每秒计算一次实际FPS
                if current_time - self.fps_timer >= 1.0:
                    self.actual_fps = self.frame_count / (current_time - self.fps_timer)
                    self.frame_count = 0
                    self.fps_timer = current_time

                    # 动态调整等待时间以匹配目标FPS
                    if self.actual_fps > self.target_fps * 1.1:  # 如果实际FPS比目标高10%
                        self.target_frame_time *= 1.01  # 稍微增加帧间隔
                    elif self.actual_fps < self.target_fps * 0.9:  # 如果实际FPS比目标低10%
                        self.target_frame_time *= 0.99  # 稍微减少帧间隔

                    # 限制调整范围
                    self.target_frame_time = max(0.016, min(0.1, self.target_frame_time))

                    # 输出FPS信息（可选，调试用）
                    print(f"摄像头 {self.camera_id}: 目标FPS={self.target_fps:.1f}, 实际FPS={self.actual_fps:.1f}")
            else:
                # 读取失败，重连逻辑
                timeout = 1
                while not self._stop_event.is_set() and not thread_exit:
                    print(f"{str(datetime.datetime.now())[:19]} 读取摄像头{self.camera_id}失败，重新打开摄像头...")
                    self.cap.release()

                    # 使用带超时的等待，以便更频繁地检查停止标志
                    try:
                        if self._stop_event.wait(timeout):
                            break
                    except Exception:
                        break

                    self.cap = cv.VideoCapture(self.camera_id)
                    if self.cap.isOpened():
                        # 重新设置参数
                        self.cap.set(cv.CAP_PROP_FRAME_WIDTH, self.img_width)
                        self.cap.set(cv.CAP_PROP_FRAME_HEIGHT, self.img_height)
                        self.cap.set(cv.CAP_PROP_BUFFERSIZE, 1)
                        self.cap.set(cv.CAP_PROP_FPS, self.target_fps)

                        # 清空缓冲区
                        for _ in range(5):
                            self.cap.grab()

                        # 重置计时器
                        self.last_frame_time = time.time()
                        self.fps_timer = time.time()
                        self.frame_count = 0

                        print(f"摄像头{self.camera_id}重新打开成功")
                        break
                    else:
                        if timeout < 5:
                            timeout += 1

        # 清理资源
        if self.cap and self.cap.isOpened():
            self.cap.release()

# 视频写入线程类
class VideoWriterThread(threading.Thread):
    def __init__(self):
        super().__init__()
        self.queue = queue.Queue(maxsize=100)  # 设置队列大小，防止内存占用过大
        self.running = True
        self.current_writer = None
        self.fps = 30.0
        self.img_width = 1920
        self.img_height = 1080
        self.daemon = True  # 设置为守护线程，主程序退出时自动结束

    def set_video_params(self, fps, img_width, img_height):
        """设置视频参数"""
        self.fps = fps
        self.img_width = img_width
        self.img_height = img_height

    def start_new_video(self, filename):
        """开始写入新的视频文件"""
        fourcc = cv.VideoWriter_fourcc(*'mp4v')
        writer = cv.VideoWriter(filename, fourcc, self.fps,
                                (self.img_width, self.img_height))

        # 如果有正在写入的视频，先关闭
        if self.current_writer is not None:
            self.current_writer.release()

        self.current_writer = writer
        print(f"视频写入线程: 开始写入文件 {filename}")

    def write_frame(self, frame):
        """将帧放入队列等待写入"""
        if self.running and frame is not None:
            try:
                self.queue.put(frame, timeout=0.1, block=False)
            except queue.Full:
                # 队列已满，丢弃最老的帧，放入新帧
                try:
                    self.queue.get_nowait()  # 丢弃最老的帧
                    self.queue.put_nowait(frame)  # 放入新帧
                except queue.Empty:
                    pass

    def stop_current_video(self):
        """停止当前视频写入"""
        if self.current_writer is not None:
            self.current_writer.release()
            self.current_writer = None
            print("视频写入线程: 停止当前视频写入")

    def stop(self):
        """停止线程"""
        self.running = False
        self.queue.put(None)  # 发送停止信号

    def run(self):
        """线程主循环"""
        print("视频写入线程: 启动")
        frame_count = 0

        while self.running:
            try:
                frame = self.queue.get(timeout=1.0)

                # 检查停止信号
                if frame is None:
                    break

                # 写入帧
                if self.current_writer is not None:
                    self.current_writer.write(frame)
                    frame_count += 1

                    # 每100帧打印一次状态
                    if frame_count % 100 == 0:
                        print(f"视频写入线程: 已写入 {frame_count} 帧，队列大小: {self.queue.qsize()}")

            except queue.Empty:
                # 队列为空，继续等待
                continue
            except Exception as e:
                print(f"视频写入线程错误: {e}")

        # 清理资源
        if self.current_writer is not None:
            self.current_writer.release()
            self.current_writer = None

        print("视频写入线程: 停止")

    def finish_current_video(self):
        """结束当前视频：等待队列清空，然后释放writer"""
        if self.current_writer is None:
            return
        # 发送结束标记，通知 run() 中完成剩余帧写入后退出当前段
        # 这里采用一个简单办法：加入一个特定的 sentinel，当 run 收到后释放 writer
        # 但更简单的是：直接在这里等队列变空，再释放
        while not self.queue.empty():
            time.sleep(0.05)  # 等待队列中的帧被写完
        # 再额外等一小段时间，确保文件系统刷新
        time.sleep(0.3)
        if self.current_writer is not None:
            self.current_writer.release()
            self.current_writer = None
            print("视频写入线程: 当前视频已安全关闭")


# 主程序函数
def main(camera_id, img_width, img_height, fps_rate):
    """主程序函数

    参数:
        camera_id: 摄像头ID (默认: 0)
        img_width: 视频宽度 (默认: 1920)
        img_height: 视频高度 (默认: 1080)
        fps_rate: 视频帧率 (默认: 30.0)
    """
    print(f"摄像头ID: {camera_id}")
    print(f"视频分辨率: {img_width}x{img_height}")
    print(f"视频帧率: {fps_rate}")

    if create_directories('./runs/detect/mp4'):
        print("创建目录成功/runs/detect/mp4！")

    if create_directories('./runs/detect/audio'):
        print("创建目录成功/runs/detect/audio！")

    global thread_exit, wf, system_exit
    global global_stream, global_paudio, global_outmp4
    global global_threads_dict, global_all_threads

    threadsDict = {}
    all_threads_list = []  # 用于存储所有线程对象以便清理
    returncode = 0

    # 打开共享内存（只读）
    shmem = SharedMemoryManager.open_shared_memory_readonly()

    # 使用静态方法加载人脸数据库
    db_array, db_ids = DetectionThread.load_database(DB_PATH)

    try:
        # 获取当前进程的PID
        pid = os.getpid()

        # 创建并启动人脸检测线程
        detector = DetectionThread(db_array, db_ids)
        detector.start()
        threadsDict["thread人脸检测"] = detector
        all_threads_list.append(detector)

        # 启动系统内存检测线程
        threadSystemInfo = myThreadSyetemInfo(pid)
        threadSystemInfo.start()
        threadsDict["threadSystemInfo系统资源"] = threadSystemInfo
        all_threads_list.append(threadSystemInfo)

        # 启动音视频处理多线程
        threadMP4_Audio = myThreadMP4andAudio()
        threadMP4_Audio.start()
        threadsDict["threadMP4_Audio合并音视频"] = threadMP4_Audio
        all_threads_list.append(threadMP4_Audio)

        # 启动摄像头多线程
        thread = myThreadCamera(camera_id, img_height, img_width, fps_rate)
        thread.start()
        threadsDict["thread摄像头"] = thread
        all_threads_list.append(thread)

        # model_net = YoloX(modelPath='object_detection_yolox_2022nov.onnx',
        #                   confThreshold=0.75,
        #                   nmsThreshold=0.6,
        #                   objThreshold=0.6,
        #                   backendId=cv.dnn.DNN_BACKEND_CUDA,
        #                   targetId=cv.dnn.DNN_TARGET_CUDA)

        model_net =  YOLO('yolo26s.pt')
        # 启动神经网络推理的多线程
        threadNet = myNetInference(model_net)
        frame = thread.get_frame()
        threadNet.set_image(frame)
        threadNet.start()
        threadsDict["threadNet神经网络"] = threadNet
        all_threads_list.append(threadNet)

        # 启动视频写入线程
        video_writer_thread = VideoWriterThread()
        video_writer_thread.set_video_params(fps_rate, img_width, img_height)
        video_writer_thread.start()
        threadsDict["video_writer_thread视频写入"] = video_writer_thread
        all_threads_list.append(video_writer_thread)

        # 更新全局变量
        global_threads_dict = threadsDict
        global_all_threads = all_threads_list

        # 开启计数器
        tm = cv.TickMeter()
        tm.reset()

        allow_writeMP4 = False
        TOTOL_DELAY = 120.0    # 延迟120s停止录制视频
        curr_timelength = 0.0
        framesBuffers = []
        havePersonsFlagsBuffers = []
        personBoxsBuffers = []
        BufferLength = 300  # 设置视频帧缓存区长度 ，300/FPS = 10s 相当于10s的视频
        havePersonsBufferLength = 6   # 设置检测人体的次数，数字越大检测时间越长，数字小，检测速度快

        # 设置窗口
        # temp_window_name = f'camera_id:{camera_id}  - {str(datetime.datetime.now())[:19]}'
        # cv.namedWindow(temp_window_name, cv.WINDOW_NORMAL)
        # cv.resizeWindow(temp_window_name, 640, 480)
        # # 设置窗口 - 使用Windows API实现中文标题
        temp_window_name = "TempWindow"  # 临时英文标题
        cv.namedWindow(temp_window_name, cv.WINDOW_NORMAL)
        cv.resizeWindow(temp_window_name, 640, 480)

        # 修改窗口标题为中文
        try:
            # 等待窗口完全创建
            time.sleep(0.1)
            hwnd = win32gui.FindWindow(None, temp_window_name)
            if hwnd:
                chinese_title = f"摄像头 {camera_id} 监控 - {datetime.datetime.now().strftime('%Y-%m-%d %H:%M:%S')}"
                win32gui.SetWindowText(hwnd, chinese_title)
                print(f"窗口标题已修改为: {chinese_title}")
            else:
                print("警告：未找到窗口句柄，无法修改标题")
        except Exception as e:
            print(f"修改窗口标题失败: {e}")
        #音视频文件名
        mp_filename = ''
        mp4_audio_filename = ''
        wave_filename = ''

        # 开启音频流及麦克风
        stream, paudio = startWareStream()
        global_stream = stream
        global_paudio = paudio

        # 计算总FPS
        fps = FPS().start()

        # 初始化变量
        havePersonsCount = -1
        havePersonFlag = False
        personBoxs = []
        detectThreadCount = 0
        haveThreadError = False
        haveDrawCircle = True
        haveUnknown = True  # 判断是否为未知面孔

        frame_count = 0
        # 系统循环过程
        while not thread_exit:
            # 从摄像头获取一帧
            frame = thread.get_frame()
            if frame.any() == 0:
                time.sleep(0.01)
                continue
            frame_count +=1
            # 检测线程是否正常运行
            detectThreadCount += 1
            if detectThreadCount > 1000:
                detectThreadCount = 0
                haveThreadError, errorThread = detectThreadIsActive(threadsDict)

            # 获取神经网络多线程推理的结果
            curr_havePersonsCount = threadNet.get_count()

            if havePersonsCount != curr_havePersonsCount:
                result = threadNet.get_result()
                #letterbox_scale = threadNet.get_letterbox_scale()
                havePersonsCount = curr_havePersonsCount

                havePersonsFlagsBuffers.append(havePersonFlag)
                personBoxsBuffers.append(personBoxs)
                #print('保存发现人脸的标志信息。。。')

            # 设置新的视频帧，用于神经网络多线程开启新的推理
            threadNet.set_image(frame)

            # 根据推理的结果，在视频帧上画框及打点
            frame, havePersonFlag, personBoxs = vis(
                #result['original_frame'],
                frame,
                result['detections'],
                camera_id,
                haveDrawCircle,
                haveError=haveThreadError)

                #preds, frame, letterbox_scale, camera_id, haveDrawCircle,
                #                                    haveError=haveThreadError)

            if detectThreadCount % 20 == 0:
                haveDrawCircle = not haveDrawCircle

            # 保存视频帧到缓冲区
            framesBuffers.append(frame)

            # 保证缓冲区的大小
            if len(havePersonsFlagsBuffers) > havePersonsBufferLength:
                #print(f'删除缓冲区第一条数据，buffer length={len(havePersonsFlagsBuffers)} havePerson ={havePersonFlag}')
                del havePersonsFlagsBuffers[0]
                del personBoxsBuffers[0]

            if len(framesBuffers) > BufferLength:
                del framesBuffers[0]

            #cv.imshow(window_name, frame)
            cv.imshow(temp_window_name, frame)
            # 判断是否有人
            lst = personBoxsBuffers
            cleaned_list = list(filter(lambda x: lst.count(x) == 1, lst))
            havePerson = True if sum(havePersonsFlagsBuffers) > 2 and len(cleaned_list) > 1 else False
            #print(f"havePerson={havePerson}  sum(havePersonFlagsBuffers)={sum(havePersonsFlagsBuffers)}   len(cleaned_list)= {len(cleaned_list)} ")

            # 检测到有人，当前计时器清零，运行保存视频标记设置为True
            if havePerson:
                # 提交当前帧给检测线程
                detector.submit_frame(frame, frame_count)

                # 获取最新识别结果
                faces_info, result_frame_id = detector.get_latest_result()


                # 绘制人脸信息（使用独立函数）
                detected_names = draw_faces(frame, faces_info)
                if "whm" in detected_names:
                    print("✅ 检测到 whm！")
                    haveUnknown = False
                    # 执行自定义操作，例如记录日志、触发事件等
                allow_writeMP4 = True
                tm.reset()
                tm.start()

            # 开始新的视频文件句柄
            if allow_writeMP4 and not video_writer_thread.current_writer:
                nowtime = str(datetime.datetime.now())[:19].replace(':', "_")
                mp_filename = f'runs/detect/mp4/{nowtime}-cam{camera_id}.mp4'
                wave_filename = f'runs/detect/audio/{nowtime}-cam{camera_id}.wav'
                mp4_audio_filename = f'runs/detect/{nowtime}_audio-cam{camera_id}.mp4'

                haveUnknown = True
                # 使用视频写入线程开始新视频
                video_writer_thread.start_new_video(mp_filename)
                global_outmp4 = video_writer_thread.current_writer
                wf = streamToFile(wave_filename, paudio)

                # 将缓冲区中的帧写入视频
                for buffer_frame in framesBuffers:
                    video_writer_thread.write_frame(buffer_frame)

            # 保存视频帧到写入线程
            if video_writer_thread.current_writer is not None:
                if curr_timelength < TOTOL_DELAY:
                    video_writer_thread.write_frame(frame)
                else:
                    # 停止当前视频写入
                    curr_timelength = 0.0
                    #video_writer_thread.stop_current_video()
                    video_writer_thread.finish_current_video()
                    allow_writeMP4 = False

                    wf = stopWriteFile(wf)

                    # 合并音视频文件
                    if threadMP4_Audio.is_alive():
                        threadMP4_Audio.setFilename(mp_filename, wave_filename, mp4_audio_filename,haveUnknown)
                    else:
                        threadMP4_Audio.restart()
                        threadMP4_Audio.setFilename(mp_filename, wave_filename, mp4_audio_filename,haveUnknown)

                    haveUnknown = True

            if allow_writeMP4:
                tm.stop()
                curr_timelength = tm.getTimeSec()
                print(f'cam:{camera_id} curr_timelength={curr_timelength}  curr_FPS = {tm.getFPS()}  haveUnknown = {haveUnknown}')
                tm.start()

            frame = None

            # 系统退出检查
            system_exit_flag = False
            if system_exit and not havePerson:
                system_exit_flag = True
                saveLogs("当前程序内存资源，超过设置门槛，且当前没有检测到人，强制退出程序!")

            # 通过全局共享内存文件读取系统发出的退出标记
            current_global_flag = SharedMemoryManager.read_flag(shmem)

            # 等待键盘输入，但不超过需要等待的时间
            keyboard = cv.waitKey(30) & 0xFF
            if keyboard == ord(
                    'q') or keyboard == 27 or system_exit_flag or current_global_flag == SharedMemoryManager.FLAG_TRUE:
                if keyboard == ord('q') or keyboard == 27:
                    returncode = 100
                print("接收到退出指令，正在退出程序...")
                break
            # 更新最后帧时间
            fps.update()

        fps.stop()
        tm.stop()
        # 如果当前存在没有处理的音视频资源，处理完毕后退出
        if global_outmp4 != None:
            global_outmp4.release()
            # megreMP4andAudio(mp_filename,mp4_audio_filename)
            threadMP4_Audio.setFilename(mp_filename, wave_filename, mp4_audio_filename)
            # 设置延时防止线程没有正常运行 ，快速退出
            while True:
                print( "threadMP4_Audio.getstatus()", threadMP4_Audio.getstatus() )
                if threadMP4_Audio.getstatus()!= "RUNNING":
                    break
                time.sleep(2)
            # threadMP4_Audio.run()
            threadMP4_Audio.exit()
        else:
            threadMP4_Audio.exit()

    except KeyboardInterrupt:
        print("\n检测到Ctrl+C，正在优雅退出...")
        saveLogs("检测到Ctrl+C，正在优雅退出程序")
        returncode = 130  # Ctrl+C的标准退出码
    except SystemExit as e:
        print(f"系统退出: {e}")
        returncode = getattr(e, 'code', 0)
    except Exception as e:
        print(f"程序运行时发生异常: {e}")
        saveLogs(f"程序运行时发生异常: {str(e)}")
        returncode = 1
    finally:
        # 停止视频写入线程
        if 'video_writer_thread' in locals():
            video_writer_thread.stop()
            video_writer_thread.join(timeout=2.0)

        # 清理资源
        cleanup_resources()

        print(f"[INFO] approx. FPS: {fps.fps() if 'fps' in locals() else 'N/A'}")
        print("程序退出完成")

    return returncode

# 主线程
if __name__ == "__main__":
    # 注册退出处理器
    register_exit_handlers()

    # 解析命令行参数
    args = parse_arguments()

    print("=" * 50)
    print("多线程人体检测摄像头程序")
    print(f"摄像头ID: {args.camera_id}")
    print(f"视频分辨率: {args.width}x{args.height}")
    print(f"视频帧率: {args.fps}")
    print("=" * 50)
    print("退出方式:")
    print("1. 按'q'键或ESC键")
    print("2. 按Ctrl+C")
    print("3. 发送终止信号 (p.terminate()或kill命令)")
    print("=" * 50)

    # 保存启动参数到日志
    saveLogs(f"启动参数: camera_id={args.camera_id}, width={args.width}, height={args.height}, fps={args.fps}")

    # 运行主程序
    try:
        r = main(camera_id=args.camera_id,
                 img_width=args.width,
                 img_height=args.height,
                 fps_rate=args.fps)
        exit(r)
    except SystemExit as e:
        # 系统退出已经被处理，直接传递退出码
        print(e)
        exit(e.code)
    except Exception as e:
        print(f"程序启动失败: {e}")
        saveLogs(f"程序启动失败: {str(e)}")
        exit(1)