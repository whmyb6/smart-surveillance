''' 
##------------------------------------------------------------------------------------------------------------------
    程序说明：
      双摄像头多线程运行的人体检测程序。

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


    更新日志：
         2025-12-25 自动添加日志目录    
         2025-12-30 统一音频参数设置
         2026-01-22 增加视频分辨率定义    
         2026-01-26 增加视频帧率控制
         2026-01-27 增加双摄像头支持

                                                作者：whm
                                                日期：2024-10-08
                                                更新：2026-01-27
'''  ##-------------------------------------------------------------------------------------------------------------------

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

# 视频分辨率
IMAGE_WIDTH = 1920
IMAGE_HEIGHT = 1080
FRAME_RATE = 30.0

# 全局变量
thread_exit = False  # 多线程退出标记
system_exit = False  # 系统因资源受限，强制退出
logfilename = f"runs/detect/person_{str(datetime.datetime.now())[:19].replace(':', '_')}.log"

# 音频参数
wavframes = []  # 音频缓冲区
wf = None  # 音频文件句柄
audio_record_flag = True
WAV_FORMAT = pyaudio.paInt16
WAV_CHANNELS = 2
WAV_RATE = 44100


# 系统信息监控线程
class myThreadSystemInfo(threading.Thread):
    def __init__(self, pid):
        super(myThreadSystemInfo, self).__init__()
        self.one_info = None
        self.pid = pid
        self.count = 0
        self.jl_exit = 0

    def get_cpu_temperature(self):
        w = wmi.WMI(namespace="root\OpenHardwareMonitor")
        temperature_infos = w.Sensor()
        resultstr = ''
        for sensor in temperature_infos:
            if sensor.SensorType == 'Temperature' and 'Core' in sensor.Name:
                resultstr += f'{sensor.Name} : {sensor.Value}°C '
        return resultstr

    def get_currprocess_use(self):
        current_process = psutil.Process(self.pid)
        memory_info = current_process.memory_info()
        return memory_info.rss, memory_info.vms

    def get_cpu_usage(self):
        cpu_usage = psutil.cpu_percent(interval=1)
        return cpu_usage

    def get_memory_usage(self):
        memory = psutil.virtual_memory()
        memory_usage = memory.percent
        return memory_usage

    def showSystemInfo(self):
        global system_exit
        rss, vms = self.get_currprocess_use()
        cpu_usage = self.get_cpu_usage()
        memory_usage = self.get_memory_usage()
        cpu_temperature = self.get_cpu_temperature()

        if self.count == 10:  # 延时到第10秒给参数赋值
            self.one_info = rss, vms, cpu_usage, memory_usage

        if self.one_info is None:
            currInfo = f"当前程序 常驻内存: size={rss / 1024 ** 2:.2f} MB, 虚拟内存={vms / 1024 ** 2:.2f} MB"
            print(f"{currInfo}\n系统CPU占用率：{cpu_usage}% \n系统内存占用率：{memory_usage}%")
            print(cpu_temperature)
        else:
            rss1, vms1, cpu_usage1, memory_usage1 = self.one_info
            currInfo = f"当前程序 常驻内存: size={rss / 1024 ** 2:.2f} MB 增长{(rss - rss1) / 1024 ** 2:.2f} MB , 虚拟内存={vms / 1024 ** 2:.2f} MB 增长{(vms - vms1) / 1024 ** 2:.2f} MB 系统CPU占用率：{cpu_usage}% {cpu_temperature}"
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

    def run(self):
        global thread_exit
        while not thread_exit:
            self.showSystemInfo()
            if self.count < 30:
                self.count += 1
            time.sleep(5)


# 音频流管理
def startWareStream():
    CHUNK = 1024
    FORMAT = WAV_FORMAT
    CHANNELS = WAV_CHANNELS
    RATE = WAV_RATE
    timeDelay = 5
    totalbuffer = int(RATE / CHUNK * timeDelay)

    p = pyaudio.PyAudio()

    def callback(in_data, frame_count, time_info, status):
        global wf
        if wf is None:
            wavframes.append(in_data)
            if len(wavframes) > totalbuffer:
                del wavframes[0]
        else:
            try:
                wf.writeframes(in_data)
            except Exception as e:
                print("  音频记录回调函数出现异常:", e)
                saveLogs(f"音频记录回调函数出现异常:{str(e)}")
        if audio_record_flag:
            return (in_data, pyaudio.paContinue)
        else:
            return (in_data, pyaudio.paComplete)

    stream = p.open(format=FORMAT,
                    channels=CHANNELS,
                    rate=RATE,
                    input=True,
                    frames_per_buffer=CHUNK,
                    stream_callback=callback)
    stream.start_stream()
    return stream, p


def streamToFile(filename, p):
    CHANNELS = WAV_CHANNELS
    FORMAT = WAV_FORMAT
    RATE = WAV_RATE
    wfile = wave.open(filename, 'wb')
    wfile.setnchannels(CHANNELS)
    wfile.setsampwidth(p.get_sample_size(FORMAT))
    wfile.setframerate(RATE)
    wfile.writeframes(b''.join(wavframes))
    wavframes.clear()
    return wfile


def stopWriteFile(wfile):
    if wfile is not None:
        wfile.close()
    return None


def stopWareStream(stream, p):
    print("* recording")
    stream.stop_stream()
    stream.close()
    p.terminate()
    print("* recording done!")


# 音视频合并
def mergeMP4andAudio(mp4_filename, wav_filename, mp4_audio_filename):
    audioclip = AudioFileClip(wav_filename)
    videoclip = VideoFileClip(mp4_filename)

    chang_rate = audioclip.duration / videoclip.duration
    new_audio = audioclip.fl_time(lambda t: chang_rate * t, apply_to=['mask', 'audio'])
    new_audio = new_audio.set_duration(videoclip.duration)

    final_clip = videoclip.set_audio(new_audio)
    video = CompositeVideoClip([final_clip])
    video.write_videofile(mp4_audio_filename, codec='mpeg4', bitrate='5000k')

    final_clip.close()
    audioclip.close()
    videoclip.close()
    new_audio.close()
    video.close()


class myThreadMP4andAudio(threading.Thread):
    def __init__(self):
        super(myThreadMP4andAudio, self).__init__()
        self.workstatus = True
        self.filenameList = []
        self.status = "INIT"

    def setFilename(self, mp4_filename, wav_filename, mp4_audio_filename):
        self.filenameList.append([mp4_filename, wav_filename, mp4_audio_filename])

    def exit(self):
        self.workstatus = False

    def run(self):
        global system_exit
        self.status = "RUNNING"
        try:
            while self.workstatus or len(self.filenameList) > 0:
                if len(self.filenameList) > 0:
                    mp4_filename, wav_filename, mp4_audio_filename = self.filenameList[0]
                    mergeMP4andAudio(mp4_filename, wav_filename, mp4_audio_filename)
                    del self.filenameList[0]
                    print(f'合并文件完成 {mp4_audio_filename}!')
                    saveLogs(f'合并文件完成 {mp4_audio_filename}!')
                else:
                    print('~~~~~~~~~~~~~~~<<<<<<<<<<<<<<< 等待处理音频与视频文件合并 >>>>>>>>>>>>>>>~~~~~~~~~~~~~ ')
                time.sleep(1)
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


# 神经网络推理线程（支持多个摄像头）
class myNetInference(threading.Thread):
    def __init__(self, model):
        super(myNetInference, self).__init__()
        self.model = model
        self.images = {}  # 存储多个摄像头的图像
        self.results = {}  # 存储多个摄像头的推理结果
        self.letterbox_scales = {}  # 存储多个摄像头的缩放比例
        self.counts = {}  # 存储多个摄像头的推理计数
        self.startCalu = {}  # 控制每个摄像头是否开始推理

    def set_image(self, camera_id, image):
        self.images[camera_id] = image
        self.startCalu[camera_id] = True

    def get_result(self, camera_id):
        return self.results.get(camera_id, [])

    def get_letterbox_scale(self, camera_id):
        return self.letterbox_scales.get(camera_id, 1.0)

    def get_count(self, camera_id):
        return self.counts.get(camera_id, 0)

    def run(self):
        global thread_exit
        for camera_id in [0, 1]:
            self.counts[camera_id] = 0
            self.results[camera_id] = []
            self.letterbox_scales[camera_id] = 1.0
            self.startCalu[camera_id] = False

        while not thread_exit:
            for camera_id in [0, 1]:
                if self.startCalu.get(camera_id, False):
                    self.startCalu[camera_id] = False
                    if camera_id in self.images:
                        input_blob = cv.cvtColor(self.images[camera_id], cv.COLOR_BGR2RGB)
                        input_blob, letterbox_scale = letterbox(input_blob)
                        self.results[camera_id] = deepcopy(self.model.infer(input_blob))
                        self.letterbox_scales[camera_id] = deepcopy(letterbox_scale)
                        self.counts[camera_id] = self.counts.get(camera_id, 0) + 1

                        if self.counts[camera_id] > 100:
                            self.counts[camera_id] = 0

                        del input_blob
                        del letterbox_scale
            time.sleep(0.001)


# 双摄像头线程
class myThreadDualCamera(threading.Thread):
    def __init__(self, camera_ids, img_height, img_width):
        super(myThreadDualCamera, self).__init__()
        self.camera_ids = camera_ids
        self.img_height = img_height
        self.img_width = img_width
        self.frames = {}
        self.caps = {}

        # 初始化所有摄像头
        for cam_id in camera_ids:
            self.frames[cam_id] = np.zeros((img_height, img_width, 3), dtype=np.uint8)
            self.caps[cam_id] = cv.VideoCapture(cam_id)

            # 设置摄像头参数
            self.caps[cam_id].set(cv.CAP_PROP_FRAME_WIDTH, img_width)
            self.caps[cam_id].set(cv.CAP_PROP_FRAME_HEIGHT, img_height)
            self.caps[cam_id].set(cv.CAP_PROP_BUFFERSIZE, 1)
            self.caps[cam_id].set(cv.CAP_PROP_FPS, 30)

    def get_frame(self, camera_id):
        return self.frames.get(camera_id, None)

    def get_all_frames(self):
        return {cam_id: self.frames.get(cam_id, None) for cam_id in self.camera_ids}

    def run(self):
        global thread_exit

        while not thread_exit:
            for cam_id, cap in self.caps.items():
                ret, frame = cap.read()
                if ret:
                    # 调整图像大小确保一致
                    if frame.shape[:2] != (self.img_height, self.img_width):
                        frame = cv.resize(frame, (self.img_width, self.img_height))
                    self.frames[cam_id] = deepcopy(frame)
                    del frame
                else:
                    # 摄像头重连逻辑
                    timeout = 1
                    while True and not thread_exit:
                        print(f"{str(datetime.datetime.now())[:19]} 读取摄像头{cam_id}失败，重新打开...")
                        cap.release()
                        time.sleep(timeout)
                        self.caps[cam_id] = cv.VideoCapture(cam_id)
                        if self.caps[cam_id].isOpened():
                            break
                        else:
                            if timeout < 5:
                                timeout += 1
            time.sleep(0.01)

        # 释放所有摄像头
        for cap in self.caps.values():
            cap.release()


# YOLOX相关函数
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


# 可视化函数（支持多个摄像头）
def vis(dets, srcimg, letterbox_scale, drawCircle, fps=None, haveError=False, camera_id=0):
    res_img = srcimg.copy()

    if fps is not None:
        fps_label = "FPS: %.2f" % fps
        cv.putText(res_img, fps_label, (10, 25), cv.FONT_HERSHEY_SIMPLEX, 1, (0, 0, 255), 2)

    timestr = time.strftime("%Y-%m-%d %X", time.localtime())

    # 摄像头标识
    camera_text = f"Camera {camera_id}"
    cv.putText(res_img, camera_text, (10, 60), cv.FONT_HERSHEY_SIMPLEX, 0.8, (255, 255, 255), 2)
    cv.putText(res_img, camera_text, (10, 60), cv.FONT_HERSHEY_SIMPLEX, 0.8, (0, 255, 0), 1)

    # 时间戳
    cv.putText(res_img, timestr, (10, 90), cv.FONT_HERSHEY_SIMPLEX, 0.6, (255, 255, 255), 2)
    cv.putText(res_img, timestr, (10, 90), cv.FONT_HERSHEY_SIMPLEX, 0.6, (0, 255, 255), 1)

    # 状态指示灯
    center_coordinates = (srcimg.shape[1] - 20, 20)
    radius = 5
    color = (0, 255, 0) if not haveError else (0, 0, 255)
    thickness = -1
    if drawCircle:
        cv.circle(res_img, center_coordinates, radius, color, thickness)

    havePerson = False
    personBoxs = []

    for det in dets:
        box = unletterbox(det[:4], letterbox_scale).astype(np.int32)
        score = det[-2]
        cls_id = int(det[-1])

        if cls_id == 0:  # person class
            havePerson = True
            personBoxs.append(box.tolist())

            x0, y0, x1, y1 = box
            text = '{}:{:.1f}%'.format(classes[cls_id], score * 100)
            font = cv.FONT_HERSHEY_SIMPLEX
            txt_size = cv.getTextSize(text, font, 0.4, 1)[0]

            # 绘制检测框
            cv.rectangle(res_img, (x0, y0), (x1, y1), (0, 255, 0), 2)
            cv.rectangle(res_img, (x0, y0 + 1), (x0 + txt_size[0] + 1, y0 + int(1.5 * txt_size[1])), (255, 255, 255),
                         -1)
            cv.putText(res_img, text, (x0, y0 + txt_size[1]), font, 0.4, (0, 0, 0), thickness=1)

    return res_img, havePerson, personBoxs


# 日志功能
def saveLogs(logs):
    global logfilename
    nowtime = str(datetime.datetime.now())[:19]
    with open(logfilename, 'a') as f:
        f.write(nowtime + " " + logs + "\n")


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

            if hasattr(threads[key], 'restart'):
                threads[key].restart()
                saveLogs(f"重启:线程{key}，**************")

            haveERROR = True
            system_exit = True
            errorDict.append(key)

    print("")
    return haveERROR, errorDict


def create_directories(path):
    try:
        os.makedirs(path, exist_ok=True)
        return os.path.isdir(path)
    except Exception:
        return False


# 主程序函数（双摄像头版本）
def main():
    # 创建必要的目录
    create_directories('./runs/detect/mp4')
    create_directories('./runs/detect/audio')
    create_directories('./runs/detect/mp4/camera0')
    create_directories('./runs/detect/mp4/camera1')

    global thread_exit, wf, system_exit
    threadsDict = {}
    returncode = 0

    # 摄像头配置
    camera_ids = [ 1]  # 两个摄像头
    img_height = IMAGE_HEIGHT
    img_width = IMAGE_WIDTH

    # 获取当前进程PID
    pid = os.getpid()

    # 启动系统资源监控线程
    threadSystemInfo = myThreadSystemInfo(pid)
    threadSystemInfo.start()
    threadsDict["threadSystemInfo系统资源"] = threadSystemInfo

    # 启动音视频合并线程
    threadMP4_Audio = myThreadMP4andAudio()
    threadMP4_Audio.start()
    threadsDict["threadMP4_Audio合并音视频"] = threadMP4_Audio

    # 启动双摄像头线程
    dualCamera = myThreadDualCamera(camera_ids, img_height, img_width)
    dualCamera.start()
    threadsDict["双摄像头线程"] = dualCamera

    # 加载YOLOX模型（支持GPU加速）
    model_net = YoloX(modelPath='object_detection_yolox_2022nov.onnx',
                      confThreshold=0.75,
                      nmsThreshold=0.6,
                      objThreshold=0.6,
                      backendId=cv.dnn.DNN_BACKEND_CUDA,
                      targetId=cv.dnn.DNN_TARGET_CUDA)

    # 启动神经网络推理线程
    threadNet = myNetInference(model_net)
    threadNet.start()
    threadsDict["神经网络推理"] = threadNet

    # 创建计时器
    tm = cv.TickMeter()
    tm.reset()

    # 视频编码器
    fourcc = cv.VideoWriter_fourcc(*'mp4v')

    # 为每个摄像头创建视频写入器
    video_writers = {0: None, 1: None}

    # 控制参数
    allow_writeMP4 = {0: False, 1: False}  # 是否保存视频
    TOTOL_DELAY = 120.0  # 保存视频延时
    curr_timelength = {0: 0.0, 1: 0.0}  # 当前时长

    # 帧缓冲区
    framesBuffers = {0: [], 1: []}
    havePersonsFlagsBuffers = {0: [], 1: []}
    personBoxsBuffers = {0: [], 1: []}
    BufferLength = 300
    havePersonsBufferLength = 10

    # 视频文件名
    mp_filenames = {0: '', 1: ''}
    wave_filenames = {0: '', 1: ''}
    mp4_audio_filenames = {0: '', 1: ''}

    # 创建显示窗口
    window_names = {}
    for cam_id in camera_ids:
        window_name = f'Camera {cam_id} - Human Detection'
        window_names[cam_id] = window_name
        cv.namedWindow(window_name, cv.WINDOW_NORMAL)
        cv.resizeWindow(window_name, 640, 480)

    # 开启音频流
    stream, paudio = startWareStream()

    # FPS计数器
    fps_counters = {0: FPS().start(), 1: FPS().start()}

    # 初始化变量
    preds = {0: [], 1: []}
    letterbox_scales = {0: 1.0, 1: 1.0}
    havePersonsCount = {0: -1, 1: -1}
    havePersonFlags = {0: False, 1: False}
    personBoxs = {0: [], 1: []}
    detectThreadCount = 0
    haveThreadError = False
    haveDrawCircle = True

    # 主循环
    while not thread_exit:
        # 检测线程状态
        detectThreadCount += 1
        if detectThreadCount > 1000:
            detectThreadCount = 0
            haveThreadError, errorThread = detectThreadIsActive(threadsDict)

        # 获取所有摄像头的帧
        all_frames = dualCamera.get_all_frames()

        # 处理每个摄像头
        for cam_id in camera_ids:
            frame = all_frames.get(cam_id)

            if frame is None or frame.any() == 0:
                continue

            # 检查神经网络推理是否更新
            curr_havePersonsCount = threadNet.get_count(cam_id)

            if havePersonsCount[cam_id] != curr_havePersonsCount:
                preds[cam_id] = threadNet.get_result(cam_id)
                letterbox_scales[cam_id] = threadNet.get_letterbox_scale(cam_id)
                havePersonsCount[cam_id] = curr_havePersonsCount

                # 保存到缓冲区
                havePersonsFlagsBuffers[cam_id].append(havePersonFlags[cam_id])
                personBoxsBuffers[cam_id].append(personBoxs[cam_id])

            # 设置新的推理图像
            threadNet.set_image(cam_id, frame)

            # 可视化
            frame_vis, havePersonFlags[cam_id], personBoxs[cam_id] = vis(
                preds[cam_id], frame, letterbox_scales[cam_id],
                haveDrawCircle, haveError=haveThreadError, camera_id=cam_id
            )

            # 更新FPS计数器
            fps_counters[cam_id].update()
            fps = fps_counters[cam_id].fps()

            # 显示FPS
            cv.putText(frame_vis, f"FPS: {fps:.1f}", (10, 120),
                       cv.FONT_HERSHEY_SIMPLEX, 0.7, (0, 255, 255), 2)

            # 保存帧到缓冲区
            framesBuffers[cam_id].append(frame_vis)

            # 管理缓冲区大小
            if len(havePersonsFlagsBuffers[cam_id]) > havePersonsBufferLength:
                del havePersonsFlagsBuffers[cam_id][0]
                del personBoxsBuffers[cam_id][0]

            if len(framesBuffers[cam_id]) > BufferLength:
                del framesBuffers[cam_id][0]

            # 显示结果
            cv.imshow(window_names[cam_id], frame_vis)

            # 检测到人的逻辑（只对摄像头0进行视频录制）
            if cam_id == 0:  # 只保存摄像头0的视频
                lst = personBoxsBuffers[cam_id]
                cleaned_list = list(filter(lambda x: lst.count(x) == 1, lst))
                havePerson = True if sum(havePersonsFlagsBuffers[cam_id]) > 3 and len(cleaned_list) > 3 else False

                # 检测到人，开始/继续录制
                if havePerson:
                    allow_writeMP4[cam_id] = True
                    tm.reset()
                    tm.start()

                # 开始录制
                if video_writers[cam_id] is None and allow_writeMP4[cam_id]:
                    nowtime = str(datetime.datetime.now())[:19].replace(':', "_")
                    mp_filenames[cam_id] = f'runs/detect/mp4/camera{cam_id}/{nowtime}.mp4'
                    wave_filenames[cam_id] = f'runs/detect/audio/{nowtime}.wav'
                    mp4_audio_filenames[cam_id] = f'runs/detect/{nowtime}_camera{cam_id}_audio.mp4'

                    video_writers[cam_id] = cv.VideoWriter(
                        mp_filenames[cam_id], fourcc, FRAME_RATE, (img_width, img_height)
                    )

                    # 开始音频录制
                    wf = streamToFile(wave_filenames[cam_id], paudio)

                    # 保存缓冲区中的帧
                    for buf_frame in framesBuffers[cam_id]:
                        video_writers[cam_id].write(buf_frame)

                # 继续录制
                if video_writers[cam_id] is not None:
                    if curr_timelength[cam_id] < TOTOL_DELAY:
                        video_writers[cam_id].write(frame_vis)
                    else:
                        # 停止录制
                        curr_timelength[cam_id] = 0.0
                        video_writers[cam_id].release()
                        video_writers[cam_id] = None
                        allow_writeMP4[cam_id] = False

                        # 停止音频录制
                        wf = stopWriteFile(wf)

                        # 合并音视频
                        if threadMP4_Audio.is_alive():
                            threadMP4_Audio.setFilename(
                                mp_filenames[cam_id],
                                wave_filenames[cam_id],
                                mp4_audio_filenames[cam_id]
                            )

                # 更新时间
                if allow_writeMP4[cam_id]:
                    tm.stop()
                    curr_timelength[cam_id] = tm.getTimeSec()
                    tm.start()

            # 清理
            del frame_vis

        # 闪烁指示灯
        if detectThreadCount % 20 == 0:
            haveDrawCircle = not haveDrawCircle

        # 系统退出检查
        system_exit_flag = False
        if system_exit and not any(havePersonFlags.values()):
            system_exit_flag = True
            saveLogs("当前程序内存资源，超过设置门槛，且当前没有检测到人，强制退出程序!")

        # 键盘控制
        key = cv.waitKey(5) & 0xFF
        if key == ord('q') or key == 27 or system_exit_flag:
            if key == ord('q') or key == 27:
                returncode = 100

            # 停止音频
            if wf is not None:
                wf = stopWriteFile(wf)
            stopWareStream(stream, paudio)

            thread_exit = True

    # 停止所有FPS计数器
    for fps_counter in fps_counters.values():
        fps_counter.stop()

    # 停止所有视频写入器
    for cam_id in camera_ids:
        if video_writers[cam_id] is not None:
            video_writers[cam_id].release()

            # 处理未完成的音视频合并
            if threadMP4_Audio.is_alive():
                threadMP4_Audio.setFilename(
                    mp_filenames[cam_id],
                    wave_filenames[cam_id],
                    mp4_audio_filenames[cam_id]
                )

    # 等待线程结束
    time.sleep(2)
    threadMP4_Audio.exit()

    # 等待所有线程
    threadSystemInfo.join()
    dualCamera.join()
    threadNet.join()
    threadMP4_Audio.join()

    print("[INFO] 程序结束")
    return returncode


# 主入口
if __name__ == "__main__":
    r = main()
    exit(r)