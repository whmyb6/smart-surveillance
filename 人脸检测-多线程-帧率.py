import os
import cv2
import numpy as np
import torch
import threading
import queue
import time
import warnings
from datetime import datetime

# ===================== 过滤 mtcnn 弃用警告 =====================
warnings.filterwarnings("ignore", category=UserWarning, module='mtcnn')
# ===================== PyTorch 后端强制设置 =====================
os.environ['DEEPFACE_BACKEND'] = 'pytorch'
os.environ['PYTORCH_CUDA_ALLOC_CONF'] = 'max_split_size_mb:128'

from deepface import DeepFace

# ===================== GPU 检测 =====================
if torch.cuda.is_available():
    print(f"✅ GPU 已启用: {torch.cuda.get_device_name(0)}")
else:
    print("⚠️ 未检测到 GPU，将使用 CPU 运行（速度较慢）")

# ===================== 核心参数 =====================
MODEL            = "Facenet512"
DETECTOR         = "retinaface"
THRESHOLD        = 1.1
DISTANCE_METRIC  = "euclidean"

DB_PATH = os.path.join(os.getcwd(), "face_db")

class DetectionThread(threading.Thread):
    """
    人脸检测与识别线程类
    从队列获取帧，执行检测，更新最新结果。
    """
    def __init__(self, db_array, db_ids, model_name=MODEL, detector_backend=DETECTOR, threshold=THRESHOLD):
        super().__init__()
        self.db_array = db_array
        self.db_ids = db_ids
        self.model_name = model_name
        self.detector_backend = detector_backend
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
        静态方法：预计算人脸库特征向量
        返回: (embeddings_array, identities_list)
        """
        embeddings_list = []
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
                    rep = DeepFace.represent(
                        img_path=img_path,
                        model_name=MODEL,
                        detector_backend=DETECTOR,
                        enforce_detection=False
                    )
                    if isinstance(rep, list) and len(rep) > 0:
                        emb = rep[0]["embedding"]
                    else:
                        emb = rep["embedding"]
                    embeddings_list.append({
                        "identity": img_path,
                        "embedding": np.array(emb)
                    })
                    print(f"  已加载: {img_path}")
                except Exception as e:
                    print(f"  加载失败 {img_path}: {e}")
                    continue

        if embeddings_list:
            embeddings_array = np.array([item["embedding"] for item in embeddings_list])
            identities_list = [item["identity"] for item in embeddings_list]
            print(f"\n✅ 人脸库加载完成，共 {len(embeddings_list)} 张人脸")
            return embeddings_array, identities_list
        else:
            print("\n⚠️ 数据库为空或加载失败，所有人将显示为 Unknown")
            return np.array([]), []

    def run(self):
        """线程主循环"""
        while not self.stop_event.is_set():
            try:
                frame_data = self.frame_queue.get(timeout=0.1)
            except queue.Empty:
                continue

            if frame_data is None:
                break

            frame, frame_id = frame_data
            faces_info = []

            try:
                faces = DeepFace.extract_faces(
                    img_path=frame,
                    detector_backend=self.detector_backend,
                    enforce_detection=False,
                    align=True
                )

                for face_data in faces:
                    area = face_data["facial_area"]
                    h_img, w_img = frame.shape[:2]
                    x = max(0, area["x"])
                    y = max(0, area["y"])
                    w = min(area["w"], w_img - x)
                    h = min(area["h"], h_img - y)

                    face_rgb = face_data["face"]

                    rep = DeepFace.represent(
                        img_path=face_rgb,
                        model_name=self.model_name,
                        detector_backend="skip",
                        enforce_detection=False
                    )
                    if isinstance(rep, list):
                        target_emb = np.array(rep[0]["embedding"])
                    else:
                        target_emb = np.array(rep["embedding"])

                    if len(self.db_array) > 0:
                        distances = np.linalg.norm(self.db_array - target_emb, axis=1)
                        min_idx = np.argmin(distances)
                        min_dist = distances[min_idx]
                        best_id = self.db_ids[min_idx]

                        if min_dist <= self.threshold:
                            name = os.path.basename(os.path.dirname(best_id))
                            color = (0, 255, 0)
                            score = max(0, 1 - min_dist / self.threshold)
                        else:
                            name = "Unknown"
                            color = (0, 0, 255)
                            score = 0.0
                    else:
                        name = "Unknown"
                        color = (0, 0, 255)
                        score = 0.0

                    faces_info.append({
                        "rect": (x, y, w, h),
                        "name": name,
                        "score": score,
                        "color": color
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

def main():
    print("正在加载模型，请稍候...")
    DeepFace.build_model(MODEL)
    print("模型加载完成。")

    # 使用静态方法加载数据库
    db_array, db_ids = DetectionThread.load_database(DB_PATH)

    # 打开摄像头（默认设备 0）
    camera_id = 0
    cap = cv2.VideoCapture(camera_id)
    if not cap.isOpened():
        print(f"❌ 无法打开摄像头 {camera_id}")
        return

    # 获取摄像头属性
    fps = cap.get(cv2.CAP_PROP_FPS)
    if fps <= 0:
        fps = 30  # 若获取不到则设为默认 30
    width = int(cap.get(cv2.CAP_PROP_FRAME_WIDTH))
    height = int(cap.get(cv2.CAP_PROP_FRAME_HEIGHT))

    # 生成输出视频文件名（带时间戳）
    timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
    output_path = f"camera_output_{timestamp}.mp4"
    fourcc = cv2.VideoWriter_fourcc(*'mp4v')
    out = cv2.VideoWriter(output_path, fourcc, fps, (width, height))
    if not out.isOpened():
        print(f"❌ 无法创建输出视频文件: {output_path}")
        cap.release()
        return

    # 创建并启动检测线程
    detector = DetectionThread(db_array, db_ids)
    detector.start()

    print("\n===== 人脸识别系统已启动（多线程异步模式）=====")
    print(f"模型: {MODEL} | 检测器: {DETECTOR} | 阈值: {THRESHOLD}")
    print(f"摄像头分辨率: {width}x{height} | 目标帧率: {fps:.2f}")
    print(f"输出视频将保存至: {output_path}")
    print("按 Q 退出\n")

    delay = int(1000 / fps) if fps > 0 else 30
    frame_count = 0
    prev_time = time.time()
    fps_display = 0.0

    while True:
        ret, frame = cap.read()
        if not ret:
            print("\n摄像头读取失败或断开连接。")
            break

        frame_count += 1
        display = frame.copy()

        # 提交当前帧给检测线程
        detector.submit_frame(frame, frame_count)

        # 获取最新识别结果及对应的帧ID
        faces_info, result_frame_id = detector.get_latest_result()

        # 检查结果滞后情况（仅当结果帧ID明显小于当前帧时提示）
        if frame_count - result_frame_id > 5:
            print(f"\n[警告] 检测结果滞后 {frame_count - result_frame_id} 帧")

        # 绘制人脸框
        detected_names = []
        for face in faces_info:
            x, y, w, h = face["rect"]
            color = face["color"]
            name = face["name"]
            score = face["score"]
            label = f"{name} {score:.2f}"

            cv2.rectangle(display, (x, y), (x + w, y + h), color, 2)
            cv2.putText(display, label, (x, y - 10),
                        cv2.FONT_HERSHEY_SIMPLEX, 0.7, color, 2)
            if name != "Unknown":
                detected_names.append(name)

        # 计算实时FPS
        current_time = time.time()
        fps_display = 1.0 / (current_time - prev_time)
        prev_time = current_time

        # ---------- 画面顶部信息（识别结果 + FPS）----------
        if detected_names:
            unique_names = sorted(set(detected_names))
            text1 = "Detected: " + ", ".join(unique_names)
        else:
            text1 = "Detected: None"
        text2 = f"FPS: {fps_display:.1f}"

        # 绘制半透明背景条（两行文字）
        (tw1, th1), _ = cv2.getTextSize(text1, cv2.FONT_HERSHEY_SIMPLEX, 0.7, 2)
        (tw2, th2), _ = cv2.getTextSize(text2, cv2.FONT_HERSHEY_SIMPLEX, 0.7, 2)
        max_tw = max(tw1, tw2)
        total_th = th1 + th2 + 15

        overlay = display.copy()
        cv2.rectangle(overlay, (5, 5), (15 + max_tw, 25 + total_th), (0, 0, 0), -1)
        cv2.addWeighted(overlay, 0.6, display, 0.4, 0, display)

        cv2.putText(display, text1, (10, 25 + th1),
                    cv2.FONT_HERSHEY_SIMPLEX, 0.7, (255, 255, 255), 2)
        cv2.putText(display, text2, (10, 35 + th1 + th2),
                    cv2.FONT_HERSHEY_SIMPLEX, 0.7, (0, 255, 255), 2)

        # ---------- 控制台进度（每30帧输出一次）----------
        if frame_count % 30 == 0:
            if detected_names:
                name_str = ", ".join(sorted(set(detected_names)))
            else:
                name_str = "None"
            print(f"\r处理帧数: {frame_count} | 识别到: {name_str} | FPS: {fps_display:.1f}")

        # 写入输出视频
        out.write(display)

        # 显示
        cv2.imshow("Face Recognition System", display)
        if cv2.waitKey(1) & 0xFF == ord('q'):
            print("\n用户退出，程序结束。")
            break

    cap.release()
    out.release()
    cv2.destroyAllWindows()

    detector.stop()
    detector.join(timeout=1.0)

if __name__ == "__main__":
    main()