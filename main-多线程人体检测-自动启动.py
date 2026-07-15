#!/usr/bin/env python
# -*- coding: utf-8 -*-
"""
多摄像头启动管理器
启动多线程人体检测工具，发现异常自动重启
更新 2026-07-14
主要改进：
    - 引入 threading.Event 实现阻塞等待的即时唤醒
    - 当子进程返回码为100（用户按ESC）时，立即终止所有其他子进程
    - 主线程设置退出超时，避免卡死
    - 支持 Ctrl+C 信号快速退出
    - 跨平台兼容（Windows/Linux）
    - 退出时等待子进程自然退出，减少强制杀死
"""

from subprocess import Popen
import time
import threading
import signal
import sys
from global_shared_config import SharedMemoryManager

# ==================== 配置 ====================
cameras = [
    # {"id": 0, "width": 640, "height": 480},
    {"id": 0, "width": 1280, "height": 720},
    # {"id": 1, "width": 1920, "height": 1080},
]

# ==================== 全局变量 ====================
camera_threads = []                # 监控线程列表
camera_processes = {}              # 子进程对象 {camera_id: Popen}
camera_error_counts = {}           # 错误计数 {camera_id: int}
stop_all = False                   # 全局停止标志
stop_event = threading.Event()     # 事件，用于唤醒所有等待中的线程
shmem = None                       # 共享内存对象

# ==================== 监控线程函数 ====================
def monitor_camera(camera_config):
    """监控单个摄像头子进程的线程"""
    global stop_all, shmem

    camera_id = camera_config['id']
    max_errors = 20
    camera_error_counts[camera_id] = 0

    print(f"[监控] 摄像头 {camera_id} 监控线程启动")

    while not stop_all and camera_error_counts[camera_id] < max_errors:
        try:
            # 构建启动命令（使用列表形式避免shell注入）
            cmd = [
                sys.executable,
                "多线程-人体检测-GPU-YOLO26.py",
                "--camera-id", str(camera_id),
                "--width", str(camera_config['width']),
                "--height", str(camera_config['height'])
            ]
            print(f"[监控] 启动摄像头 {camera_id}: {' '.join(cmd)}")

            # 启动子进程（shell=False 更安全）
            p = Popen(cmd, shell=False)
            camera_processes[camera_id] = p

            # ===== 非阻塞等待子进程，同时响应 stop_event =====
            while p.poll() is None:
                if stop_event.wait(timeout=0.5):   # 每0.5秒检查事件，事件触发立即返回
                    # 收到全局退出信号，不立即终止，等待子进程自然退出
                    print(f"[监控] 摄像头 {camera_id} 收到退出信号，等待子进程自行结束...")
                    wait_until = time.time() + 10.0   # 最多等待10秒
                    while p.poll() is None and time.time() < wait_until:
                        time.sleep(0.5)
                    if p.poll() is None:
                        print(f"[监控] 摄像头 {camera_id} 子进程未及时退出，强制终止")
                        try:
                            p.terminate()
                            p.wait(timeout=2)
                        except:
                            try:
                                p.kill()
                            except:
                                pass
                    else:
                        print(f"[监控] 摄像头 {camera_id} 子进程已自然退出")
                    break

            # 进程已退出，获取返回码
            returncode = p.returncode if p.returncode is not None else -1
            camera_processes[camera_id] = None
            print(f"[监控] 摄像头 {camera_id} 进程退出，返回码: {returncode}")

            # ===== 处理退出原因 =====
            if returncode == 100:
                # 用户主动按ESC或q，请求全局退出
                print(f"[监控] 摄像头 {camera_id} 请求全局退出")
                SharedMemoryManager.write_flag(shmem, SharedMemoryManager.FLAG_TRUE)
                stop_all = True
                stop_event.set()   # 唤醒所有监控线程
                break

            elif returncode == 0:
                # 正常退出（例如手动停止），重置错误计数，短暂等待后重启
                camera_error_counts[camera_id] = 0
                wait_time = 2
                print(f"[监控] 摄像头 {camera_id} 正常退出，{wait_time}秒后重启")
                if not stop_all:
                    stop_event.wait(timeout=wait_time)

            else:
                # 异常退出，增加错误计数
                camera_error_counts[camera_id] += 1
                if camera_error_counts[camera_id] >= max_errors:
                    print(f"[监控] 摄像头 {camera_id} 异常次数达上限 {max_errors}，停止重启")
                    break
                # 指数退避等待
                wait_time = min(5 * (2 ** (camera_error_counts[camera_id] - 1)), 60)
                print(f"[监控] 摄像头 {camera_id} 异常退出 (错误计数 {camera_error_counts[camera_id]}/{max_errors})，{wait_time}秒后重启")
                if not stop_all:
                    stop_event.wait(timeout=wait_time)

        except KeyboardInterrupt:
            print(f"[监控] 摄像头 {camera_id} 监控线程收到 KeyboardInterrupt")
            stop_all = True
            stop_event.set()
            break
        except Exception as e:
            print(f"[监控] 摄像头 {camera_id} 监控线程异常: {e}")
            camera_error_counts[camera_id] += 1
            if camera_error_counts[camera_id] >= max_errors:
                break
            if not stop_all:
                stop_event.wait(timeout=5)

    # 线程结束
    if camera_error_counts.get(camera_id, 0) >= max_errors:
        print(f"[监控] 摄像头 {camera_id} 监控线程因错误过多终止")
    elif stop_all:
        print(f"[监控] 摄像头 {camera_id} 监控线程因全局停止信号终止")
    else:
        print(f"[监控] 摄像头 {camera_id} 监控线程正常结束")

# ==================== 停止所有子进程 ====================
def stop_all_cameras():
    """等待所有子进程自然退出，超时后强制终止"""
    print("[父进程] 等待所有子进程退出...")
    # 先等待一小段时间让子进程自行退出
    time.sleep(2)
    for cam_id, proc in list(camera_processes.items()):
        if proc and proc.poll() is None:
            print(f"[父进程] 摄像头 {cam_id} 仍在运行，尝试终止...")
            try:
                proc.terminate()
                proc.wait(timeout=3)
            except:
                try:
                    proc.kill()
                except:
                    pass
    camera_processes.clear()
    print("[父进程] 所有子进程已停止")

# ==================== 启动监控 ====================
def start_camera_monitoring():
    """启动所有摄像头的监控线程，并等待退出"""
    global stop_all, shmem

    # 初始化共享内存
    shmem = SharedMemoryManager.create_shared_memory()

    # 为每个摄像头创建监控线程
    for camera in cameras:
        t = threading.Thread(
            target=monitor_camera,
            args=(camera,),
            name=f"Camera_{camera['id']}_Monitor"
        )
        t.daemon = True
        camera_threads.append(t)
        t.start()
        time.sleep(0.5)   # 错开启动时间

    print(f"\n[父进程] 已启动 {len(camera_threads)} 个监控线程")
    print("[父进程] 按 Ctrl+C 停止所有摄像头")
    print("[父进程] 子进程按 ESC 或 q 也会触发全局退出")

    # ===== 主线程等待，并可被信号中断 =====
    try:
        while not stop_all:
            # 检查是否还有活着的监控线程
            alive = any(t.is_alive() for t in camera_threads)
            if not alive:
                break
            # 等待事件或超时（每1秒检查一次）
            if stop_event.wait(timeout=1):
                break   # 事件被触发

    except KeyboardInterrupt:
        print("\n[父进程] 收到 Ctrl+C，正在退出...")
        stop_all = True
        stop_event.set()
    finally:
        # 终止所有子进程
        stop_all_cameras()
        # 等待所有监控线程结束（设置超时）
        print("[父进程] 等待监控线程结束...")
        for t in camera_threads:
            t.join(timeout=0.5)
        print("[父进程] 所有监控线程已结束")

# ==================== 信号处理 ====================
def signal_handler(signum, frame):
    """处理 SIGINT/SIGTERM 信号，写入共享内存退出标志"""
    global stop_all, shmem
    print(f"\n[父进程] 收到信号 {signum}，准备退出")
    stop_all = True
    stop_event.set()
    # 写入共享内存退出标志，通知子进程
    if shmem is not None:
        SharedMemoryManager.write_flag(shmem, SharedMemoryManager.FLAG_TRUE)

def register_signal_handlers():
    """注册信号处理器（跨平台）"""
    try:
        signal.signal(signal.SIGINT, signal_handler)
        signal.signal(signal.SIGTERM, signal_handler)
    except Exception as e:
        print(f"[父进程] 信号注册失败（可能 Windows 不支持）: {e}")

# ==================== 主入口 ====================
if __name__ == "__main__":
    # 注册信号
    register_signal_handlers()

    # 启动监控
    try:
        start_camera_monitoring()
    except Exception as e:
        print(f"[父进程] 运行时发生异常: {e}")
    finally:
        if shmem:
            shmem.close()
            print("[父进程] 共享内存已关闭")
        print("[父进程] 程序退出")
        sys.exit(0)