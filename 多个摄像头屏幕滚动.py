import cv2 as cv
import threading
import numpy as np
import time
import datetime
from copy import deepcopy


class myThreadCamera(threading.Thread):
    def __init__(self, camera_id, img_height, img_width):
        super(myThreadCamera, self).__init__()
        self.camera_id = camera_id
        self.img_height = img_height
        self.img_width = img_width
        self.frame = np.zeros((img_height, img_width, 3), dtype=np.uint8)
        self.thread_exit = False
        self.frame_ready = threading.Event()
        self.lock = threading.Lock()

    def get_frame(self):
        """获取当前帧"""
        with self.lock:
            return self.frame.copy()

    def stop(self):
        self.thread_exit = True

    def run(self):
        cap = cv.VideoCapture(self.camera_id)
        cap.set(cv.CAP_PROP_FRAME_WIDTH, self.img_width)
        cap.set(cv.CAP_PROP_FRAME_HEIGHT, self.img_height)
        cap.set(cv.CAP_PROP_BUFFERSIZE, 1)
        cap.set(cv.CAP_PROP_FPS, 30)

        while not self.thread_exit:
            ret, frame = cap.read()
            if ret:
                # 调整图像大小确保一致
                if frame.shape[:2] != (self.img_height, self.img_width):
                    frame = cv.resize(frame, (self.img_width, self.img_height))

                with self.lock:
                    self.frame = deepcopy(frame)

                self.frame_ready.set()
                del frame
                time.sleep(0.01)
            else:
                timeout = 1
                while not self.thread_exit:
                    print(f"{str(datetime.datetime.now())[:19]} 读取摄像头{self.camera_id}失败，重新打开...")
                    cap.release()
                    time.sleep(timeout)
                    cap = cv.VideoCapture(self.camera_id)
                    if cap.isOpened():
                        break
                    else:
                        if timeout < 5:
                            timeout += 1
        cap.release()
        print(f"摄像头 {self.camera_id} 线程已停止")


class DualCameraSystem:
    def __init__(self, camera_id1=0, camera_id2=1, img_height=480, img_width=640):
        """
        初始化双摄像头系统，分别管理两个独立的摄像头
        Args:
            camera_id1: 第一个摄像头ID
            camera_id2: 第二个摄像头ID
            img_height: 图像高度
            img_width: 图像宽度
        """
        self.img_height = img_height
        self.img_width = img_width

        # 创建两个独立的摄像头线程
        self.camera1 = myThreadCamera(camera_id1, img_height, img_width)
        self.camera2 = myThreadCamera(camera_id2, img_height, img_width)

        # 创建显示窗口
        self.window1_name = f"Camera {camera_id1}"
        self.window2_name = f"Camera {camera_id2}"

        cv.namedWindow(self.window1_name, cv.WINDOW_NORMAL)
        cv.namedWindow(self.window2_name, cv.WINDOW_NORMAL)

        # 可以分别调整窗口大小
        cv.resizeWindow(self.window1_name, 640, 480)
        cv.resizeWindow(self.window2_name, 640, 480)

        # 状态信息
        self.fps1 = 0
        self.fps2 = 0
        self.frame_count1 = 0
        self.frame_count2 = 0
        self.last_time1 = time.time()
        self.last_time2 = time.time()

    def start_cameras(self):
        """启动两个摄像头线程"""
        self.camera1.start()
        self.camera2.start()
        print(f"摄像头 {self.camera1.camera_id} 和 {self.camera2.camera_id} 已启动")

    def get_camera1_frame(self):
        """获取摄像头1的当前帧"""
        return self.camera1.get_frame()

    def get_camera2_frame(self):
        """获取摄像头2的当前帧"""
        return self.camera2.get_frame()

    def get_both_frames(self):
        """同时获取两个摄像头的当前帧"""
        frame1 = self.camera1.get_frame()
        frame2 = self.camera2.get_frame()
        return frame1, frame2

    def display_frames(self):
        """
        分别显示两个摄像头的帧
        Returns:
            是否成功显示
        """
        frame1 = self.get_camera1_frame()
        frame2 = self.get_camera2_frame()

        if frame1 is not None and frame1.size > 0:
            # 计算摄像头1的FPS
            self.frame_count1 += 1
            current_time = time.time()
            if current_time - self.last_time1 >= 1.0:
                self.fps1 = self.frame_count1
                self.frame_count1 = 0
                self.last_time1 = current_time

            # 添加摄像头1的信息叠加
            self.add_camera_overlay(frame1, self.camera1.camera_id, self.fps1)
            cv.imshow(self.window1_name, frame1)

        if frame2 is not None and frame2.size > 0:
            # 计算摄像头2的FPS
            self.frame_count2 += 1
            current_time = time.time()
            if current_time - self.last_time2 >= 1.0:
                self.fps2 = self.frame_count2
                self.frame_count2 = 0
                self.last_time2 = current_time

            # 添加摄像头2的信息叠加
            self.add_camera_overlay(frame2, self.camera2.camera_id, self.fps2)
            cv.imshow(self.window2_name, frame2)

        return frame1 is not None and frame2 is not None

    def add_camera_overlay(self, frame, camera_id, fps):
        """添加摄像头信息叠加层"""
        # 摄像头ID
        cv.putText(frame, f"Camera {camera_id}", (10, 30),
                   cv.FONT_HERSHEY_SIMPLEX, 0.8, (0, 0, 0), 3)
        cv.putText(frame, f"Camera {camera_id}", (10, 30),
                   cv.FONT_HERSHEY_SIMPLEX, 0.8, (0, 255, 0), 2)

        # FPS
        cv.putText(frame, f"FPS: {fps}", (10, 60),
                   cv.FONT_HERSHEY_SIMPLEX, 0.7, (0, 0, 0), 3)
        cv.putText(frame, f"FPS: {fps}", (10, 60),
                   cv.FONT_HERSHEY_SIMPLEX, 0.7, (0, 255, 255), 2)

        # 分辨率
        resolution_text = f"{self.img_width}x{self.img_height}"
        cv.putText(frame, resolution_text, (10, frame.shape[0] - 10),
                   cv.FONT_HERSHEY_SIMPLEX, 0.6, (0, 0, 0), 3)
        cv.putText(frame, resolution_text, (10, frame.shape[0] - 10),
                   cv.FONT_HERSHEY_SIMPLEX, 0.6, (255, 255, 255), 2)

        # 时间戳
        timestamp = datetime.datetime.now().strftime("%H:%M:%S")
        cv.putText(frame, timestamp, (frame.shape[1] - 120, 30),
                   cv.FONT_HERSHEY_SIMPLEX, 0.6, (0, 0, 0), 3)
        cv.putText(frame, timestamp, (frame.shape[1] - 120, 30),
                   cv.FONT_HERSHEY_SIMPLEX, 0.6, (255, 255, 0), 2)

    def save_frames(self, frame1=None, frame2=None, prefix="frame"):
        """
        保存两个摄像头的帧
        Args:
            frame1: 摄像头1的帧（如果为None则获取当前帧）
            frame2: 摄像头2的帧（如果为None则获取当前帧）
            prefix: 保存文件的前缀
        """
        if frame1 is None:
            frame1 = self.get_camera1_frame()
        if frame2 is None:
            frame2 = self.get_camera2_frame()

        timestamp = datetime.datetime.now().strftime("%Y%m%d_%H%M%S")

        if frame1 is not None and frame1.size > 0:
            filename1 = f"{prefix}_camera1_{timestamp}.jpg"
            cv.imwrite(filename1, frame1)
            print(f"已保存摄像头1图像: {filename1}")

        if frame2 is not None and frame2.size > 0:
            filename2 = f"{prefix}_camera2_{timestamp}.jpg"
            cv.imwrite(filename2, frame2)
            print(f"已保存摄像头2图像: {filename2}")

    def combine_frames(self, frame1=None, frame2=None, mode='horizontal'):
        """
        可选的图像合并功能（不默认使用）
        Args:
            frame1: 摄像头1的帧
            frame2: 摄像头2的帧
            mode: 合并模式 'horizontal' 或 'vertical'
        Returns:
            合并后的图像
        """
        if frame1 is None:
            frame1 = self.get_camera1_frame()
        if frame2 is None:
            frame2 = self.get_camera2_frame()

        if frame1 is None or frame2 is None:
            return None

        # 调整到相同尺寸
        frame1_resized = cv.resize(frame1, (self.img_width, self.img_height))
        frame2_resized = cv.resize(frame2, (self.img_width, self.img_height))

        if mode == 'horizontal':
            combined = np.hstack((frame1_resized, frame2_resized))
        else:  # vertical
            combined = np.vstack((frame1_resized, frame2_resized))

        return combined

    def stop_cameras(self):
        """停止摄像头线程"""
        self.camera1.stop()
        self.camera2.stop()
        self.camera1.join()
        self.camera2.join()
        print("双摄像头线程已停止")


class FrameProcessor:
    """帧处理工具类，提供各种处理功能"""

    @staticmethod
    def apply_filter(frame, filter_type='none'):
        """
        应用滤镜效果
        Args:
            frame: 输入帧
            filter_type: 滤镜类型
        Returns:
            处理后的帧
        """
        if filter_type == 'gray':
            return cv.cvtColor(frame, cv.COLOR_BGR2GRAY)
        elif filter_type == 'blur':
            return cv.GaussianBlur(frame, (5, 5), 0)
        elif filter_type == 'edge':
            gray = cv.cvtColor(frame, cv.COLOR_BGR2GRAY)
            return cv.Canny(gray, 50, 150)
        elif filter_type == 'invert':
            return cv.bitwise_not(frame)
        else:
            return frame

    @staticmethod
    def draw_grid(frame, grid_size=50):
        """在图像上绘制网格"""
        height, width = frame.shape[:2]

        # 绘制垂直线
        for x in range(0, width, grid_size):
            cv.line(frame, (x, 0), (x, height), (100, 100, 100), 1)

        # 绘制水平线
        for y in range(0, height, grid_size):
            cv.line(frame, (0, y), (width, y), (100, 100, 100), 1)

        return frame

    @staticmethod
    def calculate_brightness(frame):
        """计算图像亮度"""
        if len(frame.shape) == 3:
            gray = cv.cvtColor(frame, cv.COLOR_BGR2GRAY)
        else:
            gray = frame
        return np.mean(gray)

    @staticmethod
    def calculate_contrast(frame):
        """计算图像对比度"""
        if len(frame.shape) == 3:
            gray = cv.cvtColor(frame, cv.COLOR_BGR2GRAY)
        else:
            gray = frame
        return np.std(gray)


# 主程序
def main():
    # 创建双摄像头系统
    dual_cam = DualCameraSystem(camera_id1=0, camera_id2=1, img_height=1080, img_width=1920)

    # 创建帧处理器
    processor = FrameProcessor()

    # 控制变量
    show_grid = False
    filter_type1 = 'none'
    filter_type2 = 'none'
    save_mode = 'none'  # 'single', 'both', 'combined'

    try:
        # 启动摄像头
        dual_cam.start_cameras()
        time.sleep(1)  # 等待摄像头初始化

        print("=" * 50)
        print("双摄像头独立显示系统")
        print("=" * 50)
        print("控制命令:")
        print("  Q / ESC - 退出程序")
        print("  S - 保存当前帧")
        print("  G - 切换网格显示")
        print("  C - 显示合并图像")
        print("  1 - 切换摄像头1滤镜")
        print("  2 - 切换摄像头2滤镜")
        print("  B - 显示亮度/对比度信息")
        print("=" * 50)

        # 滤镜选项
        filters = ['none', 'gray', 'blur', 'edge', 'invert']
        filter_idx1 = 0
        filter_idx2 = 0

        while True:
            # 分别获取两个摄像头的帧
            frame1, frame2 = dual_cam.get_both_frames()

            # 处理摄像头1的帧
            if frame1 is not None and frame1.size > 0:
                # 应用滤镜
                if filter_type1 != 'none':
                    frame1_processed = processor.apply_filter(frame1, filter_type1)
                    # 如果是单通道图像，转换为三通道以便显示
                    if len(frame1_processed.shape) == 2:
                        frame1_processed = cv.cvtColor(frame1_processed, cv.COLOR_GRAY2BGR)
                else:
                    frame1_processed = frame1.copy()

                # 应用网格
                if show_grid:
                    frame1_processed = processor.draw_grid(frame1_processed)

                # 显示摄像头1
                dual_cam.add_camera_overlay(frame1_processed, dual_cam.camera1.camera_id, dual_cam.fps1)

                # 添加滤镜信息
                if filter_type1 != 'none':
                    cv.putText(frame1_processed, f"Filter: {filter_type1}",
                               (10, 90), cv.FONT_HERSHEY_SIMPLEX, 0.6, (0, 0, 0), 3)
                    cv.putText(frame1_processed, f"Filter: {filter_type1}",
                               (10, 90), cv.FONT_HERSHEY_SIMPLEX, 0.6, (255, 0, 255), 2)

                cv.imshow(dual_cam.window1_name, frame1_processed)

            # 处理摄像头2的帧
            if frame2 is not None and frame2.size > 0:
                # 应用滤镜
                if filter_type2 != 'none':
                    frame2_processed = processor.apply_filter(frame2, filter_type2)
                    # 如果是单通道图像，转换为三通道以便显示
                    if len(frame2_processed.shape) == 2:
                        frame2_processed = cv.cvtColor(frame2_processed, cv.COLOR_GRAY2BGR)
                else:
                    frame2_processed = frame2.copy()

                # 应用网格
                if show_grid:
                    frame2_processed = processor.draw_grid(frame2_processed)

                # 显示摄像头2
                dual_cam.add_camera_overlay(frame2_processed, dual_cam.camera2.camera_id, dual_cam.fps2)

                # 添加滤镜信息
                if filter_type2 != 'none':
                    cv.putText(frame2_processed, f"Filter: {filter_type2}",
                               (10, 90), cv.FONT_HERSHEY_SIMPLEX, 0.6, (0, 0, 0), 3)
                    cv.putText(frame2_processed, f"Filter: {filter_type2}",
                               (10, 90), cv.FONT_HERSHEY_SIMPLEX, 0.6, (255, 0, 255), 2)

                cv.imshow(dual_cam.window2_name, frame2_processed)

            # 键盘控制
            key = cv.waitKey(1) & 0xFF

            # 退出程序
            if key == ord('q') or key == 27:  # 27是ESC键
                break

            # 保存当前帧
            elif key == ord('s'):
                dual_cam.save_frames(prefix="capture")

            # 切换网格显示
            elif key == ord('g'):
                show_grid = not show_grid
                print(f"网格显示: {'开启' if show_grid else '关闭'}")

            # 显示合并图像
            elif key == ord('c'):
                combined = dual_cam.combine_frames(mode='horizontal')
                if combined is not None:
                    cv.imshow("Combined View", combined)
                    print("显示合并图像 (按任意键关闭)")
                    cv.waitKey(0)
                    cv.destroyWindow("Combined View")

            # 切换摄像头1滤镜
            elif key == ord('1'):
                filter_idx1 = (filter_idx1 + 1) % len(filters)
                filter_type1 = filters[filter_idx1]
                print(f"摄像头1滤镜: {filter_type1}")

            # 切换摄像头2滤镜
            elif key == ord('2'):
                filter_idx2 = (filter_idx2 + 1) % len(filters)
                filter_type2 = filters[filter_idx2]
                print(f"摄像头2滤镜: {filter_type2}")

            # 显示亮度/对比度信息
            elif key == ord('b'):
                if frame1 is not None and frame2 is not None:
                    brightness1 = processor.calculate_brightness(frame1)
                    brightness2 = processor.calculate_brightness(frame2)
                    contrast1 = processor.calculate_contrast(frame1)
                    contrast2 = processor.calculate_contrast(frame2)

                    print("=" * 40)
                    print("图像分析:")
                    print(f"摄像头1 - 亮度: {brightness1:.1f}, 对比度: {contrast1:.1f}")
                    print(f"摄像头2 - 亮度: {brightness2:.1f}, 对比度: {contrast2:.1f}")
                    print("=" * 40)

    except KeyboardInterrupt:
        print("\n程序被用户中断")
    except Exception as e:
        print(f"程序出错: {e}")
        import traceback
        traceback.print_exc()
    finally:
        # 停止摄像头
        dual_cam.stop_cameras()
        cv.destroyAllWindows()
        print("程序已退出")


# 另一种使用方式：获取帧但不显示
def capture_only_mode():
    """仅捕获模式，不显示图像，适合后台处理"""
    dual_cam = DualCameraSystem(camera_id1=0, camera_id2=1, img_height=1080, img_width=1920)

    try:
        dual_cam.start_cameras()
        time.sleep(1)

        print("开始捕获帧（不显示）...")
        print("按 Ctrl+C 停止")

        capture_count = 0
        start_time = time.time()

        while True:
            # 获取两个独立的帧
            frame1, frame2 = dual_cam.get_both_frames()

            # 这里可以添加你的处理逻辑
            # 例如：保存、分析、传输等

            capture_count += 1

            # 每5秒输出一次状态
            if time.time() - start_time >= 5:
                fps = capture_count / 5
                print(f"捕获频率: {fps:.1f} FPS, 总捕获帧数: {capture_count}")
                capture_count = 0
                start_time = time.time()

            time.sleep(0.01)  # 控制捕获频率

    except KeyboardInterrupt:
        print("\n捕获停止")
    finally:
        dual_cam.stop_cameras()


if __name__ == "__main__":
    # 运行主程序（显示模式）
    main()

    # 或者运行仅捕获模式（不显示）
    # capture_only_mode()