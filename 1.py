# 在文件开头添加必要的导入
import sys
import traceback
import gc


# 修改清理资源函数
def cleanup_resources():
    """清理所有资源"""
    global thread_exit, system_exit, wf, global_stream, global_paudio, global_outmp4
    global global_threads_dict, global_all_threads, audio_record_flag

    print("正在清理所有资源...")

    # 设置退出标志
    thread_exit = True
    system_exit = True
    audio_record_flag = False  # 停止音频录制

    try:
        # 1. 首先关闭音频录制相关资源
        print("正在关闭音频录制资源...")

        # 停止音频文件写入
        if wf is not None:
            try:
                wf = stopWriteFile(wf)
                print("音频文件已关闭")
            except Exception as e:
                print(f"关闭音频文件失败: {e}")
                traceback.print_exc()

        # 清空音频帧缓冲区
        if 'wavframes' in globals():
            try:
                wavframes.clear()
                print("音频帧缓冲区已清空")
            except Exception as e:
                print(f"清空音频帧缓冲区失败: {e}")

        # 2. 停止并关闭音频流
        print("正在关闭音频流...")
        if global_stream is not None:
            try:
                # 先停止流
                if global_stream.is_active():
                    global_stream.stop_stream()
                    print("音频流已停止")

                # 关闭流
                global_stream.close()
                print("音频流已关闭")
                global_stream = None
            except Exception as e:
                print(f"关闭音频流失败: {e}")
                traceback.print_exc()

        # 3. 终止PyAudio实例（这可能导致COM异常）
        if global_paudio is not None:
            try:
                # 尝试安全地终止PyAudio
                print("正在终止PyAudio实例...")

                # 在某些情况下，直接terminate可能会导致COM异常
                # 我们先尝试关闭所有打开的流
                try:
                    # 检查是否有打开的流
                    if hasattr(global_paudio, '_streams'):
                        for stream in list(global_paudio._streams):
                            try:
                                if stream.is_active():
                                    stream.stop_stream()
                                stream.close()
                            except Exception:
                                pass
                except Exception:
                    pass

                # 等待一小段时间让系统处理
                time.sleep(0.1)

                # 尝试terminate，但捕获可能的异常
                global_paudio.terminate()
                print("PyAudio实例已终止")
                global_paudio = None
            except Exception as e:
                print(f"终止PyAudio实例失败: {e}")
                traceback.print_exc()
                # 在某些情况下，我们可能需要忽略这个错误继续执行

        # 4. 停止所有线程
        print("正在停止所有线程...")

        # 创建线程列表的副本，避免在迭代过程中修改
        threads_to_stop = list(global_all_threads)

        for thread in threads_to_stop:
            if thread and thread.is_alive():
                thread_name = thread.__class__.__name__
                try:
                    # 先尝试设置停止标志
                    if hasattr(thread, 'stop'):
                        thread.stop()
                    elif hasattr(thread, '_stop_event'):
                        thread._stop_event.set()
                    elif hasattr(thread, 'running'):
                        thread.running = False
                    elif hasattr(thread, 'workstatus'):
                        thread.workstatus = False
                    elif hasattr(thread, 'exit_flag'):
                        thread.exit_flag = True

                    print(f"已发送停止信号给线程: {thread_name}")
                except Exception as e:
                    print(f"发送停止信号给线程 {thread_name} 失败: {e}")

        # 等待线程结束（短暂等待）
        print("正在等待线程结束...")
        for thread in threads_to_stop:
            if thread and thread.is_alive():
                thread_name = thread.__class__.__name__
                try:
                    # 设置超时，避免无限等待
                    thread.join(timeout=2.0)
                    if thread.is_alive():
                        print(f"警告: 线程 {thread_name} 未能在超时时间内结束")
                    else:
                        print(f"线程 {thread_name} 已结束")
                except Exception as e:
                    print(f"等待线程 {thread_name} 结束失败: {e}")

        # 5. 关闭视频写入器
        print("正在关闭视频写入器...")
        if global_outmp4 is not None:
            try:
                global_outmp4.release()
                print("视频写入器已释放")
                global_outmp4 = None
            except Exception as e:
                print(f"关闭视频写入器失败: {e}")
                traceback.print_exc()

        # 6. 清理线程字典和列表
        global_threads_dict.clear()
        global_all_threads.clear()

        # 7. 关闭OpenCV窗口
        print("正在关闭OpenCV窗口...")
        try:
            cv.destroyAllWindows()
            # 确保窗口关闭
            for i in range(5):
                cv.waitKey(1)
            print("所有OpenCV窗口已关闭")
        except Exception as e:
            print(f"关闭OpenCV窗口失败: {e}")
            traceback.print_exc()

        # 8. 清理共享内存（如果存在）
        try:
            if 'shmem' in locals() and shmem is not None:
                shmem.close()
                print("共享内存已关闭")
        except Exception as e:
            print(f"关闭共享内存失败: {e}")

        # 9. 强制垃圾回收
        print("正在执行垃圾回收...")
        try:
            gc.collect()
            print("垃圾回收完成")
        except Exception as e:
            print(f"垃圾回收失败: {e}")

        print("资源清理完成")

    except Exception as e:
        print(f"清理资源时发生未预期的错误: {e}")
        traceback.print_exc()


# 修改信号处理函数，添加更详细的处理
def signal_handler(sig, frame):
    """信号处理函数，用于优雅退出"""
    global thread_exit, system_exit

    # 获取信号名称
    signal_names = {
        signal.SIGINT: "SIGINT (Ctrl+C)",
        signal.SIGTERM: "SIGTERM (终止信号)",
        signal.SIGABRT: "SIGABRT (异常终止)",
    }

    # 添加Windows特有的信号
    if hasattr(signal, 'SIGBREAK'):
        signal_names[signal.SIGBREAK] = "SIGBREAK (Ctrl+Break)"

    signal_name = signal_names.get(sig, f"未知信号 ({sig})")

    print(f"\n接收到信号 {signal_name}，正在优雅退出程序...")
    saveLogs(f"接收到退出信号 {signal_name}，正在优雅退出程序")

    # 设置退出标志
    thread_exit = True
    system_exit = True

    # 立即执行清理
    cleanup_resources()

    # 根据信号类型决定退出方式
    if sig == signal.SIGTERM:
        print("SIGTERM信号接收，立即退出进程")
        sys.exit(0)
    elif sig == signal.SIGINT:
        print("Ctrl+C接收，正常退出")
        sys.exit(0)
    else:
        sys.exit(1)


# 修改startWareStream函数，添加更好的错误处理
def startWareStream():
    CHUNK = 1024
    FORMAT = WAV_FORMAT
    CHANNELS = WAV_CHANNELS
    RATE = WAV_RATE

    timeDealy = 10  # 音频缓存时长10s
    totalbuffer = int(RATE / CHUNK * timeDealy)
    print(f'totalbuffer = {totalbuffer}')

    try:
        p = pyaudio.PyAudio()

        # 检查可用的输入设备
        info = p.get_host_api_info_by_index(0)
        numdevices = info.get('deviceCount')

        print(f"找到 {numdevices} 个音频设备")
        for i in range(numdevices):
            device_info = p.get_device_info_by_host_api_device_index(0, i)
            if device_info.get('maxInputChannels') > 0:
                print(f"输入设备 {i}: {device_info.get('name')}")

        def callback(in_data, frame_count, time_info, status):
            global wf, audio_record_flag, thread_exit

            # 检查是否应该停止
            if thread_exit or not audio_record_flag:
                return (in_data, pyaudio.paComplete)

            try:
                if wf is None:
                    wavframes.append(in_data)
                    if len(wavframes) > totalbuffer:
                        del wavframes[0]
                else:
                    try:
                        wf.writeframes(in_data)
                    except Exception as e:
                        print(f"音频记录回调函数出现异常: {e}")
                        saveLogs(f"音频记录回调函数出现异常: {str(e)}")

                return (in_data, pyaudio.paContinue)
            except Exception:
                return (in_data, pyaudio.paComplete)

        # 尝试打开默认输入设备
        try:
            stream = p.open(format=FORMAT,
                            channels=CHANNELS,
                            rate=RATE,
                            input=True,
                            frames_per_buffer=CHUNK,
                            stream_callback=callback)

            stream.start_stream()
            print("音频流启动成功")

            return stream, p

        except Exception as e:
            print(f"无法打开音频输入流: {e}")
            print("将运行在无声模式")
            p.terminate()
            return None, None

    except Exception as e:
        print(f"初始化PyAudio失败: {e}")
        print("将运行在无声模式")
        return None, None


# 修改stopWareStream函数，添加更安全的关闭方式
def stopWareStream(stream, p):
    print("* 停止音频流")

    if stream is None or p is None:
        print("* 音频流未初始化")
        return

    try:
        # 先停止流
        if stream.is_active():
            stream.stop_stream()
            print("* 音频流已停止")

        # 关闭流
        stream.close()
        print("* 音频流已关闭")

        # 对于Windows上的COM异常，我们可能需要特殊处理
        if sys.platform == 'win32':
            print("* Windows系统，尝试安全关闭PyAudio")
            try:
                # 尝试延迟关闭，给系统时间处理
                time.sleep(0.5)
                p.terminate()
                print("* PyAudio已终止")
            except Exception as e:
                # 如果terminate失败，记录错误但继续
                print(f"* 警告: PyAudio.terminate() 失败: {e}")
                print("* 尝试强制清理...")
                # 在某些情况下，我们可能需要忽略这个错误
        else:
            # 非Windows系统正常关闭
            p.terminate()
            print("* PyAudio已终止")

    except Exception as e:
        print(f"* 停止音频流时出错: {e}")
        traceback.print_exc()


# 在main函数开始时，添加全局异常处理
def main(camera_id, img_width, img_height, fps_rate):
    """主程序函数"""

    # 设置全局异常处理器
    def global_exception_handler(exc_type, exc_value, exc_traceback):
        """全局异常处理器"""
        if exc_type == KeyboardInterrupt:
            # KeyboardInterrupt已经在signal_handler中处理
            return

        print(f"\n未捕获的异常: {exc_type.__name__}: {exc_value}")
        saveLogs(f"未捕获的异常: {exc_type.__name__}: {exc_value}")

        # 打印完整的堆栈跟踪
        traceback.print_exception(exc_type, exc_value, exc_traceback)

        # 清理资源
        cleanup_resources()

        # 退出程序
        sys.exit(1)

    # 设置全局异常处理器
    sys.excepthook = global_exception_handler

    print(f"摄像头ID: {camera_id}")
    print(f"视频分辨率: {img_width}x{img_height}")
    print(f"视频帧率: {fps_rate}")

    # 创建目录
    if create_directories('./runs/detect/mp4'):
        print("创建目录成功/runs/detect/mp4！")

    if create_directories('./runs/detect/audio'):
        print("创建目录成功/runs/detect/audio！")

    global thread_exit, wf, system_exit
    global global_stream, global_paudio, global_outmp4
    global global_threads_dict, global_all_threads

    # 初始化全局变量
    thread_exit = False
    system_exit = False
    wf = None
    global_stream = None
    global_paudio = None
    global_outmp4 = None
    global_threads_dict = {}
    global_all_threads = []

    # 清除音频帧缓冲区
    if 'wavframes' in globals():
        wavframes.clear()

    threadsDict = {}
    all_threads_list = []
    returncode = 0

    # 打开共享内存（只读）
    shmem = None
    try:
        shmem = SharedMemoryManager.open_shared_memory_readonly()
    except Exception as e:
        print(f"无法打开共享内存: {e}")
        shmem = None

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
        thread = myThreadCamera(camera_id, img_height, img_width, fps_rate)
        thread.start()
        threadsDict["thread摄像头"] = thread
        all_threads_list.append(thread)

        # 加载模型（使用try-except确保失败时能清理资源）
        try:
            model_net = YOLO('yolo26s.pt')
            print("模型加载成功")
        except Exception as e:
            print(f"模型加载失败: {e}")
            raise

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
        TOTOL_DELAY = 120.0  # 延迟120s停止录制视频
        curr_timelength = 0.0
        framesBuffers = []
        havePersonsFlagsBuffers = []
        personBoxsBuffers = []
        BufferLength = 300  # 设置视频帧缓存区长度，300/FPS = 10s 相当于10s的视频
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
        print("正在启动音频流...")
        stream, paudio = startWareStream()
        global_stream = stream
        global_paudio = paudio

        if stream is None:
            print("警告: 音频流启动失败，程序将以无声模式运行")

        # 计算总FPS
        fps = FPS().start()

        # 初始化变量
        result = None
        havePersonsCount = -1
        havePersonFlag = False
        personBoxs = []
        detectThreadCount = 0
        haveThreadError = False
        haveDrawCircle = True

        # 系统循环过程
        while not thread_exit:
            try:
                # 从摄像头获取一帧
                frame = thread.get_frame()
                if frame.any() == 0:
                    time.sleep(0.01)
                    continue

                # 检测线程是否正常运行
                detectThreadCount += 1
                if detectThreadCount > 1000:
                    detectThreadCount = 0
                    haveThreadError, errorThread = detectThreadIsActive(threadsDict)

                # 获取神经网络多线程推理的结果
                curr_havePersonsCount = threadNet.get_count()

                if havePersonsCount != curr_havePersonsCount:
                    result = threadNet.get_result()
                    havePersonsCount = curr_havePersonsCount

                    havePersonsFlagsBuffers.append(havePersonFlag)
                    personBoxsBuffers.append(personBoxs)
                    print('保存发现人脸的标志信息。。。')

                # 设置新的视频帧，用于神经网络多线程开启新的推理
                threadNet.set_image(frame)

                # 根据推理的结果，在视频帧上画框及打点
                if result is not None:
                    frame, havePersonFlag, personBoxs = vis(
                        result['original_frame'],
                        result['detections'],
                        camera_id,
                        haveDrawCircle,
                        fps=thread.get_actual_fps(),
                        haveError=haveThreadError)
                else:
                    # 如果没有检测结果，只显示原始帧
                    timestamp = time.strftime("%Y-%m-%d %X", time.localtime())
                    cv.putText(frame, f"{timestamp} Camera:{camera_id}",
                               (400, 25), cv.FONT_HERSHEY_SIMPLEX, 0.6, (0, 255, 255), 1)
                    havePersonFlag = False
                    personBoxs = []

                if detectThreadCount % 20 == 0:
                    haveDrawCircle = not haveDrawCircle

                # 保存视频帧到缓冲区
                framesBuffers.append(frame)

                # 保证缓冲区的大小
                if len(havePersonsFlagsBuffers) > havePersonsBufferLength:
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
                if allow_writeMP4 and not video_writer_thread.current_writer:
                    nowtime = str(datetime.datetime.now())[:19].replace(':', "_")
                    mp_filename = f'runs/detect/mp4/{nowtime}-cam{camera_id}.mp4'
                    wave_filename = f'runs/detect/audio/{nowtime}-cam{camera_id}.wav'
                    mp4_audio_filename = f'runs/detect/{nowtime}_audio-cam{camera_id}.mp4'

                    # 使用视频写入线程开始新视频
                    video_writer_thread.start_new_video(mp_filename)
                    global_outmp4 = video_writer_thread.current_writer

                    # 开始音频录制
                    if paudio is not None:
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
                        video_writer_thread.stop_current_video()
                        allow_writeMP4 = False

                        # 停止音频录制
                        if wf is not None:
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

                # 系统退出检查
                system_exit_flag = False
                if system_exit and not havePerson:
                    system_exit_flag = True
                    saveLogs("当前程序内存资源，超过设置门槛，且当前没有检测到人，强制退出程序!")

                # 通过全局共享内存文件读取系统发出的退出标记
                current_global_flag = SharedMemoryManager.FLAG_FALSE
                if shmem is not None:
                    try:
                        current_global_flag = SharedMemoryManager.read_flag(shmem)
                    except Exception as e:
                        print(f"读取共享内存失败: {e}")

                # 等待键盘输入
                keyboard = cv.waitKey(20) & 0xFF
                if keyboard == ord(
                        'q') or keyboard == 27 or system_exit_flag or current_global_flag == SharedMemoryManager.FLAG_TRUE:
                    if keyboard == ord('q') or keyboard == 27:
                        returncode = 100
                    print("接收到退出指令，正在退出程序...")
                    break

                fps.update()

            except Exception as e:
                print(f"主循环发生异常: {e}")
                traceback.print_exc()
                saveLogs(f"主循环发生异常: {str(e)}")
                # 继续运行，但记录错误

        fps.stop()
        tm.stop()

        # 处理未完成的音视频资源
        print("处理未完成的音视频资源...")
        if global_outmp4 is not None or (video_writer_thread and video_writer_thread.current_writer):
            # 停止当前视频写入
            if video_writer_thread:
                video_writer_thread.stop_current_video()

            # 停止音频录制
            if wf is not None:
                wf = stopWriteFile(wf)

            # 如果有文件名，添加到合并队列
            if mp_filename and wave_filename and mp4_audio_filename:
                if threadMP4_Audio.is_alive():
                    threadMP4_Audio.setFilename(mp_filename, wave_filename, mp4_audio_filename)
                else:
                    threadMP4_Audio.restart()
                    threadMP4_Audio.setFilename(mp_filename, wave_filename, mp4_audio_filename)

        # 停止音视频合并线程
        if threadMP4_Audio and threadMP4_Audio.is_alive():
            print("等待音视频合并线程完成...")
            threadMP4_Audio.exit()
            # 等待线程处理队列中的任务
            while threadMP4_Audio.is_alive() and len(threadMP4_Audio.filenameList) > 0:
                time.sleep(1)
            print("音视频合并线程已停止")

    except KeyboardInterrupt:
        print("\n检测到Ctrl+C，正在优雅退出...")
        saveLogs("检测到Ctrl+C，正在优雅退出程序")
        returncode = 130  # Ctrl+C的标准退出码
    except SystemExit as e:
        print(f"系统退出: {e}")
        returncode = getattr(e, 'code', 0)
    except Exception as e:
        print(f"程序运行时发生异常: {e}")
        traceback.print_exc()
        saveLogs(f"程序运行时发生异常: {str(e)}")
        returncode = 1
    finally:
        # 清理资源
        cleanup_resources()

        # 关闭共享内存
        if shmem is not None:
            try:
                shmem.close()
            except Exception as e:
                print(f"关闭共享内存失败: {e}")

        print(f"[INFO] approx. FPS: {fps.fps() if 'fps' in locals() else 'N/A'}")
        print("程序退出完成")

    return returncode


# 修改注册退出处理器的函数
def register_exit_handlers():
    """注册退出处理器"""
    # 注册信号处理器
    signal.signal(signal.SIGINT, signal_handler)  # Ctrl+C
    signal.signal(signal.SIGTERM, signal_handler)  # 终止信号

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

    print("退出处理器已注册")