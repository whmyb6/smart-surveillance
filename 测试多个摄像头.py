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
        self.getframe = True
        self.frame = np.zeros((img_height, img_width, 3), dtype=np.uint8)
        self.thread_exit = False  # 改为实例变量而不是全局变量

    def get_frame(self):
        return self.frame

    def stop(self):
        self.thread_exit = True

    def run(self):
        cap = cv.VideoCapture(self.camera_id)
        # 设置摄像头分辨率
        cap.set(cv.CAP_PROP_FRAME_WIDTH, self.img_width)
        cap.set(cv.CAP_PROP_FRAME_HEIGHT, self.img_height)

        # 设置缓冲区大小（减少延迟）
        cap.set(cv.CAP_PROP_BUFFERSIZE, 1)
        # 尝试设置帧率
        cap.set(cv.CAP_PROP_FPS, 30)

        while not self.thread_exit:
            ret, frame = cap.read()
            if ret:
                self.frame = deepcopy(frame)
                del frame
                time.sleep(0.01)
            else:
                # 如果读取摄像头失败，反复关闭摄像头，重新打开
                timeout = 1
                while True:
                    print(f"{str(datetime.datetime.now())[:19]} 读取摄像头{self.camera_id}失败，重新打开摄像头...")
                    cap.release()
                    time.sleep(timeout)
                    cap = cv.VideoCapture(self.camera_id)
                    if cap.isOpened():
                        break
                    else:
                        if timeout < 5:
                            timeout += 1
        cap.release()


# 主程序使用示例
class DualCameraSystem:
    def __init__(self, camera_id1=0, camera_id2=1, img_height=480, img_width=640):
        """
        初始化双摄像头系统
        Args:
            camera_id1: 第一个摄像头ID
            camera_id2: 第二个摄像头ID
            img_height: 图像高度
            img_width: 图像宽度
        """
        self.img_height = img_height
        self.img_width = img_width

        # 创建两个摄像头线程
        self.camera1 = myThreadCamera(camera_id1, img_height, img_width)
        self.camera2 = myThreadCamera(camera_id2, img_height, img_width)

        # 用于保存合并后的图像
        self.combined_frame = np.zeros((img_height, img_width * 2, 3), dtype=np.uint8)

    def start_cameras(self):
        """启动两个摄像头线程"""
        self.camera1.start()
        self.camera2.start()
        print("双摄像头线程已启动")

    def get_combined_frame(self):
        """
        获取合并后的图像（水平拼接）
        Returns:
            合并后的图像，两个摄像头画面水平拼接
        """
        # 获取两个摄像头的当前帧
        frame1 = self.camera1.get_frame()
        frame2 = self.camera2.get_frame()

        # 检查两个帧是否有效
        if frame1 is None or frame2 is None:
            return None

        # 调整两个帧到相同尺寸（确保可以拼接）
        frame1_resized = cv.resize(frame1, (self.img_width, self.img_height))
        frame2_resized = cv.resize(frame2, (self.img_width, self.img_height))

        # 水平拼接两个图像
        self.combined_frame = np.hstack((frame1_resized, frame2_resized))

        return self.combined_frame

    def get_vertical_combined_frame(self):
        """
        获取垂直拼接的图像
        Returns:
            合并后的图像，两个摄像头画面垂直拼接
        """
        frame1 = self.camera1.get_frame()
        frame2 = self.camera2.get_frame()

        if frame1 is None or frame2 is None:
            return None

        frame1_resized = cv.resize(frame1, (self.img_width, self.img_height))
        frame2_resized = cv.resize(frame2, (self.img_width, self.img_height))

        # 垂直拼接两个图像
        combined_frame = np.vstack((frame1_resized, frame2_resized))

        return combined_frame

    def get_frames_with_border(self):
        """
        获取带边框的合并图像
        Returns:
            带边框的合并图像
        """
        combined = self.get_combined_frame()
        if combined is not None:
            # 在两个画面之间添加分割线
            cv.line(combined, (self.img_width, 0), (self.img_width, self.img_height),
                    (0, 255, 0), 2)

            # 添加文字标签
            cv.putText(combined, f"Camera 1", (10, 30),
                       cv.FONT_HERSHEY_SIMPLEX, 1, (0, 255, 0), 2)
            cv.putText(combined, f"Camera 2", (self.img_width + 10, 30),
                       cv.FONT_HERSHEY_SIMPLEX, 1, (0, 255, 0), 2)

        return combined

    def stop_cameras(self):
        """停止摄像头线程"""
        self.camera1.stop()
        self.camera2.stop()
        self.camera1.join()
        self.camera2.join()
        print("双摄像头线程已停止")


# 使用示例
if __name__ == "__main__":
    # 创建双摄像头系统
    dual_cam = DualCameraSystem(camera_id1=0, camera_id2=1, img_height=1080, img_width=1920)

    try:
        # 启动摄像头
        dual_cam.start_cameras()
        time.sleep(1)  # 等待摄像头初始化

        print("按 'q' 退出程序")
        print("按 'h' 切换水平拼接")
        print("按 'v' 切换垂直拼接")
        print("按 'b' 切换带边框模式")

        display_mode = 'vertical'  # 默认水平拼接

        while True:
            # 根据显示模式获取合并后的图像
            if display_mode == 'horizontal':
                combined_frame = dual_cam.get_combined_frame()
            elif display_mode == 'vertical':
                combined_frame = dual_cam.get_vertical_combined_frame()
            elif display_mode == 'border':
                combined_frame = dual_cam.get_frames_with_border()

            if combined_frame is not None:
                # 显示合并后的图像
                cv.imshow('Dual Camera System', combined_frame)

            # 键盘控制
            key = cv.waitKey(1) & 0xFF
            if key == ord('q'):
                break
            elif key == ord('h'):
                display_mode = 'horizontal'
                print("切换到水平拼接模式")
            elif key == ord('v'):
                display_mode = 'vertical'
                print("切换到垂直拼接模式")
            elif key == ord('b'):
                display_mode = 'border'
                print("切换到带边框模式")

    except KeyboardInterrupt:
        print("程序被用户中断")
    finally:
        # 停止摄像头
        dual_cam.stop_cameras()
        cv.destroyAllWindows()