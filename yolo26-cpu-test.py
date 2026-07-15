import cv2
import numpy as np
import threading
import time
from collections import deque
from ultralytics import YOLO  # 使用Ultralytics官方库[citation:4]

'''
常用 YOLO26 系列权重文件，位于项目根目录：

yolo26n.pt — Nano 版本，轻量高效
yolo26s.pt — Small 版本，通用推荐
yolo26m.pt — Medium 版本，精度与速度均衡
yolo26l.pt — Large 版本，高精度场景适用
yolo26x.pt — Extra Large，最大容量模型

'''



# 1. 模型初始化 - 使用YOLO26n（在CPU上最快[citation:1][citation:2]）
# 模型会自动下载，支持检测、分割、姿态等多种任务[citation:2][citation:4]
model = YOLO('yolo26m.pt')  # 或 'yolo26n-seg.pt', 'yolo26n-pose.pt'[citation:4]


# 根据官方文档，可以指定设备为CPU[citation:4]
# model = YOLO('yolo26n.pt').to('cpu')

# 2. 优化的图像预处理函数（YOLO模型通常内置，此处用于自定义控制）
def preprocess_frame(frame, target_size=640):
    """为YOLOv26模型准备输入"""
    # YOLOv26模型内置letterbox处理，但自定义可用于性能调优
    # 参考：YOLOv26设计强调硬件友好的预处理[citation:1]
    h, w = frame.shape[:2]
    scale = min(target_size / h, target_size / w)
    new_h, new_w = int(h * scale), int(w * scale)

    resized = cv2.resize(frame, (new_w, new_h), interpolation=cv2.INTER_LINEAR)
    padded = np.full((target_size, target_size, 3), 114, dtype=np.uint8)
    padded[:new_h, :new_w] = resized

    # 转换为模型期望的格式 (HWC to CHW, BGR to RGB, 归一化)
    padded = padded.transpose(2, 0, 1)  # HWC -> CHW
    padded = padded[::-1]  # BGR -> RGB
    padded = padded / 255.0  # 归一化

    return np.ascontiguousarray(padded, dtype=np.float32), scale


# 3. 简化的推理线程类（利用YOLOv26的端到端特性[citation:1][citation:2]）
class YOLOv26InferenceThread(threading.Thread):
    def __init__(self, max_buffer=2):
        super().__init__()
        self.model = model
        self.frame_buffer = deque(maxlen=max_buffer)  # 限制缓冲区大小
        self.result_buffer = deque(maxlen=max_buffer)
        self.lock = threading.Lock()
        self.running = True
        self.daemon = True

    def add_frame(self, frame):
        """添加待推理的帧"""
        with self.lock:
            if len(self.frame_buffer) < self.frame_buffer.maxlen:
                self.frame_buffer.append(frame)

    def get_latest_result(self):
        """获取最新推理结果"""
        with self.lock:
            return self.result_buffer[-1] if self.result_buffer else None

    def run(self):
        """推理线程主循环"""
        while self.running:
            # 获取待处理帧
            with self.lock:
                if not self.frame_buffer:
                    time.sleep(0.001)  # 更短的等待，减少延迟
                    continue
                frame = self.frame_buffer.popleft()

            # YOLOv26推理（无NMS后处理[citation:1][citation:2]）
            try:
                # 使用Ultralytics统一API进行推理[citation:4]
                results = self.model(frame, conf=0.6, verbose=False, device='cuda')[0]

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

            except Exception as e:
                print(f"推理错误: {e}")
                continue

    def stop(self):
        self.running = False


# 4. 优化的可视化函数（保持原有功能）
def visualize_detections(frame, detections, fps=None, camera_id=0):
    """在帧上绘制检测结果"""
    vis_frame = frame.copy()

    # 绘制FPS（如果提供）
    if fps is not None:
        cv2.putText(vis_frame, f"FPS: {fps:.1f}",
                    (10, 30), cv2.FONT_HERSHEY_SIMPLEX, 1, (0, 255, 0), 2)

    # 绘制时间戳和相机ID
    timestamp = time.strftime("%Y-%m-%d %H:%M:%S")
    cv2.putText(vis_frame, f"{timestamp} Camera:{camera_id}",
                (10, 60), cv2.FONT_HERSHEY_SIMPLEX, 0.6, (0, 255, 255), 1)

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
        cv2.rectangle(vis_frame, (x1, y1), (x2, y2), color, 2)

        # 绘制标签
        label = f"{cls_name} {conf:.1%}"
        (label_w, label_h), _ = cv2.getTextSize(label, cv2.FONT_HERSHEY_SIMPLEX, 0.5, 1)
        cv2.rectangle(vis_frame, (x1, y1 - label_h - 5),
                      (x1 + label_w, y1), color, -1)
        cv2.putText(vis_frame, label, (x1, y1 - 5),
                    cv2.FONT_HERSHEY_SIMPLEX, 0.5, (255, 255, 255), 1)

    return vis_frame, have_person, person_boxes


# 5. 主循环示例
def main_loop(camera_source=0):
    """主处理循环示例"""
    # 初始化推理线程
    inference_thread = YOLOv26InferenceThread(max_buffer=2)
    inference_thread.start()

    # 打开视频源
    cap = cv2.VideoCapture(camera_source,cv2.CAP_DSHOW)
    fps_counter = 0
    last_fps_time = time.time()
    current_fps = 0

    try:
        while True:
            ret, frame = cap.read()
            if not ret:
                break

            # 计算FPS
            fps_counter += 1
            if time.time() - last_fps_time >= 1.0:
                current_fps = fps_counter
                fps_counter = 0
                last_fps_time = time.time()

            # 将帧送入推理线程
            inference_thread.add_frame(frame.copy())

            # 获取最新结果
            result = inference_thread.get_latest_result()

            if result:
                # 可视化结果
                vis_frame, has_person, person_boxes = visualize_detections(
                    result['original_frame'],
                    result['detections'],
                    fps=current_fps,
                    camera_id=camera_source
                )

                # 显示结果（可根据需要保存或传输）
                cv2.imshow('YOLOv26 Detection', vis_frame)

                # 记录检测到人的情况
                if has_person:
                    print(f"检测到{len(person_boxes)}个人")

            # 退出条件
            if cv2.waitKey(1) & 0xFF == ord('q'):
                break

    finally:
        inference_thread.stop()
        inference_thread.join()
        cap.release()
        cv2.destroyAllWindows()


if __name__ == "__main__":
    # 使用默认摄像头
    main_loop(0)  # 或传递视频文件路径