
'''
   启动多线程人体检测工具，发现异常自动重启
   更新 2026-01-27
   主要改进：
        多摄像头支持：可以同时调用多个摄像头
        独立管理：每个摄像头进程独立运行，互不干扰
        错误恢复：摄像头崩溃后自动重启（除非返回码为100）
        优雅退出：支持全局退出和单独退出
        资源管理：添加了启动间隔，避免资源冲突
        自动重启：线程退出后自动重新启动
        异常保护：连续异常超过20次则停止重启


                           作者：whm
                           日期：2024-11-15
                           更新：2026-01-27
'''

from subprocess import Popen
import time
import threading
from global_shared_config import SharedMemoryManager

# 摄像头配置
cameras = [
    #{"id": 0, "width": 640, "height": 480},
    {"id": 0, "width": 1280, "height": 720},
    #{"id": 1, "width": 1920, "height": 1080},
]

# 存储所有进程和线程
camera_threads = []
camera_processes = {}
stop_all = False

# 存储每个摄像头的异常计数
camera_error_counts = {}


def monitor_camera(camera_config):
    """监控单个摄像头的线程函数"""
    global stop_all

    camera_id = camera_config['id']
    # 初始化该摄像头的错误计数
    camera_error_counts[camera_id] = 0
    max_errors = 20  # 最大允许错误次数

    print(f"开始监控摄像头 {camera_id}")

    while not stop_all and camera_error_counts[camera_id] < max_errors:
        try:
            #cmd = f"python 多线程-人体检测-参数和中断捕捉.py --camera-id {camera_config['id']} --width {camera_config['width']} --height {camera_config['height']}"
            cmd = f"python 多线程-人体检测-GPU-YOLO26.py --camera-id {camera_config['id']} --width {camera_config['width']} --height {camera_config['height']}"
            print(f"启动摄像头 {camera_id}: {cmd}")

            # 启动摄像头进程
            p = Popen(cmd, shell=True)
            camera_processes[camera_id] = p

            # 等待进程结束
            returncode = p.wait()

            # 清除摄像头进程引用
            camera_processes[camera_id] = None

            print(f"摄像头 {camera_id} 进程退出，返回码: {returncode}，当前异常计数: {camera_error_counts[camera_id]}")

            # 检查是否需要停止所有摄像头
            if returncode == 100:
                # 设置全局共享内存文件的退出标记为真，让所有摄像头线程检测到后，自动退出
                SharedMemoryManager.write_flag(shmem, SharedMemoryManager.FLAG_TRUE)

                print(f"摄像头 {camera_id} 修改全局内存文件变量退出FLAG = True .............")
                print(f"摄像头 {camera_id} 请求全局退出")
                stop_all = True
                break

            # 检查返回码并更新错误计数
            if returncode == 0:
                # 正常退出，重置错误计数
                camera_error_counts[camera_id] = 0
                print(f"摄像头 {camera_id} 正常退出，5秒后重启...")
                time.sleep(5)  # 等待一段时间后重启
            else:
                # 异常退出，增加错误计数
                camera_error_counts[camera_id] += 1

                if camera_error_counts[camera_id] >= max_errors:
                    print(f"摄像头 {camera_id} 异常退出已达 {max_errors} 次，停止重启!")
                    print(f"摄像头 {camera_id} 将被永久停止，请检查设备或配置。")
                    break
                else:
                    # 计算等待时间，错误越多等待时间越长（指数退避）
                    wait_time = 5 # min(5 * (2 ** (camera_error_counts[camera_id] - 1)), 300)  # 最大等待300秒
                    print(f"摄像头 {camera_id} 异常退出，错误计数: {camera_error_counts[camera_id]}/{max_errors}")
                    print(f"等待 {wait_time} 秒后重启...")
                    time.sleep(wait_time)

        except KeyboardInterrupt:
            print(f"摄像头 {camera_id} 监控线程收到中断信号")
            stop_all = True
            break
        except Exception as e:
            # 捕获其他异常，也计入错误计数
            camera_error_counts[camera_id] += 1
            print(f"摄像头 {camera_id} 监控异常: {e}")

            if camera_error_counts[camera_id] >= max_errors:
                print(f"摄像头 {camera_id} 异常计数已达 {max_errors} 次，停止重启!")
                print(f"摄像头 {camera_id} 将被永久停止，请检查设备或配置。")
                break
            else:
                wait_time = 5
                print(f"等待 {wait_time} 秒后重启...")
                time.sleep(wait_time)

    # 线程结束处理
    if camera_error_counts[camera_id] >= max_errors:
        print(f"摄像头 {camera_id} 监控线程因异常过多而停止")
    elif stop_all:
        print(f"摄像头 {camera_id} 监控线程因全局停止信号而结束")
        print(f"摄像头 {camera_id} 监控线程因全局停止信号而结束")
    else:
        print(f"摄像头 {camera_id} 监控线程结束")


def start_camera_monitoring():
    """启动所有摄像头的监控线程"""
    global stop_all

    try:
        # 为每个摄像头创建监控线程
        for camera in cameras:
            thread = threading.Thread(
                target=monitor_camera,
                args=(camera,),
                name=f"Camera_{camera['id']}_Monitor"
            )
            thread.daemon = True  # 设置为守护线程
            camera_threads.append(thread)
            thread.start()
            time.sleep(1)  # 避免同时启动导致的资源冲突

        print(f"\n已启动 {len(camera_threads)} 个摄像头监控线程")
        print("按 Ctrl+C 停止所有摄像头...")
        print("注意：每个摄像头异常退出超过20次后将不再重启")

        # 定期显示摄像头状态
        status_thread = threading.Thread(target=display_status, name="Status_Display")
        status_thread.daemon = True
        status_thread.start()

        # 等待所有线程结束（理论上不会结束，除非stop_all为True）
        for thread in camera_threads:
            thread.join()

    except KeyboardInterrupt:
        print("\n收到停止信号，正在停止所有摄像头...")
        stop_all = True
    finally:
        # 停止所有摄像头进程
        stop_all_cameras()


def display_status():
    global stop_all
    """定期显示摄像头状态"""
    while not stop_all:
        time.sleep(3)  # 每30秒显示一次状态

        print("\n" + "=" * 50)
        print("摄像头状态报告")
        print("=" * 50)

        all_stopped = True
        for camera in cameras:
            camera_id = camera['id']
            error_count = camera_error_counts.get(camera_id, 0)
            is_active = camera_processes.get(camera_id) is not None

            status = "运行中" if is_active else "停止"
            if camera_id in camera_processes and camera_processes[camera_id] is not None:
                # 检查进程是否真的在运行
                try:
                    if camera_processes[camera_id].poll() is None:
                        status = "运行中"
                    else:
                        status = "已停止"
                except:
                    status = "状态未知"

            if error_count >= 20:
                status = "已永久停止(错误过多)"

            print(f"摄像头 {camera_id}: {status} | 异常计数: {error_count}/20")

            if is_active or (error_count < 20 and not stop_all):
                all_stopped = False

        if all_stopped and not stop_all:
            print("\n所有摄像头都已停止。程序将在2秒后退出...")
            time.sleep(2)
            stop_all = True
            break

        print("=" * 50 + "\n")


def stop_all_cameras():
    """停止所有摄像头进程"""
    print("正在停止所有摄像头进程...")

    # 终止所有摄像头进程
    for camera_id, process in list(camera_processes.items()):
        if process and process.poll() is None:  # 如果进程还在运行
            try:
                process.terminate()
                process.wait(timeout=5)
                print(f"摄像头 {camera_id} 已停止")
            except:
                try:
                    process.kill()
                    print(f"摄像头 {camera_id} 已强制停止")
                except:
                    print(f"停止摄像头 {camera_id} 时出错")

    # 等待一段时间让线程结束
    time.sleep(2)
    print("所有摄像头已停止")


if __name__ == "__main__":
    # 创建或打开共享内存
    shmem = SharedMemoryManager.create_shared_memory()
    # 设置异常处理
    def signal_handler(signum, frame):
        print("系统标志已设置为 True")
        global stop_all
        print("\n收到系统信号，正在停止所有摄像头...")
        stop_all = True


    try:
        # 注册信号处理（Unix系统）
        import signal

        signal.signal(signal.SIGINT, signal_handler)
        signal.signal(signal.SIGTERM, signal_handler)
    except:
        pass  # Windows系统可能不支持所有信号


    # 启动摄像头监控
    start_camera_monitoring()

    shmem.close()