import os
import cv2
import numpy as np
import threading
import queue
import time
import warnings
from datetime import datetime

# ===================== 引入 face_recognition 库 =====================
import face_recognition

# ===================== 过滤弃用警告（如有） =====================
warnings.filterwarnings("ignore", category=UserWarning)

# ===================== 核心参数 =====================
THRESHOLD         = 0.5               # 欧氏距离阈值（适用于 face_recognition 128维向量）
SCALE_FACTOR      = 1                  # 图像缩放系数，提高处理速度,一般为2

DB_PATH = os.path.join(os.getcwd(), "face_db")

def draw_faces(frame, faces_info):
    """
    在图像上绘制人脸框、姓名和置信度
    :param frame: 要绘制的图像（会被直接修改）
    :param faces_info: 人脸信息列表，每个元素包含 rect, name, score, color
    :return: 检测到的人名列表（不含 Unknown）
    """
    detected_names = []
    for face in faces_info:
        x, y, w, h = face["rect"]
        color = face["color"]
        name = face["name"]
        score = face["score"]

        # 绘制人脸框
        cv2.rectangle(frame, (x, y), (x + w, y + h), color, 2)

        # 绘制标签：姓名 + 置信度
        label = f"{name} {score:.2f}"
        cv2.putText(frame, label, (x, y - 10),
                    cv2.FONT_HERSHEY_SIMPLEX, 0.6, color, 2)

        if name != "Unknown":
            detected_names.append(name)
    return detected_names


class DetectionThread(threading.Thread):
    """
    人脸检测与识别线程类（基于 face_recognition）
    从队列获取帧，执行检测、识别，更新最新结果。
    """
    def __init__(self, db_array, db_ids, threshold=THRESHOLD):
        super().__init__()
        self.db_array = db_array
        self.db_ids = db_ids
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
        预计算人脸库特征向量（使用 face_recognition）
        返回: (embeddings_array, identities_list)
        """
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
                    # 读取图像并转换为 RGB
                    img = cv2.imread(img_path)
                    img_rgb = cv2.cvtColor(img, cv2.COLOR_BGR2RGB)
                    # 计算人脸编码（假设每张图只有一张脸）
                    face_encodings = face_recognition.face_encodings(img_rgb)
                    if len(face_encodings) > 0:
                        emb = face_encodings[0]
                        embeddings_list.append(emb)
                        identities_list.append(img_path)   # 存储路径，用于提取人名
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

            # 缩放图像以提高检测速度
            small_frame = cv2.resize(frame, (0, 0), fx=1/SCALE_FACTOR, fy=1/SCALE_FACTOR)
            small_frame_rgb = cv2.cvtColor(small_frame, cv2.COLOR_BGR2RGB)

            try:
                # 1. 检测人脸位置（使用 HOG 模型，可改为 'cnn' 需 GPU）
                face_locations = face_recognition.face_locations(small_frame_rgb)

                if len(face_locations) == 0:
                    # 无人脸时直接更新空结果
                    with self.result_lock:
                        self.latest_result['frame_id'] = frame_id
                        self.latest_result['faces'] = []
                    continue

                # 2. 获取人脸编码
                face_encodings = face_recognition.face_encodings(small_frame_rgb, face_locations)

                # 遍历每个人脸
                for i, (face_loc, face_encoding) in enumerate(zip(face_locations, face_encodings)):
                    # 将缩放后的人脸框坐标映射回原图
                    top, right, bottom, left = face_loc
                    top *= SCALE_FACTOR
                    right *= SCALE_FACTOR
                    bottom *= SCALE_FACTOR
                    left *= SCALE_FACTOR

                    # 与数据库比对
                    if len(self.db_array) > 0:
                        distances = np.linalg.norm(self.db_array - face_encoding, axis=1)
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

                    # 组装人脸信息（不再包含眼睛状态）
                    faces_info.append({
                        "rect": (left, top, right - left, bottom - top),  # (x, y, w, h)
                        "name": name,
                        "score": score,
                        "color": color
                    })

            except Exception as e:
                print(f"\n检测线程处理帧 {frame_id} 时出错: {e}")

            # 更新最新结果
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
        fps = 30
    width = int(cap.get(cv2.CAP_PROP_FRAME_WIDTH))
    height = int(cap.get(cv2.CAP_PROP_FRAME_HEIGHT))

    # 生成输出视频文件名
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

    print("\n===== 人脸识别系统已启动（仅检测识别人脸）=====")
    print(f"阈值: {THRESHOLD} | 缩放系数: {SCALE_FACTOR}")
    print(f"摄像头分辨率: {width}x{height} | 目标帧率: {fps:.2f}")
    print(f"输出视频将保存至: {output_path}")
    print("按 Q 退出\n")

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

        # 获取最新识别结果
        faces_info, result_frame_id = detector.get_latest_result()

        if frame_count - result_frame_id > 5:
            print(f"\n[警告] 检测结果滞后 {frame_count - result_frame_id} 帧")

        # 绘制人脸信息（使用独立函数）
        detected_names = draw_faces(display, faces_info)

        # 计算实时FPS
        current_time = time.time()
        fps_display = 1.0 / (current_time - prev_time)
        prev_time = current_time

        # 画面顶部信息（检测到的人名 + FPS）
        if detected_names:
            unique_names = sorted(set(detected_names))
            text1 = "Detected: " + ", ".join(unique_names)
        else:
            text1 = "Detected: None"
        text2 = f"FPS: {fps_display:.1f}"

        # 绘制半透明背景条
        (tw1, th1), _ = cv2.getTextSize(text1, cv2.FONT_HERSHEY_SIMPLEX, 0.7, 2)
        (tw2, th2), _ = cv2.getTextSize(text2, cv2.FONT_HERSHEY_SIMPLEX, 0.7, 2)
        max_tw = max(tw1, tw2)
        total_th = th1 + th2 + 15
        overlay = display.copy()
        cv2.rectangle(overlay, (5, 5), (15 + max_tw, 25 + total_th), (0, 0, 0), -1)
        cv2.addWeighted(overlay, 0.6, display, 0.4, 0, display)

        #cv2.putText(display, text1, (10, 25 + th1),
        #            cv2.FONT_HERSHEY_SIMPLEX, 0.7, (255, 255, 255), 2)
        #cv2.putText(display, text2, (10, 35 + th1 + th2),
        #            cv2.FONT_HERSHEY_SIMPLEX, 0.7, (0, 255, 255), 2)

        # 控制台进度输出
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