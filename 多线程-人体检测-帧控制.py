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

更新日志：
     2025-12-25 自动添加日志目录
     2026-01-30 统一音频参数设置
     2026-01-22 增加视频分辨率定义
     2026-01-26 增加视频帧率控制
     2026-01-27 增加摄像头ID参数输入
     2026-01-27 添加信号处理支持正常退出，包括p.terminate()


                                            作者：whm
                                            日期：2024-10-08
                                            更新：2026-01-27
'''
##-------------------------------------------------------------------------------------------------------------------

import numpy as np
import threading
from copy import deepcopy
from imutils.video import FPS
from moviepy.editor import *
import gc
import cv2 as cv
import time
import datetime
import pyaudio
import wave
from yolox import YoloX
import psutil
import os
import wmi
import argparse  # 添加argparse模块用于命令行参数解析
import signal  # 添加signal模块用于信号处理
import sys  # 添加sys模块用于退出
import atexit  # 添加atexit模块用于程序退出时的清理

from global_shared_config import SharedMemoryManager

# 线程退出标记
thread_exit = False
system_exit = False

# 视频参数设置
IMAGE_WIDTH = 1920
IAMGE_HEIGHT = 1080
FRAME_RATE = 30.0

# 音频参数
WAV_FORMAT = pyaudio.paInt16
WAV_CHANNELS = 2
WAV_RATE = 44100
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
    parser.add_argument('--camera-id', type=int, default=1,
                        help='摄像头ID（默认值：1）')
    parser.add_argument('--width', type=int, default=IMAGE_WIDTH,
                        help='视频宽度（默认值：1920）')
    parser.add_argument('--height', type=int, default=IAMGE_HEIGHT,
                        help='视频高度（默认值：1080）')
    parser.add_argument('--fps', type=float, default=FRAME_RATE,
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


# 定义合并视频与音频的多线程类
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

    def showSystemInfo(self):
        global system_exit
        try:
            rss, vms = self.get_currprocess_use()
            cpu_usage = self.get_cpu_usage()
            memory_usage = self.get_memory_usage()
            get_cpu_temperature = self.get_cpu_temperature()

            if self.count == 10:
                self.one_info = rss, vms, cpu_usage, memory_usage

            if self.one_info == None:
                currInfo = f"当前程序 常驻内存: size={rss / 1024 ** 2:.2f} MB, 虚拟内存={vms / 1024 ** 2:.2f} MB"
                print(f"{currInfo}\n系统CPU占用率：{cpu_usage}% \n系统内存占用率：{memory_usage}%")
                print(get_cpu_temperature)
            else:
                rss1, vms1, cpu_usage1, memory_usage1 = self.one_info
                currInfo = f"当前程序 常驻内存: size={rss / 1024 ** 2:.2f} MB 增长{(rss - rss1) / 1024 ** 2:.2f} MB , 虚拟内存={vms / 1024 ** 2:.2f} MB 增长{(vms - vms1) / 1024 ** 2:.2f} MB 系统CPU占用率：{cpu_usage}% {get_cpu_temperature}"
                print(
                    f"{currInfo}\n系统CPU占用率：{cpu_usage}%  增长 {cpu_usage - cpu_usage1:.2f}% \n系统内存占用率：{memory_usage}% 增长 {memory_usage - memory_usage1:.2f}%")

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

    timeDealy = 5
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


# 把视频与音频文件进行合并的功能
def mergeMP4andAudio(mp4_filename, wav_filename, mp4_audio_filename):
    try:
        audioclip = AudioFileClip(wav_filename)
        videoclip = VideoFileClip(mp4_filename)
        print(videoclip)

        chang_rate = audioclip.duration / videoclip.duration
        new_audio = audioclip.fl_time(lambda t: chang_rate * t, apply_to=['mask', 'audio'])
        new_audio = new_audio.set_duration(videoclip.duration)
        print(videoclip.duration, audioclip.duration, new_audio.duration)

        final_clip = videoclip.set_audio(new_audio)
        video = CompositeVideoClip([final_clip])
        video.write_videofile(mp4_audio_filename, codec='mpeg4', bitrate='5000k')
        final_clip.close()
        audioclip.close()
        videoclip.close()
        new_audio.close()
        video.close()
        del final_clip
        del audioclip
        del videoclip
        del new_audio
        del video
    except Exception as e:
        print(f"合并音频视频文件时出错: {e}")
        saveLogs(f"合并音频视频文件时出错: {str(e)}")


# 定义合并视频与音频的多线程类
class myThreadMP4andAudio(threading.Thread):
    def __init__(self):
        super(myThreadMP4andAudio, self).__init__()
        self.workstatus = True
        self.filenameList = []
        self.status = "STOPPED"
        self._stop_event = threading.Event()
        self.daemon = True  # 设置为守护线程

    def setFilename(self, mp4_filename, wav_filename, mp4_audio_filename):
        self.filenameList.append([mp4_filename, wav_filename, mp4_audio_filename])

    def exit(self):
        self.workstatus = False
        self._stop_event.set()

    def stop(self):
        """停止线程"""
        self._stop_event.set()

    def run(self):
        global system_exit
        self.status = "RUNNING"
        try:
            while not self._stop_event.is_set() and (self.workstatus or len(self.filenameList) > 0):
                if len(self.filenameList) > 0:
                    mp4_filename, wav_filename, mp4_audio_filename = self.filenameList[0]
                    mergeMP4andAudio(mp4_filename, wav_filename, mp4_audio_filename)
                    del self.filenameList[0]
                    print(f'合并文件完成 {mp4_audio_filename}!')
                    saveLogs(f'合并文件完成 {mp4_audio_filename}!')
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


# 定义神经网络的多线程类
class myNetInference(threading.Thread):
    def __init__(self, model):
        super(myNetInference, self).__init__()
        self.model = model
        self.image = None
        self.result = []
        self.letterbox_scale = []
        self.startCalu = False
        self.count = 0
        self._stop_event = threading.Event()
        self.daemon = True  # 设置为守护线程

    def get_result(self):
        return self.result

    def get_letterbox_scale(self):
        return self.letterbox_scale

    def get_count(self):
        return self.count

    def set_image(self, image):
        self.image = image
        self.startCalu = True

    def stop(self):
        """停止线程"""
        self._stop_event.set()

    def run(self):
        global thread_exit
        while not self._stop_event.is_set() and not thread_exit:
            if self.startCalu:
                self.startCalu = False
                print('myNetInference is run......')
                input_blob = cv.cvtColor(self.image, cv.COLOR_BGR2RGB)
                input_blob, letterbox_scale = letterbox(input_blob)
                self.result = deepcopy(self.model.infer(input_blob))
                self.letterbox_scale = deepcopy(letterbox_scale)
                del input_blob
                del letterbox_scale
                self.count += 1
                if self.count > 100:
                    self.count = 0
            else:
                # 短暂休眠以减少CPU占用
                try:
                    time.sleep(0.01)
                except Exception:
                    break


# 摄像头的多线程
class myThreadCamera(threading.Thread):
    def __init__(self, camera_id, img_height, img_width):
        super(myThreadCamera, self).__init__()
        self.camera_id = camera_id
        self.img_height = img_height
        self.img_width = img_width
        self.frame = np.zeros((img_height, img_width, 3), dtype=np.uint8)
        self._stop_event = threading.Event()
        self.cap = None
        self.daemon = True  # 设置为守护线程

    def get_frame(self):
        return self.frame

    def stop(self):
        """停止线程"""
        self._stop_event.set()
        if self.cap and self.cap.isOpened():
            self.cap.release()

    def run(self):
        global thread_exit
        self.cap = cv.VideoCapture(self.camera_id)

        # 设置摄像头参数
        self.cap.set(cv.CAP_PROP_FRAME_WIDTH, self.img_width)
        self.cap.set(cv.CAP_PROP_FRAME_HEIGHT, self.img_height)
        self.cap.set(cv.CAP_PROP_BUFFERSIZE, 1)
        self.cap.set(cv.CAP_PROP_FPS, 30)

        print(f"正在打开摄像头 ID: {self.camera_id}")
        if not self.cap.isOpened():
            print(f"错误：无法打开摄像头 ID: {self.camera_id}")
            saveLogs(f"错误：无法打开摄像头 ID: {self.camera_id}")
            thread_exit = True
            return

        while not self._stop_event.is_set() and not thread_exit:
            ret, frame = self.cap.read()
            if ret:
                self.frame = deepcopy(frame)
                del frame
                time.sleep(0.01)
            else:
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
                        print(f"摄像头{self.camera_id}重新打开成功")
                        break
                    else:
                        if timeout < 5:
                            timeout += 1
        if self.cap and self.cap.isOpened():
            self.cap.release()


backend_target_pairs = [
    [cv.dnn.DNN_BACKEND_OPENCV, cv.dnn.DNN_TARGET_CPU],
    [cv.dnn.DNN_BACKEND_CUDA, cv.dnn.DNN_TARGET_CUDA],
    [cv.dnn.DNN_BACKEND_CUDA, cv.dnn.DNN_TARGET_CUDA_FP16],
    [cv.dnn.DNN_BACKEND_TIMVX, cv.dnn.DNN_TARGET_NPU],
    [cv.dnn.DNN_BACKEND_CANN, cv.dnn.DNN_TARGET_NPU]
]

classes = ('person', 'bicycle', 'car', 'motorcycle', 'airplane', 'bus',
           'train', 'truck', 'boat', 'traffic light', 'fire hydrant',
           'stop sign', 'parking meter', 'bench', 'bird', 'cat', 'dog',
           'horse', 'sheep', 'cow', 'elephant', 'bear', 'zebra', 'giraffe',
           'backpack', 'umbrella', 'handbag', 'tie', 'suitcase', 'frisbee',
           'skis', 'snowboard', 'sports ball', 'kite', 'baseball bat',
           'baseball glove', 'skateboard', 'surfboard', 'tennis racket',
           'bottle', 'wine glass', 'cup', 'fork', 'knife', 'spoon', 'bowl',
           'banana', 'apple', 'sandwich', 'orange', 'broccoli', 'carrot',
           'hot dog', 'pizza', 'donut', 'cake', 'chair', 'couch',
           'potted plant', 'bed', 'dining table', 'toilet', 'tv', 'laptop',
           'mouse', 'remote', 'keyboard', 'cell phone', 'microwave',
           'oven', 'toaster', 'sink', 'refrigerator', 'book', 'clock',
           'vase', 'scissors', 'teddy bear', 'hair drier', 'toothbrush')


def letterbox(srcimg, target_size=(640, 640)):
    padded_img = np.ones((target_size[0], target_size[1], 3)).astype(np.float32) * 114.0
    ratio = min(target_size[0] / srcimg.shape[0], target_size[1] / srcimg.shape[1])
    resized_img = cv.resize(
        srcimg, (int(srcimg.shape[1] * ratio), int(srcimg.shape[0] * ratio)), interpolation=cv.INTER_LINEAR
    ).astype(np.float32)
    padded_img[: int(srcimg.shape[0] * ratio), : int(srcimg.shape[1] * ratio)] = resized_img
    return padded_img, ratio


def unletterbox(bbox, letterbox_scale):
    return bbox / letterbox_scale


def vis(dets, srcimg, letterbox_scale, camera_id, drawCircle, fps=None, haveError=False):
    res_img = srcimg
    if fps is not None:
        fps_label = "FPS: %.2f" % fps
        cv.putText(res_img, fps_label, (10, 25), cv.FONT_HERSHEY_SIMPLEX, 1, (0, 0, 255), 2)

    timestr = time.strftime("%Y-%m-%d %X", time.localtime()) + " camera:" + str(camera_id)
    center_coordinates = (390, 20)
    radius = 5
    color = (0, 255, 0)
    colortext = (0, 255, 255)
    if haveError:
        color = (0, 0, 255)
        colortext = (0, 0, 255)

    thickness = -1

    cv.putText(res_img, timestr, (400, 25), cv.FONT_HERSHEY_SIMPLEX, 0.6, colortext, 1)
    if drawCircle:
        cv.circle(res_img, center_coordinates, radius, color, thickness)

    havePerson = False
    personBoxs = []

    for det in dets:
        box = unletterbox(det[:4], letterbox_scale).astype(np.int32)
        score = det[-2]
        cls_id = int(det[-1])
        if cls_id == 0:
            havePerson = True
            personBoxs.append(box.tolist())
        x0, y0, x1, y1 = box

        text = '{}:{:.1f}%'.format(classes[cls_id], score * 100)
        font = cv.FONT_HERSHEY_SIMPLEX
        txt_size = cv.getTextSize(text, font, 0.4, 1)[0]
        cv.rectangle(res_img, (x0, y0), (x1, y1), (0, 255, 0), 2)
        cv.rectangle(res_img, (x0, y0 + 1), (x0 + txt_size[0] + 1, y0 + int(1.5 * txt_size[1])), (255, 255, 255), -1)
        cv.putText(res_img, text, (x0, y0 + txt_size[1]), font, 0.4, (0, 0, 0), thickness=1)

    return res_img, havePerson, personBoxs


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

    # 关闭音频文件
    if wf is not None:
        wf = stopWriteFile(wf)

    # 关闭音频流
    if global_stream is not None and global_paudio is not None:
        stopWareStream(global_stream, global_paudio)

    # 关闭视频写入器
    if global_outmp4 is not None:
        try:
            global_outmp4.release()
        except Exception as e:
            print(f"关闭视频写入器失败: {e}")

    # 停止所有线程
    for thread in global_all_threads:
        if hasattr(thread, 'stop'):
            try:
                thread.stop()
            except Exception as e:
                print(f"停止线程失败: {e}")

    # 等待线程结束（短暂等待）
    for thread in global_all_threads:
        if thread.is_alive():
            try:
                thread.join(timeout=1.0)
            except Exception as e:
                print(f"等待线程结束失败: {e}")

    # 关闭所有OpenCV窗口
    try:
        cv.destroyAllWindows()
        for i in range(5):
            cv.waitKey(1)
    except Exception as e:
        print(f"关闭OpenCV窗口失败: {e}")

    print("资源清理完成")


# 主程序函数
def main(camera_id=0, img_width=IMAGE_WIDTH, img_height=IAMGE_HEIGHT, fps_rate=FRAME_RATE):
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

    try:
        # 获取当前进程的PID
        pid = os.getpid()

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
        thread = myThreadCamera(camera_id, img_height, img_width)
        thread.start()
        threadsDict["thread摄像头"] = thread
        all_threads_list.append(thread)

        model_net = YoloX(modelPath='object_detection_yolox_2022nov.onnx',
                          confThreshold=0.75,
                          nmsThreshold=0.6,
                          objThreshold=0.6,
                          backendId=cv.dnn.DNN_BACKEND_CUDA,
                          targetId=cv.dnn.DNN_TARGET_CUDA)

        # 启动神经网络推理的多线程
        threadNet = myNetInference(model_net)
        frame = thread.get_frame()
        threadNet.set_image(frame)
        threadNet.start()
        threadsDict["threadNet神经网络"] = threadNet
        all_threads_list.append(threadNet)

        # 更新全局变量
        global_threads_dict = threadsDict
        global_all_threads = all_threads_list

        # 开启计数器
        tm = cv.TickMeter()
        tm.reset()

        # 设置视频文件格式
        fource = cv.VideoWriter_fourcc(*'mp4v')
        outmp4 = None

        allow_writeMP4 = False
        TOTOL_DELAY = 120.0
        curr_timelength = 0.0
        framesBuffers = []
        havePersonsFlagsBuffers = []
        personBoxsBuffers = []
        BufferLength = 300
        havePersonsBufferLength = 10

        # 设置窗口
        window_name = f'camera_id:{camera_id}  - {str(datetime.datetime.now())[:19]}'
        cv.namedWindow(window_name, cv.WINDOW_NORMAL)
        cv.resizeWindow(window_name, 640, 480)

        # 音视频文件名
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
        preds = []
        letterbox_scale = []
        havePersonsCount = -1
        havePersonFlag = False
        personBoxs = []
        detectThreadCount = 0
        haveThreadError = False
        haveDrawCircle = True

        # 系统循环过程
        while not thread_exit:
            frame = thread.get_frame()
            if frame.any() == 0:
                continue

            # 检测线程是否正常运行
            detectThreadCount += 1
            if detectThreadCount > 1000:
                detectThreadCount = 0
                haveThreadError, errorThread = detectThreadIsActive(threadsDict)

            # 获取神经网络多线程推理的结果
            curr_havePersonsCount = threadNet.get_count()

            if havePersonsCount != curr_havePersonsCount:
                try:
                    del preds
                    del letterbox_scale
                except:
                    pass
                preds = threadNet.get_result()
                letterbox_scale = threadNet.get_letterbox_scale()
                havePersonsCount = curr_havePersonsCount

                havePersonsFlagsBuffers.append(havePersonFlag)
                personBoxsBuffers.append(personBoxs)
                print('保存发现人脸的标志信息。。。')

            # 设置新的视频帧，用于神经网络多线程开启新的推理
            threadNet.set_image(frame)

            # 根据推理的结果，在视频帧上画框及打点
            frame, havePersonFlag, personBoxs = vis(preds, frame, letterbox_scale, camera_id, haveDrawCircle,
                                                    haveError=haveThreadError)

            if detectThreadCount % 20 == 0:
                haveDrawCircle = not haveDrawCircle

            # 保存视频帧到缓冲区
            framesBuffers.append(frame)

            # 保证缓冲区的大小
            if len(havePersonsFlagsBuffers) > havePersonsBufferLength:
                print(f'删除缓冲区第一条数据，buffer length={len(havePersonsFlagsBuffers)} havePerson ={havePersonFlag}')
                del havePersonsFlagsBuffers[0]
                del personBoxsBuffers[0]

            if len(framesBuffers) > BufferLength:
                del framesBuffers[0]

            cv.imshow(window_name, frame)

            # 判断是否有人
            lst = personBoxsBuffers
            cleaned_list = list(filter(lambda x: lst.count(x) == 1, lst))
            havePerson = True if sum(havePersonsFlagsBuffers) > 3 and len(cleaned_list) > 3 else False

            # 检测到有人，当前计时器清零，运行保存视频标记设置为True
            if havePerson:
                allow_writeMP4 = True
                tm.reset()
                tm.start()

            # 开始新的视频文件句柄
            if outmp4 == None and allow_writeMP4:
                nowtime = str(datetime.datetime.now())[:19].replace(':', "_")
                mp_filename = f'runs/detect/mp4/{nowtime}-cam{camera_id}.mp4'
                wave_filename = f'runs/detect/audio/{nowtime}-cam{camera_id}.wav'
                mp4_audio_filename = f'runs/detect/{nowtime}_audio-cam{camera_id}.mp4'

                outmp4 = cv.VideoWriter(mp_filename, fource, fps_rate, (img_width, img_height))
                global_outmp4 = outmp4
                wf = streamToFile(wave_filename, paudio)

                for buffer_frame in framesBuffers:
                    outmp4.write(buffer_frame)

            # 保存视频
            if outmp4 != None:
                if curr_timelength < TOTOL_DELAY:
                    outmp4.write(frame)
                else:
                    curr_timelength = 0.0
                    outmp4.release()
                    global_outmp4 = None
                    outmp4 = None
                    allow_writeMP4 = False

                    wf = stopWriteFile(wf)

                    # 合并音视频文件
                    if threadMP4_Audio.is_alive():
                        threadMP4_Audio.setFilename(mp_filename, wave_filename, mp4_audio_filename)
                    else:
                        threadMP4_Audio.restart()
                        threadMP4_Audio.setFilename(mp_filename, wave_filename, mp4_audio_filename)

            if allow_writeMP4:
                tm.stop()
                curr_timelength = tm.getTimeSec()
                print(f'cam:{camera_id} curr_timelength={curr_timelength}  curr_FPS = {tm.getFPS()}')
                tm.start()

            frame = None

            # 系统退出检查
            system_exit_flag = False
            if system_exit and not havePerson:
                system_exit_flag = True
                saveLogs("当前程序内存资源，超过设置门槛，且当前没有检测到人，强制退出程序!")

            current_global_flag = SharedMemoryManager.read_flag(shmem)
            #print(f'cam:{camera_id} 读取 全局退出内存变量FLAG = {current_global_flag} ...........')
            # 键盘控制
            keyboard = cv.waitKey(5) & 0xFF
            if keyboard == ord('q') or keyboard == 27 or system_exit_flag or current_global_flag ==  SharedMemoryManager.FLAG_TRUE:
                if keyboard == ord('q') or keyboard == 27:
                    returncode = 100
                print("接收到退出指令，正在退出程序...")
                break

            fps.update()

        fps.stop()
        tm.stop()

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
        exit(e.code)
    except Exception as e:
        print(f"程序启动失败: {e}")
        saveLogs(f"程序启动失败: {str(e)}")
        exit(1)