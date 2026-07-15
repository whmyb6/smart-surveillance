##------------------------------------------------------------------------------------------------------------------
'''
程序说明：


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
     2026-07-14 多线程运行的人体检测摄像头程序。
                支持音视频录制、FFmpeg流复制合并、断点续传、原文件自动归档到子目录。
                退出时等待合并线程完成所有任务
                退出时等待合并线程完成所有任务；移动文件增加重试和延迟
                                            作者：whm
                                            日期：2024-10-08
                                            更新：2026-07-15
'''
# -*- coding: utf-8 -*-
"""
多线程人体检测摄像头程序（支持人脸识别、音视频录制、FFmpeg合并）
最终修正版 2026-07-15：
  - 修复退出时合并线程死循环问题，确保任务被处理。
  - 用户按 ESC/q 时立即停止录制并入队，然后等待合并完成。
  - 音频回调始终返回 paContinue，保持流活跃。
  - 停止录制时 flush 音频缓存。
  - 移动文件重试20次，间隔1秒。
  - 合并输出文件名根据是否检测到 whm 添加 _whm 后缀。
"""

import sys; sys.coinit_flags = 0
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
import argparse
import signal
import atexit
import gc
from ultralytics import YOLO
from global_shared_config import SharedMemoryManager
from collections import deque
import GPUtil
import subprocess
import shutil
import face_recognition

# ===================== 核心参数 =====================
THRESHOLD         = 0.5
SCALE_FACTOR      = 1
DB_PATH = os.path.join(os.getcwd(), "face_db")

thread_exit = False
system_exit = False

# 音频参数
WAV_BUFFER_TIME_DEALY = 4
WAV_FORMAT = pyaudio.paInt16
WAV_CHANNELS = 1
WAV_RATE = 48000
wavframes = []
wf = None
audio_record_flag = True

# 日志
logfilename = f"runs/detect/person_{str(datetime.datetime.now())[:19].replace(':', '_')}.log"
av_logfilename = None

camera_id = 0
global_stream = None
global_paudio = None
global_outmp4 = None
global_threads_dict = {}
global_all_threads = []

# ===== 归档目录 =====
BASE_MOVED_DIR = "runs/detect/merged"
MOVED_MP4_DIR = os.path.join(BASE_MOVED_DIR, "mp4")
MOVED_WAV_DIR = os.path.join(BASE_MOVED_DIR, "wav")

# ===================== 日志函数 =====================
def saveLogs(logs):
    global logfilename
    nowtime = str(datetime.datetime.now())[:19]
    try:
        with open(logfilename, 'a') as f:
            f.write(nowtime + " " + logs + "\r")
    except Exception as e:
        print(f"保存日志失败: {e}")

def saveAVLogs(logs):
    global av_logfilename
    if av_logfilename is None:
        return
    nowtime = str(datetime.datetime.now())[:19]
    try:
        with open(av_logfilename, 'a', encoding='utf-8') as f:
            f.write(nowtime + " " + logs + "\n")
    except Exception as e:
        print(f"保存音视频日志失败: {e}")

# ===================== 辅助函数 =====================
def draw_faces(frame, faces_info):
    detected_names = []
    for face in faces_info:
        x, y, w, h = face["rect"]
        color = face["color"]
        name = face["name"]
        score = face["score"]
        cv.rectangle(frame, (x, y), (x + w, y + h), color, 2)
        label = f"{name} {score:.2f}"
        cv.putText(frame, label, (x, y - 10), cv.FONT_HERSHEY_SIMPLEX, 0.6, color, 2)
        if name != "Unknown":
            detected_names.append(name)
    return detected_names

def create_directories(path):
    try:
        os.makedirs(path, exist_ok=True)
        return os.path.isdir(path)
    except Exception:
        return False

def ensure_dir(path):
    if not os.path.exists(path):
        os.makedirs(path)

# ===== 移动原文件到归档目录（重试20次，间隔1秒） =====
def move_original_files(mp4_path, wav_path):
    """合并完成后，将原始视频移动到 merged/mp4/，音频移动到 merged/wav/（重试20次，间隔1秒）"""
    try:
        ensure_dir(MOVED_MP4_DIR)
        ensure_dir(MOVED_WAV_DIR)
        dst_mp4 = os.path.join(MOVED_MP4_DIR, os.path.basename(mp4_path))
        dst_wav = os.path.join(MOVED_WAV_DIR, os.path.basename(wav_path))

        def move_with_retry(src, dst, max_retries=20, delay=1.0):
            for attempt in range(max_retries):
                try:
                    if os.path.exists(dst):
                        os.remove(dst)
                    shutil.move(src, dst)
                    return True
                except (OSError, PermissionError) as e:
                    if attempt == max_retries - 1:
                        raise
                    print(f"[移动] 文件 {os.path.basename(src)} 被占用，{delay}秒后重试... ({attempt+1}/{max_retries})")
                    time.sleep(delay)
            return False

        move_with_retry(mp4_path, dst_mp4)
        move_with_retry(wav_path, dst_wav)

        saveAVLogs(f"原文件已移动: 视频 {mp4_path} -> {dst_mp4}, 音频 {wav_path} -> {dst_wav}")
        print(f"[归档] 原文件已移动: 视频 -> {dst_mp4}, 音频 -> {dst_wav}")
        return True
    except Exception as e:
        saveAVLogs(f"移动原文件失败: {e}")
        print(f"[错误] 移动原文件失败: {e}")
        return False

# ===== 根据是否包含已知身份生成合并输出文件名 =====
def build_output_filename(mp_filename, camera_id, have_unknown):
    basename = os.path.basename(mp_filename)
    prefix = basename.replace(f'-cam{camera_id}.mp4', '')
    if have_unknown:
        return os.path.join('runs/detect', f'{prefix}_audio-cam{camera_id}.mp4')
    else:
        return os.path.join('runs/detect', f'{prefix}_audio-cam{camera_id}_whm.mp4')

# ===== 扫描遗留未合并文件并入队 =====
def scan_and_enqueue_pending_merges(merge_thread, camera_id):
    mp4_dir = "runs/detect/mp4"
    audio_dir = "runs/detect/audio"
    output_dir = "runs/detect"
    if not os.path.exists(mp4_dir) or not os.path.exists(audio_dir):
        print("[扫描] 目录不存在，跳过扫描")
        return

    pattern = f"-cam{camera_id}.mp4"
    found_merge = 0
    found_moved = 0

    for mp4_file in os.listdir(mp4_dir):
        if not mp4_file.endswith(pattern):
            continue
        timestamp = mp4_file[:-len(pattern)]
        wav_file = f"{timestamp}-cam{camera_id}.wav"
        wav_path = os.path.join(audio_dir, wav_file)
        if not os.path.exists(wav_path):
            continue

        mp4_path = os.path.join(mp4_dir, mp4_file)
        merged_normal = os.path.join(output_dir, f"{timestamp}_audio-cam{camera_id}.mp4")
        merged_whm = os.path.join(output_dir, f"{timestamp}_audio-cam{camera_id}_whm.mp4")
        if os.path.exists(merged_normal) or os.path.exists(merged_whm):
            if os.path.exists(mp4_path):
                print(f"[扫描] 发现已合并但未移动原文件: 视频={mp4_path}, 音频={wav_path}")
                move_original_files(mp4_path, wav_path)
                found_moved += 1
            continue

        merged_path = merged_normal
        merge_thread.setFilename(mp4_path, wav_path, merged_path, have_unknown=True)
        found_merge += 1
        print(f"[扫描] 发现未合并文件: 视频={mp4_path}, 音频={wav_path}，已加入合并队列")
        saveAVLogs(f"扫描发现遗留未合并文件: 视频={mp4_path}, 音频={wav_path}")

    if found_merge > 0:
        print(f"[扫描] 共发现 {found_merge} 个未合并任务，已加入队列")
        saveAVLogs(f"共发现 {found_merge} 个遗留合并任务，已加入队列")
    else:
        print("[扫描] 未发现未合并文件")
        saveAVLogs("未发现遗留未合并文件")

    if found_moved > 0:
        print(f"[扫描] 共移动 {found_moved} 个已合并但未移动的原文件到归档目录")
        saveAVLogs(f"共移动 {found_moved} 个已合并但未移动的原文件到归档目录")

# ===================== 人脸检测线程 =====================
class DetectionThread(threading.Thread):
    def __init__(self, db_array, db_ids, threshold=THRESHOLD):
        super().__init__()
        self.db_array = db_array
        self.db_ids = db_ids
        self.threshold = threshold
        self.daemon = True
        self.frame_queue = queue.Queue(maxsize=1)
        self.result_lock = threading.Lock()
        self.latest_result = {'frame_id': -1, 'faces': []}
        self.stop_event = threading.Event()

    @staticmethod
    def load_database(db_path):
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
                    img = cv.imread(img_path)
                    img_rgb = cv.cvtColor(img, cv.COLOR_BGR2RGB)
                    face_encodings = face_recognition.face_encodings(img_rgb)
                    if len(face_encodings) > 0:
                        emb = face_encodings[0]
                        embeddings_list.append(emb)
                        identities_list.append(img_path)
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
            small_frame = cv.resize(frame, (0, 0), fx=1/SCALE_FACTOR, fy=1/SCALE_FACTOR)
            small_frame_rgb = cv.cvtColor(small_frame, cv.COLOR_BGR2RGB)
            try:
                face_locations = face_recognition.face_locations(small_frame_rgb)
                if len(face_locations) == 0:
                    with self.result_lock:
                        self.latest_result['frame_id'] = frame_id
                        self.latest_result['faces'] = []
                    continue
                face_encodings = face_recognition.face_encodings(small_frame_rgb, face_locations)
                for face_loc, face_encoding in zip(face_locations, face_encodings):
                    top, right, bottom, left = face_loc
                    top *= SCALE_FACTOR; right *= SCALE_FACTOR; bottom *= SCALE_FACTOR; left *= SCALE_FACTOR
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
                            name = "Unknown"; color = (0, 0, 255); score = 0.0
                    else:
                        name = "Unknown"; color = (0, 0, 255); score = 0.0
                    faces_info.append({
                        "rect": (left, top, right - left, bottom - top),
                        "name": name, "score": score, "color": color
                    })
            except Exception as e:
                print(f"\n检测线程处理帧 {frame_id} 时出错: {e}")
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

# ===================== 系统信息线程 =====================
class myThreadSyetemInfo(threading.Thread):
    def __init__(self, pid):
        super(myThreadSyetemInfo, self).__init__()
        self.one_info = None
        self.pid = pid
        self.count = 0
        self.jl_exit = 0
        self._stop_event = threading.Event()
        self.daemon = True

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

    def get_gpu_info(self):
        try:
            gpus = GPUtil.getGPUs()
            if not gpus:
                return "未检测到GPU"
            info_str = ""
            for i, gpu in enumerate(gpus):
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
            gpu_info = self.get_gpu_info()
            if self.count == 10:
                self.one_info = rss, vms, cpu_usage, memory_usage
            if self.one_info is None:
                currInfo = f"当前程序 常驻内存: size={rss / 1024 ** 2:.2f} MB, 虚拟内存={vms / 1024 ** 2:.2f} MB"
                print(f"{currInfo}\n系统CPU占用率：{cpu_usage}% \n系统内存占用率：{memory_usage}%")
                print(get_cpu_temperature); print(gpu_info)
            else:
                rss1, vms1, cpu_usage1, memory_usage1 = self.one_info
                currInfo = (f"当前程序 常驻内存: size={rss / 1024 ** 2:.2f} MB 增长{(rss - rss1) / 1024 ** 2:.2f} MB , "
                            f"虚拟内存={vms / 1024 ** 2:.2f} MB 增长{(vms - vms1) / 1024 ** 2:.2f} MB "
                            f"系统CPU占用率：{cpu_usage}% {get_cpu_temperature}")
                print(f"{currInfo}\n系统CPU占用率：{cpu_usage}%  增长 {cpu_usage - cpu_usage1:.2f}% \n"
                      f"系统内存占用率：{memory_usage}% 增长 {memory_usage - memory_usage1:.2f}%")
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
        self._stop_event.set()

    def run(self):
        while not self._stop_event.is_set() and not thread_exit:
            self.showSystemInfo()
            if self.count < 30:
                self.count += 1
            try:
                self._stop_event.wait(5)
            except Exception:
                break

# ===================== 音频处理函数 =====================
def startWareStream():
    CHUNK = 1024
    FORMAT = WAV_FORMAT
    CHANNELS = WAV_CHANNELS
    RATE = WAV_RATE
    timeDealy = WAV_BUFFER_TIME_DEALY
    totalbuffer = int(RATE / CHUNK * timeDealy)
    print(f'totalbuffer = {totalbuffer}')
    p = pyaudio.PyAudio()
    def callback(in_data, frame_count, time_info, status):
        global wf, audio_record_flag, thread_exit, wavframes
        try:
            local_wf = wf
            if local_wf is None:
                wavframes.append(in_data)
                if len(wavframes) > totalbuffer:
                    del wavframes[0]
            else:
                if audio_record_flag and not thread_exit:
                    try:
                        local_wf.writeframes(in_data)
                    except Exception as e:
                        print("  音频记录回调函数写入异常:", e)
                        saveAVLogs(f"音频记录回调函数写入异常:{str(e)}")
            return (in_data, pyaudio.paContinue)
        except Exception as e:
            print("  音频回调异常:", e)
            saveAVLogs(f"音频回调异常:{str(e)}")
            return (in_data, pyaudio.paContinue)
    stream = p.open(format=FORMAT, channels=CHANNELS, rate=RATE,
                    input=True, frames_per_buffer=CHUNK, stream_callback=callback)
    stream.start_stream()
    return stream, p

def streamToFile(filename, p):
    CHANNELS = WAV_CHANNELS; FORMAT = WAV_FORMAT; RATE = WAV_RATE
    try:
        wfile = wave.open(filename, 'wb')
        wfile.setnchannels(CHANNELS)
        wfile.setsampwidth(p.get_sample_size(FORMAT))
        wfile.setframerate(RATE)
        if wavframes:
            wfile.writeframes(b''.join(wavframes))
            wavframes.clear()
        saveAVLogs(f"音频录制开始: {filename} (缓存帧数: {len(wavframes)})")
        return wfile
    except Exception as e:
        saveAVLogs(f"创建音频文件失败: {filename}, 错误: {e}")
        print(f"创建音频文件失败: {e}")
        return None

def stopWriteFile(wfile, filename=None):
    global wavframes
    if wfile is not None:
        try:
            if wavframes:
                try:
                    wfile.writeframes(b''.join(wavframes))
                    wavframes.clear()
                    saveAVLogs(f"写入剩余缓存数据 ({len(wavframes)} frames)")
                except Exception as e:
                    saveAVLogs(f"写入剩余缓存失败: {e}")
                    print(f"写入剩余缓存失败: {e}")
            wfile.close()
            if filename:
                saveAVLogs(f"音频录制结束: {filename}")
            else:
                saveAVLogs("音频录制结束: (文件句柄已关闭)")
        except Exception as e:
            saveAVLogs(f"关闭音频文件失败: {e}")
            print(f"关闭音频文件失败: {e}")
        finally:
            gc.collect()
    return None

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

# ===================== 合并函数 =====================
def mergeMP4andAudio(mp4_filename, wav_filename, mp4_audio_filename):
    saveAVLogs(f"FFmpeg 合并开始: {mp4_filename} + {wav_filename} -> {mp4_audio_filename}")
    print(f"[合并] 开始合并: {os.path.basename(mp4_filename)} + {os.path.basename(wav_filename)}")
    try:
        cmd = [
            'ffmpeg', '-y',
            '-i', mp4_filename,
            '-i', wav_filename,
            '-c:v', 'copy',
            '-c:a', 'aac',
            '-shortest',
            '-movflags', '+faststart',
            mp4_audio_filename
        ]
        proc = subprocess.run(cmd, capture_output=True, text=True, timeout=300)
        if proc.returncode != 0:
            error_msg = f"FFmpeg 合并失败 (返回码 {proc.returncode}): {proc.stderr.strip()}"
            saveAVLogs(error_msg)
            print(f"[错误] 音视频合并失败: {os.path.basename(mp4_audio_filename)}\n{error_msg}")
            return False
        saveAVLogs(f"FFmpeg 合并成功: {mp4_audio_filename}")
        print(f"[合并] 合并成功: {os.path.basename(mp4_audio_filename)}")
        return True
    except subprocess.TimeoutExpired:
        error_msg = f"FFmpeg 合并超时 (300s): {mp4_audio_filename}"
        saveAVLogs(error_msg)
        print(f"[错误] {error_msg}")
        return False
    except Exception as e:
        error_msg = f"FFmpeg 合并异常: {e}"
        saveAVLogs(error_msg)
        print(f"[错误] {error_msg}")
        return False

# ===================== 合并线程（修正版） =====================
class myThreadMP4andAudio(threading.Thread):
    def __init__(self):
        super(myThreadMP4andAudio, self).__init__()
        self.workstatus = True
        self.filenameList = []
        self.status = "STOPPED"
        self._stop_event = threading.Event()
        self.daemon = False

    def setFilename(self, mp4_filename, wav_filename, mp4_audio_filename, have_unknown):
        self.filenameList.append([mp4_filename, wav_filename, mp4_audio_filename, have_unknown])
        saveAVLogs(f"合并任务入队: 视频={mp4_filename}, 音频={wav_filename}, 输出={mp4_audio_filename}, 已知身份={not have_unknown}")
        saveAVLogs(f"当前合并任务队列长度: {len(self.filenameList)}")

    def exit(self):
        """停止接收新任务，但继续处理已有任务"""
        self.workstatus = False

    def stop(self):
        """紧急停止线程（放弃未处理任务）"""
        self._stop_event.set()

    def getstatus(self):
        return self.status

    def run(self):
        global system_exit
        self.status = "RUNNING"
        try:
            while not self._stop_event.is_set() and (self.workstatus or len(self.filenameList) > 0):
                if len(self.filenameList) > 0:
                    mp4_filename, wav_filename, mp4_audio_filename, have_unknown = self.filenameList[0]
                    saveAVLogs(f"开始合并任务: 视频={mp4_filename}, 音频={wav_filename}, 输出={mp4_audio_filename}")
                    success = mergeMP4andAudio(mp4_filename, wav_filename, mp4_audio_filename)
                    if success:
                        saveAVLogs(f"合并完成: {mp4_audio_filename}")
                        time.sleep(0.5)
                        move_original_files(mp4_filename, wav_filename)
                    else:
                        saveAVLogs(f"合并失败: {mp4_audio_filename}")
                        print(f"[错误] 合并任务失败，已跳过: {os.path.basename(mp4_audio_filename)}")
                    del self.filenameList[0]
                    saveAVLogs(f"合并任务完成，剩余队列长度: {len(self.filenameList)}")
                    self.status = 'TERMINATED'
                else:
                    # 队列为空但 workstatus 仍为 True（等待新任务），定期检查
                    try:
                        self._stop_event.wait(1)
                    except Exception:
                        break
        except Exception as e:
            self.status = 'EXCEPTION'
            print(f'myThreadMP4andAudio 进程出错：{e}')
            saveAVLogs(f'合并音频与视频线程出错：{e}')
            system_exit = True
        finally:
            self.status = 'TERMINATED'

    def restart(self):
        if self.status == 'TERMINATED':
            self.start()

# ===================== 可视化函数 =====================
def vis(frame, detections, camera_id, drawCircle, fps=None, haveError=False):
    vis_frame = frame
    if fps is not None:
        cv.putText(vis_frame, f"FPS: {fps:.1f}", (10, 30), cv.FONT_HERSHEY_SIMPLEX, 1, (0, 255, 0), 2)
    timestamp = time.strftime("%Y-%m-%d %X", time.localtime())
    timestamp = f"{timestamp} Camera:{camera_id}"
    center_coordinates = (390, 20); radius = 5
    color = (0, 255, 0); colortext = (0, 255, 255)
    if haveError:
        color = (0, 0, 255); colortext = (0, 0, 255)
    cv.putText(vis_frame, timestamp, (400, 25), cv.FONT_HERSHEY_SIMPLEX, 0.6, colortext, 1)
    if drawCircle:
        cv.circle(vis_frame, center_coordinates, radius, color, -1)
    have_person = False; person_boxes = []
    for det in detections:
        x1, y1, x2, y2 = det['bbox'].astype(int)
        conf = det['confidence']; cls_name = det['class_name']
        if cls_name == 'person':
            have_person = True; person_boxes.append([x1, y1, x2, y2])
        color = (0, 255, 0) if cls_name == 'person' else (255, 0, 0)
        cv.rectangle(vis_frame, (x1, y1), (x2, y2), color, 2)
        label = f"{cls_name} {conf:.1%}"
        (label_w, label_h), _ = cv.getTextSize(label, cv.FONT_HERSHEY_SIMPLEX, 0.5, 1)
        cv.rectangle(vis_frame, (x1, y1 - label_h - 5), (x1 + label_w, y1), color, -1)
        cv.putText(vis_frame, label, (x1, y1 - 5), cv.FONT_HERSHEY_SIMPLEX, 0.5, (255, 255, 255), 1)
    return vis_frame, have_person, person_boxes

# ===================== 线程健康检查 =====================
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
            haveERROR = True; system_exit = True; errorDict.append(key)
    print("")
    return haveERROR, errorDict

# ===================== 资源清理 =====================
def cleanup_resources():
    global thread_exit, system_exit, wf, global_stream, global_paudio, global_outmp4
    global global_threads_dict, global_all_threads
    print("正在清理所有资源...")
    thread_exit = True; system_exit = True
    print("正在停止所有线程...")
    video_writer_thread = None
    for thread_name, thread_obj in global_threads_dict.items():
        if "video_writer_thread" in thread_name or hasattr(thread_obj, 'write_frame'):
            video_writer_thread = thread_obj; break
    if video_writer_thread is not None and hasattr(video_writer_thread, 'stop'):
        print("正在停止视频写入线程...")
        try:
            video_writer_thread.stop()
            video_writer_thread.join(timeout=2.0)
            if video_writer_thread.is_alive():
                print("警告: 视频写入线程未能在超时时间内结束")
        except Exception as e:
            print(f"停止视频写入线程失败: {e}")
    for thread in global_all_threads:
        if thread.is_alive():
            print("   活动线程:", thread)
            try:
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
    print("正在等待所有线程结束...")
    for thread in global_all_threads:
        if thread.is_alive():
            try:
                thread.join(timeout=1.0)
                if thread.is_alive():
                    print(f"警告: 线程 {thread.name if hasattr(thread, 'name') else type(thread).__name__} 未能在超时时间内结束")
            except Exception as e:
                print(f"等待线程结束失败: {e}")
    if wf is not None:
        try:
            wf = stopWriteFile(wf)
            print("音频文件已关闭")
        except Exception as e:
            print(f"关闭音频文件失败: {e}")
    if global_stream is not None and global_paudio is not None:
        try:
            stopWareStream(global_stream, global_paudio)
            global_stream = None; global_paudio = None
            print("音频流已关闭")
        except Exception as e:
            print(f"关闭音频流失败: {e}")
    if global_outmp4 is not None:
        try:
            if hasattr(global_outmp4, 'release'):
                global_outmp4.release()
            global_outmp4 = None
            print("视频写入器已释放")
        except Exception as e:
            print(f"关闭视频写入器失败: {e}")
    if video_writer_thread is not None and hasattr(video_writer_thread, 'queue'):
        try:
            while not video_writer_thread.queue.empty():
                try:
                    video_writer_thread.queue.get_nowait()
                except:
                    break
            print("视频写入队列已清空")
        except Exception as e:
            print(f"清空视频写入队列失败: {e}")
    try:
        cv.destroyAllWindows()
        for i in range(5):
            cv.waitKey(1)
        print("所有OpenCV窗口已关闭")
    except Exception as e:
        print(f"关闭OpenCV窗口失败: {e}")
    global_threads_dict.clear(); global_all_threads.clear()
    print("资源清理完成")

# ===================== 信号处理 =====================
def signal_handler(sig, frame):
    global thread_exit, system_exit
    signal_name = "未知信号"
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
    thread_exit = True; system_exit = True
    # 仅设置标志，不强制清理，由主循环处理

def register_exit_handlers():
    signal.signal(signal.SIGINT, signal_handler)
    signal.signal(signal.SIGTERM, signal_handler)
    try:
        signal.signal(signal.SIGABRT, signal_handler)
    except AttributeError:
        pass
    try:
        if hasattr(signal, 'SIGBREAK'):
            signal.signal(signal.SIGBREAK, signal_handler)
    except AttributeError:
        pass
    atexit.register(cleanup_resources)

def parse_arguments():
    parser = argparse.ArgumentParser(description='多线程人体检测摄像头程序')
    parser.add_argument('--camera-id', type=int, default=0, help='摄像头ID（默认值：0）')
    parser.add_argument('--width', type=int, default=1920, help='视频宽度（默认值：1920）')
    parser.add_argument('--height', type=int, default=1080, help='视频高度（默认值：1080）')
    parser.add_argument('--fps', type=float, default=30.0, help='视频帧率（默认值：30.0）')
    return parser.parse_args()

# ===================== 神经网络推理线程 =====================
class myNetInference(threading.Thread):
    def __init__(self, model, max_buffer=2):
        super(myNetInference, self).__init__()
        self.model = model
        self.count = 0
        self._stop_event = threading.Event()
        self.frame_buffer = deque(maxlen=max_buffer)
        self.result_buffer = deque(maxlen=max_buffer)
        self.lock = threading.Lock()
        self.running = True
        self.daemon = True
        self.startCalu = False

    def get_result(self):
        with self.lock:
            return self.result_buffer[-1] if self.result_buffer else None

    def get_count(self):
        return self.count

    def set_image(self, image):
        self.startCalu = True
        with self.lock:
            if len(self.frame_buffer) < self.frame_buffer.maxlen:
                self.frame_buffer.append(image)

    def stop(self):
        self.running = False
        self.startCalu = False
        self._stop_event.set()
        if self.is_alive():
            self.join(timeout=2.0)
        with self.lock:
            self.frame_buffer.clear(); self.result_buffer.clear()
        if hasattr(self,'model'):
            del self.model
        print("myNetInference 线程停止运行！")

    def run(self):
        global thread_exit
        while not self._stop_event.is_set() and not thread_exit:
            if self.startCalu:
                self.startCalu = False
                frame = self.frame_buffer.popleft()
                self.count += 1
                if self.count > 100:
                    self.count = 0
                results = self.model(frame, conf=0.65, verbose=False, device='cuda')[0]
                detections = []
                if results.boxes is not None:
                    boxes = results.boxes.xyxy.cpu().numpy()
                    confs = results.boxes.conf.cpu().numpy()
                    cls_ids = results.boxes.cls.cpu().numpy().astype(int)
                    for box, conf, cls_id in zip(boxes, confs, cls_ids):
                        detections.append({
                            'bbox': box,
                            'confidence': conf,
                            'class_id': cls_id,
                            'class_name': results.names[cls_id]
                        })
                with self.lock:
                    self.result_buffer.append({
                        'detections': detections,
                        'original_frame': frame,
                        'timestamp': time.time()
                    })
            else:
                try:
                    time.sleep(0.1)
                except Exception:
                    break

# ===================== 摄像头线程 =====================
class myThreadCamera(threading.Thread):
    def __init__(self, camera_id, img_height, img_width, fps_rate):
        super(myThreadCamera, self).__init__()
        self.camera_id = camera_id
        self.img_height = img_height
        self.img_width = img_width
        self.frame = np.zeros((img_height, img_width, 3), dtype=np.uint8)
        self._stop_event = threading.Event()
        self.cap = None
        self.daemon = True
        self.target_fps = fps_rate
        self.target_frame_time = 1.0 / self.target_fps
        self.last_frame_time = time.time()
        self.frame_count = 0
        self.actual_fps = 0
        self.fps_timer = time.time()

    def get_frame(self):
        return self.frame

    def get_actual_fps(self):
        return self.actual_fps

    def stop(self):
        self._stop_event.set()
        if self.cap and self.cap.isOpened():
            self.cap.release()

    def run(self):
        global thread_exit
        self.cap = cv.VideoCapture(self.camera_id, cv.CAP_DSHOW)
        self.cap.set(cv.CAP_PROP_FRAME_WIDTH, self.img_width)
        self.cap.set(cv.CAP_PROP_FRAME_HEIGHT, self.img_height)
        self.cap.set(cv.CAP_PROP_BUFFERSIZE, 1)
        self.cap.set(cv.CAP_PROP_FPS, self.target_fps)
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
        for _ in range(5):
            self.cap.grab()
        self.last_frame_time = time.time()
        self.fps_timer = time.time()
        self.frame_count = 0
        while not self._stop_event.is_set() and not thread_exit:
            current_time = time.time()
            elapsed = current_time - self.last_frame_time
            if elapsed < self.target_frame_time:
                time.sleep(self.target_frame_time - elapsed)
            frame_start_time = time.time()
            ret, frame = self.cap.read()
            if ret:
                for _ in range(int(self.cap.get(cv.CAP_PROP_BUFFERSIZE))):
                    self.cap.grab()
                self.frame = deepcopy(frame); del frame
                self.frame_count += 1
                current_time = time.time()
                self.last_frame_time = frame_start_time
                if current_time - self.fps_timer >= 1.0:
                    self.actual_fps = self.frame_count / (current_time - self.fps_timer)
                    self.frame_count = 0
                    self.fps_timer = current_time
                    if self.actual_fps > self.target_fps * 1.1:
                        self.target_frame_time *= 1.01
                    elif self.actual_fps < self.target_fps * 0.9:
                        self.target_frame_time *= 0.99
                    self.target_frame_time = max(0.016, min(0.1, self.target_frame_time))
                    print(f"摄像头 {self.camera_id}: 目标FPS={self.target_fps:.1f}, 实际FPS={self.actual_fps:.1f}")
            else:
                timeout = 1
                while not self._stop_event.is_set() and not thread_exit:
                    print(f"{str(datetime.datetime.now())[:19]} 读取摄像头{self.camera_id}失败，重新打开摄像头...")
                    self.cap.release()
                    try:
                        if self._stop_event.wait(timeout):
                            break
                    except Exception:
                        break
                    self.cap = cv.VideoCapture(self.camera_id)
                    if self.cap.isOpened():
                        self.cap.set(cv.CAP_PROP_FRAME_WIDTH, self.img_width)
                        self.cap.set(cv.CAP_PROP_FRAME_HEIGHT, self.img_height)
                        self.cap.set(cv.CAP_PROP_BUFFERSIZE, 1)
                        self.cap.set(cv.CAP_PROP_FPS, self.target_fps)
                        for _ in range(5):
                            self.cap.grab()
                        self.last_frame_time = time.time()
                        self.fps_timer = time.time()
                        self.frame_count = 0
                        print(f"摄像头{self.camera_id}重新打开成功")
                        break
                    else:
                        if timeout < 5:
                            timeout += 1
        if self.cap and self.cap.isOpened():
            self.cap.release()

# ===================== 视频写入线程 =====================
class VideoWriterThread(threading.Thread):
    def __init__(self):
        super().__init__()
        self.queue = queue.Queue(maxsize=100)
        self.running = True
        self.current_writer = None
        self.current_filename = None
        self.fps = 30.0
        self.img_width = 1920
        self.img_height = 1080
        self.daemon = True

    def set_video_params(self, fps, img_width, img_height):
        self.fps = fps
        self.img_width = img_width
        self.img_height = img_height

    def start_new_video(self, filename):
        fourcc = cv.VideoWriter_fourcc(*'mp4v')
        writer = cv.VideoWriter(filename, fourcc, self.fps, (self.img_width, self.img_height))
        if self.current_writer is not None:
            self.current_writer.release()
        self.current_writer = writer
        self.current_filename = filename
        saveAVLogs(f"视频录制开始: {filename} (分辨率 {self.img_width}x{self.img_height}, FPS {self.fps})")
        print(f"视频写入线程: 开始写入文件 {filename}")

    def write_frame(self, frame):
        if self.running and frame is not None:
            try:
                self.queue.put(frame, timeout=0.1, block=False)
            except queue.Full:
                try:
                    self.queue.get_nowait()
                    self.queue.put_nowait(frame)
                except queue.Empty:
                    pass

    def stop_current_video(self):
        if self.current_writer is not None:
            self.current_writer.release()
            self.current_writer = None
            self.current_filename = None
            print("视频写入线程: 停止当前视频写入")

    def stop(self):
        self.running = False
        self.queue.put(None)

    def run(self):
        print("视频写入线程: 启动")
        frame_count = 0
        while self.running:
            try:
                frame = self.queue.get(timeout=1.0)
                if frame is None:
                    break
                if self.current_writer is not None:
                    self.current_writer.write(frame)
                    frame_count += 1
                    if frame_count % 100 == 0:
                        print(f"视频写入线程: 已写入 {frame_count} 帧，队列大小: {self.queue.qsize()}")
            except queue.Empty:
                continue
            except Exception as e:
                print(f"视频写入线程错误: {e}")
        if self.current_writer is not None:
            self.current_writer.release()
            self.current_writer = None
            self.current_filename = None
        print("视频写入线程: 停止")

    def finish_current_video(self):
        if self.current_writer is None:
            return
        while not self.queue.empty():
            time.sleep(0.05)
        time.sleep(0.3)
        if self.current_writer is not None:
            filename = self.current_filename
            self.current_writer.release()
            self.current_writer = None
            self.current_filename = None
            saveAVLogs(f"视频录制结束: {filename}")
            print("视频写入线程: 当前视频已安全关闭")

# ===================== 主程序 =====================
def main(camera_id, img_width, img_height, fps_rate):
    print(f"摄像头ID: {camera_id}")
    print(f"视频分辨率: {img_width}x{img_height}")
    print(f"视频帧率: {fps_rate}")

    create_directories('./runs/detect/mp4')
    create_directories('./runs/detect/audio')
    create_directories(MOVED_MP4_DIR)
    create_directories(MOVED_WAV_DIR)

    global thread_exit, wf, system_exit, audio_record_flag
    global global_stream, global_paudio, global_outmp4
    global global_threads_dict, global_all_threads
    global av_logfilename

    av_logfilename = f"runs/detect/av_{str(datetime.datetime.now())[:19].replace(':', '_')}.log"
    saveAVLogs("========== 音视频日志启动 ==========")
    saveAVLogs(f"摄像头ID: {camera_id}, 分辨率: {img_width}x{img_height}, FPS: {fps_rate}")

    threadsDict = {}
    all_threads_list = []
    returncode = 0

    shmem = SharedMemoryManager.open_shared_memory_readonly()
    db_array, db_ids = DetectionThread.load_database(DB_PATH)

    try:
        pid = os.getpid()

        detector = DetectionThread(db_array, db_ids)
        detector.start()
        threadsDict["thread人脸检测"] = detector
        all_threads_list.append(detector)

        threadSystemInfo = myThreadSyetemInfo(pid)
        threadSystemInfo.start()
        threadsDict["threadSystemInfo系统资源"] = threadSystemInfo
        all_threads_list.append(threadSystemInfo)

        threadMP4_Audio = myThreadMP4andAudio()
        threadMP4_Audio.start()
        threadsDict["threadMP4_Audio合并音视频"] = threadMP4_Audio
        all_threads_list.append(threadMP4_Audio)

        scan_and_enqueue_pending_merges(threadMP4_Audio, camera_id)

        thread = myThreadCamera(camera_id, img_height, img_width, fps_rate)
        thread.start()
        threadsDict["thread摄像头"] = thread
        all_threads_list.append(thread)

        model_net = YOLO('yolo26s.pt')
        threadNet = myNetInference(model_net)
        frame = thread.get_frame()
        threadNet.set_image(frame)
        threadNet.start()
        threadsDict["threadNet神经网络"] = threadNet
        all_threads_list.append(threadNet)

        video_writer_thread = VideoWriterThread()
        video_writer_thread.set_video_params(fps_rate, img_width, img_height)
        video_writer_thread.start()
        threadsDict["video_writer_thread视频写入"] = video_writer_thread
        all_threads_list.append(video_writer_thread)

        global_threads_dict = threadsDict
        global_all_threads = all_threads_list

        tm = cv.TickMeter()
        tm.reset()

        allow_writeMP4 = False
        TOTOL_DELAY = 120.0
        curr_timelength = 0.0
        framesBuffers = []
        havePersonsFlagsBuffers = []
        personBoxsBuffers = []
        BufferLength = 300
        havePersonsBufferLength = 6

        temp_window_name = "TempWindow"
        cv.namedWindow(temp_window_name, cv.WINDOW_NORMAL)
        cv.resizeWindow(temp_window_name, 640, 480)
        try:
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

        mp_filename = ''
        mp4_audio_filename = ''
        wave_filename = ''

        stream, paudio = startWareStream()
        global_stream = stream
        global_paudio = paudio

        fps = FPS().start()

        havePersonsCount = -1
        havePersonFlag = False
        personBoxs = []
        detectThreadCount = 0
        haveThreadError = False
        haveDrawCircle = True
        haveUnknown = True
        frame_count = 0

        while not thread_exit:
            frame = thread.get_frame()
            if frame.any() == 0:
                time.sleep(0.01)
                continue
            frame_count += 1

            detectThreadCount += 1
            if detectThreadCount > 1000:
                detectThreadCount = 0
                haveThreadError, errorThread = detectThreadIsActive(threadsDict)

            curr_havePersonsCount = threadNet.get_count()
            if havePersonsCount != curr_havePersonsCount:
                result = threadNet.get_result()
                havePersonsCount = curr_havePersonsCount
                havePersonsFlagsBuffers.append(havePersonFlag)
                personBoxsBuffers.append(personBoxs)

            threadNet.set_image(frame)

            frame, havePersonFlag, personBoxs = vis(
                frame,
                result['detections'],
                camera_id,
                haveDrawCircle,
                haveError=haveThreadError)

            if detectThreadCount % 20 == 0:
                haveDrawCircle = not haveDrawCircle

            framesBuffers.append(frame)

            if len(havePersonsFlagsBuffers) > havePersonsBufferLength:
                del havePersonsFlagsBuffers[0]
                del personBoxsBuffers[0]

            if len(framesBuffers) > BufferLength:
                del framesBuffers[0]

            cv.imshow(temp_window_name, frame)

            lst = personBoxsBuffers
            cleaned_list = list(filter(lambda x: lst.count(x) == 1, lst))
            havePerson = True if sum(havePersonsFlagsBuffers) > 2 and len(cleaned_list) > 1 else False

            if havePerson:
                detector.submit_frame(frame, frame_count)
                faces_info, result_frame_id = detector.get_latest_result()
                detected_names = draw_faces(frame, faces_info)
                if "whm" in detected_names:
                    print("✅ 检测到 whm！")
                    haveUnknown = False
                allow_writeMP4 = True
                tm.reset()
                tm.start()

            if allow_writeMP4 and not video_writer_thread.current_writer:
                nowtime = str(datetime.datetime.now())[:19].replace(':', "_")
                mp_filename = f'runs/detect/mp4/{nowtime}-cam{camera_id}.mp4'
                wave_filename = f'runs/detect/audio/{nowtime}-cam{camera_id}.wav'
                mp4_audio_filename = f'runs/detect/{nowtime}_audio-cam{camera_id}.mp4'
                haveUnknown = True

                audio_record_flag = True
                saveAVLogs(f"触发录制: 视频 {mp_filename}, 音频 {wave_filename}")
                video_writer_thread.start_new_video(mp_filename)
                global_outmp4 = video_writer_thread.current_writer
                wf = streamToFile(wave_filename, paudio)

                for buffer_frame in framesBuffers:
                    video_writer_thread.write_frame(buffer_frame)

            if video_writer_thread.current_writer is not None:
                if curr_timelength < TOTOL_DELAY:
                    video_writer_thread.write_frame(frame)
                else:
                    saveAVLogs(f"录制超时 ({TOTOL_DELAY}s)，停止录制: 视频 {mp_filename}, 音频 {wave_filename}")
                    curr_timelength = 0.0
                    video_writer_thread.finish_current_video()
                    allow_writeMP4 = False

                    audio_record_flag = False
                    time.sleep(0.1)
                    wf = stopWriteFile(wf, wave_filename)
                    time.sleep(1.0)

                    mp4_audio_filename = build_output_filename(mp_filename, camera_id, haveUnknown)

                    if threadMP4_Audio.is_alive():
                        threadMP4_Audio.setFilename(mp_filename, wave_filename, mp4_audio_filename, haveUnknown)
                    else:
                        threadMP4_Audio.restart()
                        threadMP4_Audio.setFilename(mp_filename, wave_filename, mp4_audio_filename, haveUnknown)

                    haveUnknown = True

            if allow_writeMP4:
                tm.stop()
                curr_timelength = tm.getTimeSec()
                print(f'cam:{camera_id} curr_timelength={curr_timelength}  curr_FPS = {tm.getFPS()}  haveUnknown = {haveUnknown}')
                tm.start()

            frame = None

            system_exit_flag = False
            if system_exit and not havePerson:
                system_exit_flag = True
                saveLogs("当前程序内存资源，超过设置门槛，且当前没有检测到人，强制退出程序!")

            current_global_flag = SharedMemoryManager.read_flag(shmem)
            if current_global_flag == SharedMemoryManager.FLAG_TRUE:
                print("检测到共享内存退出标志，正在退出...")
                saveAVLogs("检测到共享内存退出标志，子进程退出")
                returncode = 0
                break

            keyboard = cv.waitKey(30) & 0xFF
            if keyboard == ord('q') or keyboard == 27 or system_exit_flag:
                if keyboard == ord('q') or keyboard == 27:
                    returncode = 100
                print("接收到退出指令，正在停止当前录制并等待合并完成...")
                # 强制停止当前录制并入队
                if video_writer_thread.current_writer is not None:
                    saveAVLogs("用户强制退出，停止当前录制")
                    if wf is not None:
                        audio_record_flag = False
                        time.sleep(0.1)
                        wf = stopWriteFile(wf, wave_filename)
                        time.sleep(1.0)
                    video_writer_thread.finish_current_video()
                    allow_writeMP4 = False
                    if mp_filename and wave_filename:
                        mp4_audio_filename = build_output_filename(mp_filename, camera_id, haveUnknown)
                        threadMP4_Audio.setFilename(mp_filename, wave_filename, mp4_audio_filename, haveUnknown)
                        saveAVLogs(f"退出前加入合并队列: {mp_filename} + {wave_filename} -> {mp4_audio_filename}")
                    haveUnknown = True
                thread_exit = True
                break

            fps.update()

        # ========== 退出循环后处理 ==========
        # 1. 如果还有录制未停止，强制停止并入队
        if video_writer_thread.current_writer is not None:
            print("退出前仍有录制未停止，强制停止...")
            if wf is not None:
                audio_record_flag = False
                time.sleep(0.1)
                wf = stopWriteFile(wf, wave_filename)
                time.sleep(1.0)
            video_writer_thread.finish_current_video()
            if mp_filename and wave_filename:
                mp4_audio_filename = build_output_filename(mp_filename, camera_id, haveUnknown)
                threadMP4_Audio.setFilename(mp_filename, wave_filename, mp4_audio_filename, haveUnknown)
                saveAVLogs(f"退出前最后加入合并队列: {mp_filename} + {wave_filename} -> {mp4_audio_filename}")
            haveUnknown = True

        # 2. 关闭可能未关闭的音频文件
        if wf is not None:
            audio_record_flag = False
            time.sleep(0.1)
            wf = stopWriteFile(wf, wave_filename if wave_filename else None)
            time.sleep(1.0)
            saveAVLogs("退出时已关闭音频文件")

        fps.stop()
        tm.stop()

        # 3. 等待合并线程完成所有任务（修正后的逻辑）
        if 'threadMP4_Audio' in locals() and threadMP4_Audio.is_alive():
            print("等待合并线程完成所有任务...")
            # 不再接收新任务
            threadMP4_Audio.exit()
            # 等待队列清空
            while len(threadMP4_Audio.filenameList) > 0:
                print(f"合并队列剩余任务: {len(threadMP4_Audio.filenameList)}")
                time.sleep(0.5)
            # 告诉线程可以结束（此时队列已空）
            threadMP4_Audio.stop()
            threadMP4_Audio.join(timeout=5.0)
            if threadMP4_Audio.is_alive():
                print("警告：合并线程未能在5秒内结束，强制退出")
            else:
                print("合并线程已安全完成")

        # 4. 清理其他资源
        if 'video_writer_thread' in locals():
            video_writer_thread.stop()
            video_writer_thread.join(timeout=2.0)

        cleanup_resources()
        print(f"[INFO] approx. FPS: {fps.fps() if 'fps' in locals() else 'N/A'}")
        print("程序退出完成")

    except KeyboardInterrupt:
        print("\n检测到Ctrl+C，正在优雅退出...")
        saveLogs("检测到Ctrl+C，正在优雅退出程序")
        returncode = 130
    except SystemExit as e:
        print(f"系统退出: {e}")
        returncode = getattr(e, 'code', 0)
    except Exception as e:
        print(f"程序运行时发生异常: {e}")
        saveLogs(f"程序运行时发生异常: {str(e)}")
        returncode = 1
    finally:
        # 再次确保合并线程完成（防止异常退出）
        if 'threadMP4_Audio' in locals() and threadMP4_Audio.is_alive():
            print("Finally: 等待合并线程完成...")
            threadMP4_Audio.exit()
            while len(threadMP4_Audio.filenameList) > 0:
                time.sleep(0.5)
            threadMP4_Audio.stop()
            threadMP4_Audio.join(timeout=5.0)
        print("程序最终退出")

    return returncode

# ===================== 主入口 =====================
if __name__ == "__main__":
    register_exit_handlers()
    args = parse_arguments()

    print("=" * 50)
    print("多线程人体检测摄像头程序")
    print(f"摄像头ID: {args.camera_id}")
    print(f"视频分辨率: {args.width}x{args.height}")
    print(f"视频帧率: {args.fps}")
    print("=" * 50)
    print("退出方式:")
    print("1. 按'q'键或ESC键（等待合并完成后退出）")
    print("2. 按Ctrl+C")
    print("3. 发送终止信号")
    print("=" * 50)

    saveLogs(f"启动参数: camera_id={args.camera_id}, width={args.width}, height={args.height}, fps={args.fps}")

    try:
        r = main(camera_id=args.camera_id,
                 img_width=args.width,
                 img_height=args.height,
                 fps_rate=args.fps)
        exit(r)
    except SystemExit as e:
        print(e)
        exit(e.code)
    except Exception as e:
        print(f"程序启动失败: {e}")
        saveLogs(f"程序启动失败: {str(e)}")
        exit(1)