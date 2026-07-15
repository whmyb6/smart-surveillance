# 智能监控系统 (Smart Surveillance System)

基于 YOLO + 人脸识别的多摄像头人体检测与监控系统。

## ✨ 功能

- 🎯 **人体检测** — YOLOv5 / YOLO26 GPU 加速实时检测
- 👤 **人脸识别** — face_recognition + dlib 人脸库
- 👁️ **眼睁闭检测** — EAR 算法检测闭眼状态
- 📹 **多摄像头支持** — 命令行参数指定摄像头ID和分辨率
- 🎙️ **音视频同步录制** — pyaudio + OpenCV + FFmpeg 流复制合并
- 📊 **考勤记录** — 自动记录检测到的人员和时间
- 🔄 **进程守护** — 子进程崩溃自动重启，ESC 一键退出

## 🏗️ 架构

```
main-多线程人体检测-自动启动.py          ← 进程管理器（守护进程）
    │
    └──→ 多线程-人体检测-GPU-YOLO26.py   ← 主程序（1507行）
            ├── YOLO26 人体检测（GPU加速）
            ├── face_recognition 人脸识别
            ├── 眼睁闭状态检测
            ├── 多线程音视频录制
            ├── FFmpeg 合并
            └── 考勤记录 → Attendance.csv
```

## 🚀 快速开始

### 环境要求

- Windows 10/11
- Python 3.9+
- NVIDIA GPU（可选，用于加速检测）

### 安装依赖

```bash
pip install opencv-python face-recognition dlib
pip install imutils moviepy pyaudio
pip install psutil wmi
pip install ultralytics  # YOLO26
```

### 运行

```bash
# 使用默认摄像头（ID=0）
python 多线程-人体检测-GPU-YOLO26.py

# 指定摄像头和分辨率
python 多线程-人体检测-GPU-YOLO26.py --camera-id 1 --width 1280 --height 720

# 使用进程管理器（自动重启）
python main-多线程人体检测-自动启动.py
```

### 人脸库配置

将人脸图片放入 `face_db/<人名>/` 目录：

```
face_db/
├── whm/
│   ├── whm.jpg
│   ├── whm2.jpg
│   └── whm3.jpg
└── cl/
    └── cl.jpg
```

人员名称映射在 `name.txt` 中配置。

## 📁 项目结构

| 目录/文件 | 说明 |
|-----------|------|
| `多线程-人体检测-GPU-YOLO26.py` | 核心检测程序 |
| `main-多线程人体检测-自动启动.py` | 进程守护管理器 |
| `global_shared_config.py` | 进程间共享内存通信 |
| `face-recongnition-gpu-test.py` | GPU 人脸识别测试 |
| `人眼睁闭状态识别.py` | 闭眼检测 |
| `face_db/` | 人脸特征库 |
| `models/` | YOLO 模型定义 |
| `utils/` | YOLOv5 工具函数 |
| `font/` | 中文字体 |

## 📝 更新日志

- **2026-07-15**: 进程管理器引入 threading.Event 即时唤醒，支持退出超时
- **2026-07-14**: 多线程音视频录制、FFmpeg 流复制合并、断点续传
- **2026-02-22**: 新增人脸识别检测
- **2026-02-20**: OpenCV 窗口支持中文显示
- **2026-02-15**: 增加 GPU 性能检测
- **2026-02-03**: 增加 GPU 处理支持
- **2026-01-27**: 命令行参数支持摄像头 ID 和分辨率

## 👤 作者

**whm (王辉明)**

---

*项目开发历时 2 年（2024.07 — 2026.07）*
