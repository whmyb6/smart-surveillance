import cv2

def find_working_camera(max_tested=5):
    for i in range(max_tested):
        cap = cv2.VideoCapture(i, cv2.CAP_DSHOW) # Windows建议加DSHOW
        if cap.isOpened():
            print(f"成功打开摄像头，索引为: {i}")
            cap.release()
            return i
        cap.release()
    print("未找到可用摄像头")
    return -1

camera_id = find_working_camera()
if camera_id != -1:
    cap = cv2.VideoCapture(camera_id)
    # 你的图像处理代码...